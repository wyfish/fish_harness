"""Subagents: isolated child sessions with tool filtering, depth limits and
background result delivery (Hermes delegation + Claude Code subagents).
"""
from __future__ import annotations

import errno
import json
import os
import pathlib
import re
import subprocess
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .loop import AgentLoop
from .prompt import PromptBuilder, default_sections
from .prompts import prompt_text
from .thread import Thread
from .tools import ToolRegistry
from .types import Interrupt, UserInput

ROLE_PERSONAS = {
    "worker": "You are a delegated worker. Complete the assigned task and reply with a concise result.",
    "scout": "You are a read-only scout. Inspect files and report findings; do not modify anything.",
    "reviewer": "You are an independent reviewer. Verify claims against evidence and report blocking defects only.",
}


class DepthLimitError(RuntimeError):
    pass


_STRUCTURED_LIST_KEYS = ("files", "decisions", "todos", "verification")
_RESULT_CONTRACT = prompt_text("subagent_result_contract")


def _clean_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, (str, int, float)):
        text = str(value).strip()
        return [text] if text else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            if item is None:
                continue
            if isinstance(item, str):
                if item.strip():
                    out.append(item.strip())
            elif isinstance(item, (dict, list)):
                out.append(json.dumps(item, ensure_ascii=False))
            else:
                out.append(str(item))
        return out
    if isinstance(value, dict):
        return [json.dumps(value, ensure_ascii=False)]
    return []


def parse_structured_result(text: str) -> dict:
    """Extract the last JSON object (fenced or whole text) from a subagent reply."""
    raw = str(text or "")
    candidates: list[str] = []
    for match in re.finditer(r"```(?:json)?\s*\n?(.*?)```", raw, re.S | re.I):
        candidates.append(match.group(1).strip())
    stripped = raw.strip()
    if stripped.startswith("{") and stripped.endswith("}"):
        candidates.append(stripped)
    seen_keys = ("summary", "files", "files_touched", "changed_files", *_STRUCTURED_LIST_KEYS)
    for candidate in reversed(candidates):
        try:
            data = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict) and any(key in data for key in seen_keys):
            return data
    return {}


def strip_structured_blocks(text: str) -> str:
    return re.sub(r"```(?:json)?\s*\n?.*?```", "", str(text or ""), flags=re.S | re.I).strip()


@dataclass
class SubagentResult:
    id: str = ""
    status: str = "completed"
    summary: str = ""
    session_id: str = ""
    files: list[str] = field(default_factory=list)
    decisions: list[str] = field(default_factory=list)
    todos: list[str] = field(default_factory=list)
    verification: list[str] = field(default_factory=list)
    structured_valid: bool = True
    worktree: str = ""
    branch: str = ""
    trace_id: str = ""
    parent_trace_id: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "status": self.status, "summary": self.summary,
                "session_id": self.session_id, "files": list(self.files),
                "decisions": list(self.decisions), "todos": list(self.todos),
                "verification": list(self.verification),
                "structured_valid": bool(self.structured_valid),
                "worktree": self.worktree, "branch": self.branch,
                "trace_id": self.trace_id, "parent_trace_id": self.parent_trace_id}


class BackgroundHandle:
    def __init__(self, thread: threading.Thread, holder: dict, cancel=None):
        self._thread = thread
        self._holder = holder
        self._cancel = cancel

    def done(self) -> bool:
        return not self._thread.is_alive()

    def cancel(self) -> bool:
        """Request cooperative cancellation of the background subagent."""
        cb = self._cancel or self._holder.get("cancel")
        if cb is None:
            return False
        try:
            cb()
            return True
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            return False

    def result(self, timeout: float = 30.0) -> SubagentResult:
        self._thread.join(timeout)
        if "error" in self._holder:
            raise self._holder["error"]
        if self._thread.is_alive() and "result" not in self._holder:
            return SubagentResult(status="timeout")
        return self._holder.get("result", SubagentResult(status="failed"))


class _FutureThread:
    """Thread-like adapter over a concurrent.futures.Future for BackgroundHandle."""

    def __init__(self, future):
        self._future = future

    def is_alive(self) -> bool:
        return not self._future.done()

    def join(self, timeout=None) -> None:
        try:
            self._future.result(timeout)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass


_BG_POOL = None
_BG_POOL_LOCK = threading.Lock()


def _background_pool():
    global _BG_POOL
    if _BG_POOL is None:
        with _BG_POOL_LOCK:
            if _BG_POOL is None:
                _BG_POOL = ThreadPoolExecutor(max_workers=8,
                                              thread_name_prefix="fish-subagent-bg")
    return _BG_POOL


class SubagentManager:
    def __init__(self, runtime, depth: int | None = None):
        self.runtime = runtime
        self._depth = depth
        self.max_depth = int(runtime.config.get("max_spawn_depth", 3))
        self.jobs_dir = pathlib.Path(runtime.home) / "subagents" / "jobs"
        try:
            self.recover_stale_jobs()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass

    @property
    def depth(self) -> int:
        return self.runtime.depth if self._depth is None else self._depth

    # -- durable job records ---------------------------------------------
    def _job_path(self, job_id: str) -> pathlib.Path:
        return self.jobs_dir / f"{job_id}.json"

    def _write_job(self, job_id: str, row: dict) -> None:
        try:
            self.jobs_dir.mkdir(parents=True, exist_ok=True)
            path = self._job_path(job_id)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(row, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass

    def _read_job(self, job_id: str) -> dict | None:
        path = self._job_path(job_id)
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    @staticmethod
    def _pid_alive(pid) -> bool:
        from .platform_utils import pid_alive
        return pid_alive(pid)

    def list_jobs(self, parent_session_id: str | None = None) -> list[dict]:
        if not self.jobs_dir.is_dir():
            return []
        rows: list[dict] = []
        for path in sorted(self.jobs_dir.glob("*.json")):
            try:
                row = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(row, dict):
                continue
            if parent_session_id and row.get("parent_session_id") != parent_session_id:
                continue
            rows.append(row)
        rows.sort(key=lambda item: float(item.get("created_at", 0.0) or 0.0), reverse=True)
        return rows

    def recover_stale_jobs(self) -> list[dict]:
        """Mark jobs left 'running' by a dead process as interrupted."""
        recovered = []
        if not self.jobs_dir.is_dir():
            return recovered
        current_pid = os.getpid()
        for path in self.jobs_dir.glob("*.json"):
            try:
                row = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(row, dict) or row.get("status") != "running":
                continue
            pid = row.get("pid")
            if pid == current_pid or self._pid_alive(pid):
                continue
            row["status"] = "interrupted"
            row["error"] = "subagent process exited before completion"
            row["updated_at"] = time.time()
            self._write_job(str(row.get("id") or path.stem), row)
            recovered.append(row)
        return recovered

    def mark_delivered(self, job_id: str) -> None:
        row = self._read_job(job_id)
        if row is None:
            return
        if not row.get("delivered"):
            row["delivered"] = True
            row["delivered_at"] = time.time()
            self._write_job(job_id, row)

    def deliver_pending_results(self, thread, parent_session_id: str) -> int:
        """Re-emit terminal subagent results not yet delivered to the parent."""
        if not parent_session_id:
            return 0
        delivered = 0
        for row in self.list_jobs(parent_session_id):
            if row.get("delivered") or row.get("status") == "running":
                continue
            if row.get("delivery") != "background" and row.get("status") != "interrupted":
                continue
            result = row.get("result")
            if not isinstance(result, dict):
                if row.get("status") != "interrupted":
                    continue
                result = SubagentResult(
                    id=str(row.get("id") or ""), status="interrupted",
                    summary=str(row.get("error") or "subagent interrupted"),
                    session_id=str(row.get("id") or "")).to_dict()
            payload = dict(result)
            payload.setdefault("subagent_id", row.get("id") or result.get("id") or "")
            payload.setdefault("status", row.get("status") or "completed")
            try:
                thread.emit_event("subagent_result", **payload)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                continue
            self.mark_delivered(str(row.get("id") or payload.get("subagent_id") or ""))
            delivered += 1
        return delivered

    def _create_worktree(self, role: str) -> tuple[str, str]:
        repo = str(self.runtime.cwd)
        probe = subprocess.run(["git", "-C", repo, "rev-parse", "--is-inside-work-tree"],
                               capture_output=True, text=True, timeout=15)
        if probe.returncode != 0 or "true" not in (probe.stdout or "").lower():
            raise RuntimeError("worktree isolation requires a git repository in the workspace")
        root = pathlib.Path(self.runtime.home) / "worktrees"
        root.mkdir(parents=True, exist_ok=True)
        suffix = uuid.uuid4().hex[:8]
        path = root / f"subagent-{suffix}"
        branch = f"fish-subagent/{suffix}"
        proc = subprocess.run(
            ["git", "-C", repo, "worktree", "add", "-b", branch, str(path), "HEAD"],
            capture_output=True, text=True, timeout=60)
        if proc.returncode != 0:
            raise RuntimeError(f"git worktree add failed: {(proc.stderr or proc.stdout).strip()[:300]}")
        return str(path), branch

    def _cleanup_worktree(self, worktree_path: str, branch: str) -> None:
        """Remove a temporary isolation worktree and its branch (opt-in)."""
        if not worktree_path:
            return
        try:
            subprocess.run(["git", "-C", str(self.runtime.cwd), "worktree", "remove",
                            "--force", worktree_path], capture_output=True, text=True, timeout=30)
            if branch:
                subprocess.run(["git", "-C", str(self.runtime.cwd), "branch", "-D", branch],
                               capture_output=True, text=True, timeout=30)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass

    @staticmethod
    def _valid_structured(parsed: dict, role: str) -> bool:
        if not isinstance(parsed, dict) or not parsed:
            return False
        if role in ("reviewer", "verifier"):
            return bool(parsed.get("summary")) and bool(
                parsed.get("verification") or parsed.get("decisions") or parsed.get("files"))
        return bool(parsed.get("summary") or parsed.get("files") or parsed.get("verification"))

    def _filtered_names(self, role: str = "worker", allowed=None) -> list[str]:
        names = []
        for name in self.runtime.registry.names():
            tool = self.runtime.registry.get(name)
            if tool is None:
                continue
            if role in ("scout", "reviewer") and not tool.read_only:
                cooperative = {"plan", "goal", "agent_bus"}
                allowed_ro = {"shell"} if role == "reviewer" else set()
                if name not in cooperative and name not in allowed_ro:
                    continue
            if allowed is not None and name not in set(allowed):
                continue
            if name == "ask_user":
                continue
            if name == "delegate_task" and self.depth + 1 >= self.max_depth:
                continue
            names.append(name)
        return names

    def child_tool_names(self, role: str = "worker", allowed=None) -> list[str]:
        return self._filtered_names(role, allowed)

    def _append_ledger(self, entry: dict) -> None:
        try:
            home = self.runtime.home
            home = type(home)(home) if not hasattr(home, "mkdir") else home
            home.mkdir(parents=True, exist_ok=True)
            with (home / "spawn-ledger.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def run_sync(self, spec: dict, parent_session_id: str | None = None,
                 cancel_event: threading.Event | None = None,
                 background: bool = False) -> SubagentResult:
        if self.depth >= self.max_depth:
            raise DepthLimitError(f"max_spawn_depth {self.max_depth} reached")
        goal = str(spec.get("goal", "")).strip()
        if not goal:
            raise ValueError("subagent requires a goal")
        role = str(spec.get("role") or "worker")
        allowed = spec.get("tools")
        names = self._filtered_names(role, allowed)
        try:
            timeout = float(spec.get("timeout") or self.runtime.config.get("subagent_timeout", 30) or 30)
        except (TypeError, ValueError):
            timeout = 30.0
        timeout = max(1.0, min(3600.0, timeout))
        hooks = getattr(self.runtime, "hooks", None)
        parent_thread = getattr(self.runtime, "thread", None)
        parent_trace_id = str(getattr(parent_thread, "trace_id", "") or "")
        from .tracing import new_trace_id
        trace_id = new_trace_id()

        if hooks is not None:
            hooks.run("subagent_start", {"goal": goal, "role": role, "depth": self.depth + 1})
        worktree_path = ""
        branch = ""
        isolation = str(spec.get("isolation") or self.runtime.config.get("subagent_isolation") or "").strip().lower()
        if isolation == "worktree":
            try:
                worktree_path, branch = self._create_worktree(role)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
                job_id = uuid.uuid4().hex[:12]
                result = SubagentResult(
                    id=job_id, status="failed",
                    summary=f"worktree isolation failed: {type(exc).__name__}: {exc}"[:500],
                    session_id="", structured_valid=False, trace_id=trace_id,
                    parent_trace_id=parent_trace_id)
                self._write_job(job_id, {
                    "id": job_id, "goal": goal, "role": role, "depth": self.depth + 1,
                    "parent_session_id": parent_session_id or getattr(self.runtime, "session_id", ""),
                    "session_id": "", "status": "failed", "error": result.summary,
                    "pid": os.getpid(), "created_at": time.time(), "updated_at": time.time(),
                    "delivered": False, "result": result.to_dict(), "trace_id": trace_id,
                    "parent_trace_id": parent_trace_id})
                if hooks is not None:
                    hooks.run("subagent_stop", {"goal": goal, "role": role, "status": "failed"})
                return result

        child_kernel = self.runtime.kernel.child(f"subagent:{role}")
        try:
            # Detach from the parent's child list so long-running processes do
            # not accumulate dead child contexts; dispose it when the run ends.
            self.runtime.kernel._children.remove(child_kernel)
        except (AttributeError, ValueError):
            pass
        try:
            from .kernel import StopPropagation

            def _block_bubble(event=None):
                raise StopPropagation()

            child_kernel.on("thread/event", _block_bubble)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass
        registry = ToolRegistry()
        for name in names:
            tool = self.runtime.registry.get(name)
            if tool is not None:
                registry.register(tool)
        child = self.runtime.clone(registry=registry, kernel=child_kernel,
                                   depth=self.depth + 1, tool_names=set(names))
        if worktree_path:
            from .builtin_tools import register_builtin_tools
            from .permissions import PermissionEngine
            child.cwd = pathlib.Path(worktree_path)
            child.permissions = PermissionEngine(
                mode=child.config.get("permission_mode", "workspace-write"),
                root=str(child.cwd), rules=child.config.get("rules") or [],
                approval_policy=child.config.get("approval_policy", "on-request"))
            child.tool_ctx.cwd = child.cwd
            child.tool_ctx.permissions = child.permissions
            rebuilt = ToolRegistry()
            register_builtin_tools(rebuilt, root=str(child.cwd))
            for core_name in ("read_file", "write_file", "edit_file", "apply_patch",
                              "shell", "glob", "grep"):
                tool = rebuilt.get(core_name)
                if tool is not None and core_name in registry.names():
                    child.registry.register(tool)
        provider = child.provider_factory()
        model = child.config.get("model", "mock")
        parent_id = parent_session_id or getattr(self.runtime, "session_id", None)
        if parent_id is None:
            parent_log = self.runtime.sessions.create(cwd=str(self.runtime.cwd), model=model)
            parent_id = parent_log.session_id
            self.runtime.session_id = parent_id
        parent_agent = str(child.agent_name or "")
        session = None
        if spec.get("fork") and parent_id and not worktree_path:
            # Fork mode: inherit the parent transcript (shared cache prefix).
            try:
                session = child.sessions.fork(parent_id)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                session = None
        if session is None:
            extra = {"source": "subagent", "subagent_role": role}
            if parent_agent:
                extra["agent"] = parent_agent
            if worktree_path:
                extra["worktree"] = worktree_path
            session = child.sessions.create(cwd=str(child.cwd), model=model,
                                            parent_id=parent_id, extra=extra)
        child.session_id = session.session_id
        child.agent_name = f"subagent-{session.session_id[-8:]}"
        child._fact_ledger = None
        job_id = session.session_id
        job_row = {
            "id": job_id, "goal": goal, "role": role, "depth": self.depth + 1,
            "parent_session_id": parent_id, "session_id": session.session_id,
            "status": "running", "pid": os.getpid(), "created_at": time.time(),
            "updated_at": time.time(), "delivered": False, "result": None,
            "worktree": worktree_path, "branch": branch,
            "trace_id": trace_id, "parent_trace_id": parent_trace_id,
            "delivery": "background" if background else "inline",
        }
        self._write_job(job_id, job_row)

        builder = PromptBuilder()
        inherited_skills = ""
        try:
            inherited_skills = self.runtime.skills.index_text()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            inherited_skills = ""
        inherited_memory = ""
        try:
            inherited_memory = self.runtime.memory.snapshot() if self.runtime.memory else ""
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            inherited_memory = ""
        inherited_instructions = ""
        try:
            from .prompt import project_instructions
            inherited_instructions = project_instructions(self.runtime.cwd)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            inherited_instructions = ""
        for section in default_sections(cwd=str(child.cwd), model=model,
                                        memory_snapshot=inherited_memory,
                                        skills_index=inherited_skills,
                                        project_instructions=inherited_instructions):
            builder.add(section.name, section.content, section.priority)
        inherited_plan = ""
        try:
            plan_session = parent_session_id or getattr(self.runtime, "session_id", "") or ""
            if plan_session:
                goal_text = self.runtime.goal_store.read(plan_session) or ""
                plan_text = self.runtime.plan_store.read(plan_session) or ""
                inherited_plan = "\n".join(part for part in (goal_text, plan_text) if part)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            inherited_plan = ""
        if inherited_plan:
            builder.add("inherited_plan", inherited_plan, priority=24)
        builder.add("subagent_role", ROLE_PERSONAS.get(role, ROLE_PERSONAS["worker"]), priority=25)
        builder.add("subagent_result_contract", _RESULT_CONTRACT, priority=26)

        loop = AgentLoop(child_kernel, provider, child.pipeline, child.tool_ctx, builder,
                         config=dict(child.config), hooks=None,
                         variables={"cwd": str(child.cwd), "model": model})
        thread = Thread(child_kernel, log=session, engine=loop, cwd=str(child.cwd),
                        trace_id=trace_id, parent_trace_id=parent_trace_id)
        child.tool_ctx.thread = thread
        finished = False
        cancelled = False
        failed_error = ""
        summary = ""
        require_structured = role in ("reviewer", "verifier") or bool(spec.get("require_structured"))
        try:
            thread.start()
            prompt = goal
            if spec.get("context"):
                prompt += "\n\nContext:\n" + str(spec["context"])
            thread.submit(UserInput(prompt))
            deadline = time.time() + timeout
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    cancelled = True
                    try:
                        thread.submit(Interrupt())
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                        pass
                    cancel_event = None  # interrupt once; wait for the abort
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                if thread.wait_idle(timeout=min(0.2, max(0.01, remaining))):
                    finished = True
                    break
            summary = session.last_assistant_text()
            if finished and not cancelled and require_structured:
                parsed = parse_structured_result(summary)
                if not self._valid_structured(parsed, role):
                    thread.submit(UserInput(
                        "Your previous reply did not satisfy the required structured result "
                        "contract. Reply again ending with a fenced json block containing "
                        "summary, files, decisions, todos and verification (include the actual "
                        "checks you ran in verification)."))
                    retry_deadline = time.time() + min(30.0, max(5.0, timeout / 2))
                    while time.time() < retry_deadline:
                        if thread.wait_idle(timeout=min(0.2, max(0.01, retry_deadline - time.time()))):
                            break
                    summary = session.last_assistant_text()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:
            failed_error = f"{type(exc).__name__}: {exc}"
        finally:
            try:
                thread.stop(timeout=3)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass
            try:
                child_kernel.dispose()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                pass
            if worktree_path and (spec.get("cleanup_worktree")
                                  or self.runtime.config.get("subagent_cleanup_worktree")):
                self._cleanup_worktree(worktree_path, branch)

        if failed_error:
            status = "failed"
            summary = summary or failed_error
        elif cancelled:
            status = "cancelled"
        elif finished:
            status = "completed"
        else:
            status = "timeout"
        parsed = parse_structured_result(summary)
        if require_structured and status == "completed" and not self._valid_structured(parsed, role):
            status = "contract_failed"
        structured_valid = bool(parsed) and self._valid_structured(parsed, role)
        clean_summary = str(parsed.get("summary") or "").strip()
        if not clean_summary:
            clean_summary = strip_structured_blocks(summary) if parsed else summary
        files = _clean_list(parsed.get("files") or parsed.get("files_touched")
                            or parsed.get("changed_files"))
        result = SubagentResult(
            id=session.session_id, status=status, summary=clean_summary,
            session_id=session.session_id, files=files,
            decisions=_clean_list(parsed.get("decisions")),
            todos=_clean_list(parsed.get("todos")),
            verification=_clean_list(parsed.get("verification") or parsed.get("checks")),
            structured_valid=structured_valid, worktree=worktree_path, branch=branch,
            trace_id=trace_id, parent_trace_id=parent_trace_id)
        job_row.update({"status": result.status, "result": result.to_dict(),
                        "updated_at": time.time()})
        if failed_error:
            job_row["error"] = failed_error
        self._write_job(job_id, job_row)
        if hooks is not None:
            hooks.run("subagent_stop", {"goal": goal, "role": role, "status": status})
        self._append_ledger({"id": result.id, "goal": goal, "role": role, "depth": self.depth + 1,
                             "parent_session_id": parent_id, "session_id": session.session_id,
                             "status": result.status, "files": len(result.files),
                             "worktree": worktree_path, "branch": branch,
                             "structured_valid": structured_valid,
                             "trace_id": trace_id, "parent_trace_id": parent_trace_id})
        return result

    def spawn_async(self, spec: dict, parent_session_id: str | None = None) -> BackgroundHandle:
        holder: dict = {}
        cancel_event = threading.Event()

        def _target():
            try:
                holder["result"] = self.run_sync(spec, parent_session_id,
                                                 cancel_event=cancel_event, background=True)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError) as exc:  # propagate to result()
                holder["error"] = exc

        # Bounded pool: background subagents share the same concurrency ceiling
        # as inline ones instead of spawning one unbounded thread per task.
        future = _background_pool().submit(_target)
        return BackgroundHandle(_FutureThread(future), holder, cancel=cancel_event.set)

    def max_concurrency(self) -> int:
        try:
            value = int(self.runtime.config.get("subagent_max_concurrency")
                        or self.runtime.config.get("max_parallel_subagents") or 4)
        except (TypeError, ValueError):
            value = 4
        return max(1, min(8, value))

    def delegate(self, tasks: list[dict], parent_session_id: str | None = None,
                 background: bool = False) -> list:
        if background:
            return [self.spawn_async(task, parent_session_id) for task in tasks]
        if len(tasks) <= 1:
            return [self.run_sync(task, parent_session_id) for task in tasks]
        workers = min(self.max_concurrency(), len(tasks))
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="fish-subagent") as pool:
            futures = [pool.submit(self.run_sync, task, parent_session_id) for task in tasks]
            return [future.result() for future in futures]
