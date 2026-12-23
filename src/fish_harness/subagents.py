"""Subagents: isolated child sessions with tool filtering, depth limits and
background result delivery (Hermes delegation + Claude Code subagents).
"""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from .loop import AgentLoop
from .prompt import PromptBuilder, default_sections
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
_RESULT_CONTRACT = (
    "When done, end your reply with a fenced json block:\n"
    "```json\n{\"summary\": \"one line result\", \"files\": [\"path\"], "
    "\"decisions\": [\"decision\"], \"todos\": [\"follow-up\"], "
    "\"verification\": [\"check run\"]}\n```\n"
    "Omit empty fields; the parent receives this structured result.")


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

    def to_dict(self) -> dict:
        return {"id": self.id, "status": self.status, "summary": self.summary,
                "session_id": self.session_id, "files": list(self.files),
                "decisions": list(self.decisions), "todos": list(self.todos),
                "verification": list(self.verification)}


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
        except Exception:
            return False

    def result(self, timeout: float = 30.0) -> SubagentResult:
        self._thread.join(timeout)
        if "error" in self._holder:
            raise self._holder["error"]
        if self._thread.is_alive() and "result" not in self._holder:
            return SubagentResult(status="timeout")
        return self._holder.get("result", SubagentResult(status="failed"))


class SubagentManager:
    def __init__(self, runtime, depth: int | None = None):
        self.runtime = runtime
        self._depth = depth
        self.max_depth = int(runtime.config.get("max_spawn_depth", 3))

    @property
    def depth(self) -> int:
        return self.runtime.depth if self._depth is None else self._depth

    def _filtered_names(self, role: str = "worker", allowed=None) -> list[str]:
        names = []
        for name in self.runtime.registry.names():
            tool = self.runtime.registry.get(name)
            if tool is None:
                continue
            if role in ("scout", "reviewer") and not tool.read_only:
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
                 cancel_event: threading.Event | None = None) -> SubagentResult:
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
        if hooks is not None:
            hooks.run("subagent_start", {"goal": goal, "role": role, "depth": self.depth + 1})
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
        except Exception:
            pass
        registry = ToolRegistry()
        for name in names:
            tool = self.runtime.registry.get(name)
            if tool is not None:
                registry.register(tool)
        child = self.runtime.clone(registry=registry, kernel=child_kernel,
                                   depth=self.depth + 1, tool_names=set(names))
        provider = child.provider_factory()
        model = child.config.get("model", "mock")
        parent_id = parent_session_id or getattr(self.runtime, "session_id", None)
        if parent_id is None:
            parent_log = self.runtime.sessions.create(cwd=str(self.runtime.cwd), model=model)
            parent_id = parent_log.session_id
            self.runtime.session_id = parent_id
        session = None
        if spec.get("fork") and parent_id:
            # Fork mode: inherit the parent transcript (shared cache prefix).
            try:
                session = child.sessions.fork(parent_id)
            except Exception:
                session = None
        if session is None:
            session = child.sessions.create(cwd=str(child.cwd), model=model,
                                            parent_id=parent_id, extra={"source": "subagent"})
        child.session_id = session.session_id
        child._fact_ledger = None

        builder = PromptBuilder()
        for section in default_sections(cwd=str(child.cwd), model=model):
            builder.add(section.name, section.content, section.priority)
        builder.add("subagent_role", ROLE_PERSONAS.get(role, ROLE_PERSONAS["worker"]), priority=25)
        builder.add("subagent_result_contract", _RESULT_CONTRACT, priority=26)

        loop = AgentLoop(child_kernel, provider, child.pipeline, child.tool_ctx, builder,
                         config=dict(child.config), hooks=None,
                         variables={"cwd": str(child.cwd), "model": model})
        thread = Thread(child_kernel, log=session, engine=loop, cwd=str(child.cwd))
        child.tool_ctx.thread = thread
        thread.start()
        finished = False
        cancelled = False
        try:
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
                    except Exception:
                        pass
                    cancel_event = None  # interrupt once; wait for the abort
                remaining = deadline - time.time()
                if remaining <= 0:
                    break
                if thread.wait_idle(timeout=min(0.2, max(0.01, remaining))):
                    finished = True
                    break
        finally:
            thread.stop(timeout=3)
            try:
                child_kernel.dispose()
            except Exception:
                pass
        summary = session.last_assistant_text()
        if cancelled:
            status = "cancelled"
        elif finished:
            status = "completed"
        else:
            status = "timeout"
        if hooks is not None:
            hooks.run("subagent_stop", {"goal": goal, "role": role, "status": status})
        parsed = parse_structured_result(summary)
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
            verification=_clean_list(parsed.get("verification") or parsed.get("checks")))
        self._append_ledger({"id": result.id, "goal": goal, "role": role, "depth": self.depth + 1,
                             "parent_session_id": parent_id, "session_id": session.session_id,
                             "status": result.status, "files": len(result.files)})
        return result

    def spawn_async(self, spec: dict, parent_session_id: str | None = None) -> BackgroundHandle:
        holder: dict = {}
        cancel_event = threading.Event()

        def _target():
            try:
                holder["result"] = self.run_sync(spec, parent_session_id,
                                                 cancel_event=cancel_event)
            except Exception as exc:  # propagate to result()
                holder["error"] = exc

        thread = threading.Thread(target=_target, name="fish-subagent", daemon=True)
        thread.start()
        return BackgroundHandle(thread, holder, cancel=cancel_event.set)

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
