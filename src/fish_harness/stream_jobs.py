"""Background streaming turn jobs for the desktop app.

Each job runs one agent turn on a worker thread, captures ``thread/event``
events as they are emitted (assistant deltas, tool results, approval requests)
and exposes them for polling through the desktop API. Approval requests block
the tool pipeline until the desktop UI calls :meth:`TurnJobManager.decide`.

Turns are serialized per session (one active turn at a time) and the
underlying FishRuntime is reused across turns via :mod:`runtime_cache`.
"""
from __future__ import annotations

import contextlib
import json
import os
import pathlib
import threading
import time
import uuid
from datetime import datetime, timezone

from . import runtime_cache
from .conversations import ConversationIndex
from .platform_utils import file_lock
from .types import Interrupt, Steer, UserInput


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class SessionBusyError(RuntimeError):
    """Raised when a turn is already running for the target session."""


def run_signature(snapshot: dict):
    """Comparable observable state of a job snapshot for SSE change detection."""
    events = snapshot.get("events") or []
    pending = snapshot.get("pending_approvals") or []
    return (
        tuple(int(ev.get("seq") or 0) for ev in events),
        snapshot.get("status"),
        tuple(item.get("request_id") for item in pending),
        snapshot.get("reply") or "",
        snapshot.get("error") or "",
    )


class TurnJobManager:
    def __init__(self, max_jobs: int = 60, home=None, max_job_bytes: int = 5_000_000,
                 max_persisted_jobs: int = 120):
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._max_jobs = max_jobs
        self._max_job_bytes = max(64_000, int(max_job_bytes or 5_000_000))
        self._max_persisted_jobs = max(10, int(max_persisted_jobs or 120))
        self._active_sessions: dict[str, str] = {}
        self._homes: list[pathlib.Path] = []
        if home is not None:
            self._remember_home(home)

    # -- durable job journal ---------------------------------------------
    def _remember_home(self, home) -> pathlib.Path:
        path = pathlib.Path(home)
        with self._lock:
            if path not in self._homes:
                self._homes.append(path)
        return path

    @staticmethod
    def _job_dir(home) -> pathlib.Path:
        return pathlib.Path(home) / "turn_jobs"

    @staticmethod
    def _job_file(home, job_id: str) -> pathlib.Path:
        return TurnJobManager._job_dir(home) / f"{job_id}.json"

    def _job_meta(self, job: dict) -> dict:
        return {
            "id": job["id"],
            "session_id": job.get("session_id"),
            "status": job.get("status"),
            "reply": job.get("reply") or "",
            "error": job.get("error") or "",
            "created_at": job.get("created_at"),
            "updated_at": time.time(),
            "event_counter": int(job.get("event_counter") or 0),
            "idempotency_key": job.get("idempotency_key") or "",
            "agent": job.get("agent") or "",
            "pid": os.getpid(),
        }

    def _persist_job(self, job: dict) -> None:
        home = job.get("home")
        if not home:
            return
        try:
            directory = self._job_dir(home)
            directory.mkdir(parents=True, exist_ok=True)
            path = self._job_file(home, job["id"])
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(self._job_meta(job), ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            pass

    def _append_job_event(self, job: dict, record: dict) -> None:
        home = job.get("home")
        if not home:
            return
        try:
            directory = self._job_dir(home)
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{job['id']}.events.jsonl"
            line = json.dumps(record, ensure_ascii=False) + "\n"
            try:
                if path.is_file() and path.stat().st_size + len(line.encode("utf-8")) > self._max_job_bytes:
                    backup = directory / f"{job['id']}.events.1.jsonl"
                    try:
                        os.replace(path, backup)
                    except OSError:
                        pass
            except OSError:
                pass
            with path.open("a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass

    @staticmethod
    def _read_job_events(home, job_id: str) -> list[dict]:
        directory = TurnJobManager._job_dir(home)
        rows: list[dict] = []
        for name in (f"{job_id}.events.1.jsonl", f"{job_id}.events.jsonl"):
            path = directory / name
            if not path.is_file():
                continue
            try:
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(item, dict):
                        rows.append(item)
            except OSError:
                continue
        rows.sort(key=lambda item: int(item.get("seq") or 0))
        return rows

    def _load_persisted_job(self, home, job_id: str) -> dict | None:
        path = self._job_file(home, job_id)
        if not path.is_file():
            return None
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(meta, dict) or meta.get("id") != job_id:
            return None
        events = self._read_job_events(home, job_id)
        status = str(meta.get("status") or "error")
        error = str(meta.get("error") or "")
        recovered = False
        if status == "running":
            # Only treat the job as crashed when its owning process is gone;
            # another backend sharing this home may still be running it.
            owner_pid = meta.get("pid")
            owner_alive = False
            if isinstance(owner_pid, int) and owner_pid > 0 and owner_pid != os.getpid():
                try:
                    from .platform_utils import pid_alive
                    owner_alive = pid_alive(owner_pid)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    owner_alive = False
            if not owner_alive:
                status = "interrupted"
                error = "backend restarted during turn"
                recovered = True
                seq = max([int(item.get("seq") or 0) for item in events] + [int(meta.get("event_counter") or 0)]) + 1
                events.append({"seq": seq, "ts": _utc_iso(), "type": "turn_aborted",
                               "data": {"reason": "crash_recovered"}})
                meta["event_counter"] = seq
        job: dict = {
            "id": job_id,
            "session_id": meta.get("session_id") or "",
            "status": status,
            "reply": meta.get("reply") or "",
            "error": error,
            "events": events,
            "event_counter": max([int(item.get("seq") or 0) for item in events] + [int(meta.get("event_counter") or 0)]),
            "approvals": {},
            "thread": None,
            "runtime": None,
            "created_at": float(meta.get("created_at") or time.time()),
            "interrupt_requested": False,
            "cond": threading.Condition(),
            "home": pathlib.Path(home),
            "idempotency_key": meta.get("idempotency_key") or "",
            "agent": meta.get("agent") or "",
            "persisted": True,
        }
        try:
            job["disk_mtime"] = path.stat().st_mtime_ns
        except OSError:
            job["disk_mtime"] = 0
        if recovered:
            self._persist_job(job)
            try:
                if events:
                    self._append_job_event(job, events[-1])
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            try:
                from .session import SessionStore
                store = SessionStore(pathlib.Path(home) / "sessions")
                session_id = str(job.get("session_id") or "")
                if session_id:
                    log = store.open(session_id)
                    log.recover_unfinished_turn("crash_recovered")
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        return job

    def _find_idempotent(self, home, key: str) -> dict | None:
        if not key:
            return None
        directory = self._job_dir(home)
        if not directory.is_dir():
            return None
        try:
            files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return None
        for path in files[:200]:
            try:
                meta = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(meta, dict) and meta.get("idempotency_key") == key:
                job_id = str(meta.get("id") or "")
                if not job_id:
                    continue
                with self._lock:
                    existing = self._jobs.get(job_id)
                if existing is not None:
                    return existing
                return self._load_persisted_job(home, job_id)
        return None

    def _prune_persisted(self, home) -> None:
        directory = self._job_dir(home)
        if not directory.is_dir():
            return
        try:
            metas = sorted(directory.glob("*.json"),
                           key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            return
        for path in metas[self._max_persisted_jobs:]:
            job_id = path.stem
            with self._lock:
                active = self._jobs.get(job_id)
            if active is not None and active.get("status") == "running":
                continue
            for candidate in (path, directory / f"{job_id}.events.jsonl",
                              directory / f"{job_id}.events.1.jsonl"):
                try:
                    candidate.unlink()
                except OSError:
                    pass

    # -- session serialization -------------------------------------------
    def is_busy(self, session_id: str) -> bool:
        with self._lock:
            return str(session_id) in self._active_sessions

    def reserve(self, session_id: str, owner: str = "sync") -> None:
        with self._lock:
            if str(session_id) in self._active_sessions:
                raise SessionBusyError(
                    f"session busy: another turn is running for {session_id}")
            self._active_sessions[str(session_id)] = str(owner)

    def release(self, session_id: str) -> None:
        with self._lock:
            self._active_sessions.pop(str(session_id), None)

    def start(self, console, home, cfg: dict, text: str, session_id: str,
              agent: str | None = None, provider=None, idempotency_key: str | None = None) -> str:
        home_path = self._remember_home(home)
        if idempotency_key:
            existing = self._find_idempotent(home_path, idempotency_key)
            if existing is not None:
                with self._lock:
                    self._jobs.setdefault(existing["id"], existing)
                return existing["id"]
        job_id = uuid.uuid4().hex[:12]
        # Serialize turns per session: a concurrent turn raises SessionBusyError
        # which the API layer maps to HTTP 409.  The file lock extends this to
        # other processes/backends sharing the same home directory.
        self.reserve(session_id, owner=job_id)
        lock_stack = contextlib.ExitStack()
        try:
            lock_path = home_path / "turn_locks" / f"{session_id}.lock"
            locked = lock_stack.enter_context(file_lock(lock_path, blocking=False))
            if not locked:
                lock_stack.close()
                self.release(session_id)
                raise SessionBusyError(
                    f"session busy: another process is running a turn for {session_id}")
        except SessionBusyError:
            raise
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            lock_stack.close()
            self.release(session_id)
            raise
        job: dict = {
            "id": job_id,
            "session_id": session_id,
            "status": "running",
            "reply": "",
            "error": "",
            "events": [],
            "event_counter": 0,
            "approvals": {},
            "thread": None,
            "runtime": None,
            "created_at": time.time(),
            "interrupt_requested": False,
            "cond": threading.Condition(),
            "home": home_path,
            "idempotency_key": idempotency_key or "",
            "agent": agent or "",
            "lock_stack": lock_stack,
        }
        with self._lock:
            self._jobs[job_id] = job
            if len(self._jobs) > self._max_jobs:
                oldest = sorted(self._jobs.values(), key=lambda item: item["created_at"])
                for stale in oldest[: len(self._jobs) - self._max_jobs]:
                    if stale["status"] != "running":
                        self._jobs.pop(stale["id"], None)
        self._persist_job(job)
        try:
            self._prune_persisted(home_path)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass

        def approval_handler(request):
            request_id = uuid.uuid4().hex[:10]
            flag = threading.Event()
            info = {
                "event": flag,
                "decision": None,
                "tool": getattr(request, "tool", ""),
                "arguments": dict(getattr(request, "args", {}) or {}),
                "reason": getattr(request, "reason", "") or "",
            }
            with self._lock:
                job["approvals"][request_id] = info
            thread = job.get("thread")
            if thread is not None:
                try:
                    thread.emit_event("approval_request", request_id=request_id,
                                      tool=info["tool"], arguments=info["arguments"],
                                      reason=info["reason"])
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            timeout = float(cfg.get("approval_timeout_seconds", 120) or 120)
            deadline = time.time() + timeout
            ok = False
            while time.time() < deadline:
                if flag.wait(0.15):
                    ok = bool(info.get("decision"))
                    break
                if job.get("interrupt_requested"):
                    break
            with self._lock:
                job["approvals"].pop(request_id, None)
            return ok

        def on_event(**payload):
            event = payload.get("event")
            if event is None:
                return
            try:
                record = event.to_dict()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                return
            # Transient events (seq == 0: token deltas, reasoning deltas) stay in
            # memory for SSE live view; only persistent events go to the journal.
            transient = int(record.get("seq") or 0) == 0
            with job["cond"]:
                # Job-local monotonic sequence: transient deltas and persisted
                # log events share one cursor without touching the session log.
                job["event_counter"] += 1
                record["seq"] = job["event_counter"]
                job["events"].append(record)
                if not transient:
                    self._append_job_event(job, record)
                job["cond"].notify_all()

        def worker():
            runtime = None
            thread = None
            listener = None
            try:
                run_cfg = dict(cfg)
                run_cfg["stream_responses"] = True
                runtime, _reused = runtime_cache.get_runtime(
                    session_id=session_id, home=home, cwd=console.cwd, cfg=run_cfg,
                    agent=agent, provider=provider, approval_handler=approval_handler)
                job["runtime"] = runtime
                listener = runtime.kernel.on("thread/event", on_event)
                session = runtime.sessions.open(session_id)
                thread = runtime.create_thread(session=session)
                job["thread"] = thread
                job["trace_id"] = getattr(thread, "trace_id", "") or ""
                thread.start()
                thread.submit(UserInput(text=text))
                finished = thread.wait_idle(timeout=float(run_cfg.get("turn_timeout_seconds", 300) or 300))
                reply = thread.log.last_assistant_text() if thread.log is not None else ""
                aborted = any(item.get("type") == "turn_aborted" for item in job["events"])
                try:
                    ConversationIndex(home).sync()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                with self._lock:
                    job["reply"] = reply
                    if not finished:
                        job["status"] = "timeout"
                        job["error"] = "turn timed out"
                    elif aborted:
                        job["status"] = "aborted"
                    else:
                        job["status"] = "completed"
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                with self._lock:
                    job["status"] = "error"
                    job["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                if listener is not None:
                    try:
                        listener.dispose()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                if thread is not None:
                    try:
                        thread.stop(timeout=2)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                # The runtime is cached per session; its MCP clients stay open
                # for the next turn and are closed on LRU eviction.
                self.release(session_id)
                try:
                    self._persist_job(job)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                stack = job.get("lock_stack")
                if stack is not None:
                    try:
                        stack.close()
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                with job["cond"]:
                    job["cond"].notify_all()

        try:
            worker_thread = threading.Thread(target=worker, name=f"fish-turn-{job_id}", daemon=True)
            job["worker"] = worker_thread
            worker_thread.start()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            self.release(session_id)
            try:
                lock_stack.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            raise
        return job_id

    def get(self, job_id: str, since: int = 0, home=None) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            candidates: list = []
            if home is not None:
                candidates.append(pathlib.Path(home))
            with self._lock:
                candidates.extend(self._homes)
            candidates.append(pathlib.Path.home() / ".fish_harness")
            seen = set()
            for candidate in candidates:
                key = str(candidate)
                if key in seen:
                    continue
                seen.add(key)
                loaded = self._load_persisted_job(candidate, job_id)
                if loaded is not None:
                    with self._lock:
                        self._jobs[job_id] = loaded
                    job = loaded
                    break
        if job is not None and job.get("persisted") and job.get("thread") is None:
            disk = pathlib.Path(str(job.get("disk_path") or self._job_file(job.get("home") or home, job_id)))
            try:
                mtime = disk.stat().st_mtime_ns
            except OSError:
                mtime = 0
            stale = bool(mtime) and (mtime != job.get("disk_mtime")
                                     or str(job.get("status")) == "running")
            if stale:
                reloaded = self._load_persisted_job(job.get("home") or home, job_id)
                if reloaded is not None:
                    with self._lock:
                        self._jobs[job_id] = reloaded
                    job = reloaded
        if job is None:
            return None
        with self._lock:
            events = [item for item in list(job["events"])
                      if int(item.get("seq") or 0) > int(since or 0)]
            pending = []
            for request_id, info in job["approvals"].items():
                if info.get("decision") is None:
                    pending.append({
                        "request_id": request_id,
                        "tool": info.get("tool", ""),
                        "arguments": info.get("arguments", {}),
                        "reason": info.get("reason", ""),
                    })
            return {
                "job_id": job_id,
                "session_id": job["session_id"],
                "trace_id": job.get("trace_id") or "",
                "status": job["status"],
                "reply": job["reply"],
                "error": job["error"],
                "events": events,
                "pending_approvals": pending,
            }

    def latest_for_session(self, session_id: str, home=None) -> dict | None:
        """Snapshot of the newest running job for a session (desktop reattach)."""
        sid = str(session_id or "")
        if not sid:
            return None
        candidates: list[tuple[float, str, object]] = []
        with self._lock:
            for job_id, job in self._jobs.items():
                if str(job.get("session_id") or "") == sid and job.get("thread") is not None:
                    candidates.append((float(job.get("created_at") or 0), job_id,
                                       job.get("home") or home))
        homes: list = []
        if home is not None:
            homes.append(pathlib.Path(home))
        with self._lock:
            homes.extend(self._homes)
        homes.append(pathlib.Path.home() / ".fish_harness")
        seen = set()
        for candidate_home in homes:
            key = str(candidate_home)
            if key in seen:
                continue
            seen.add(key)
            directory = self._job_dir(candidate_home)
            if not directory.is_dir():
                continue
            try:
                files = sorted(directory.glob("*.json"), key=lambda p: p.stat().st_mtime,
                               reverse=True)[:200]
            except OSError:
                continue
            seen_jobs = {job_id for _c, job_id, _h in candidates}
            for path in files:
                try:
                    meta = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                if not isinstance(meta, dict) or str(meta.get("session_id") or "") != sid:
                    continue
                meta_id = str(meta.get("id") or "")
                if not meta_id or meta_id in seen_jobs:
                    continue
                seen_jobs.add(meta_id)
                candidates.append((float(meta.get("created_at") or 0), meta_id, candidate_home))
        for _created, job_id, job_home in sorted(candidates, key=lambda item: item[0], reverse=True):
            snapshot = self.get(job_id, 0, home=job_home)
            if snapshot and snapshot.get("status") == "running":
                return snapshot
        return None

    def wait(self, job_id: str, since: int, last_signature, timeout: float = 1.0, home=None):
        """Block until the job produces a new event/state change, or timeout.

        Returns the fresh snapshot when the observable signature changed, or
        ``None`` on timeout (used by SSE to emit keepalive comments).
        """
        deadline = time.time() + max(0.05, float(timeout))
        while True:
            snapshot = self.get(job_id, since, home=home)
            if snapshot is None:
                return None
            if run_signature(snapshot) != last_signature:
                return snapshot
            remaining = deadline - time.time()
            if remaining <= 0:
                return None
            with self._lock:
                job = self._jobs.get(job_id)
                condition = job.get("cond") if job is not None else None
            if condition is None:
                time.sleep(min(0.05, remaining))
                continue
            with condition:
                condition.wait(timeout=min(0.25, max(0.01, remaining)))

    def decide(self, job_id: str, request_id: str, allow: bool) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            info = job["approvals"].get(request_id)
            if info is None or info.get("decision") is not None:
                return False
            info["decision"] = bool(allow)
            info["event"].set()
            return True

    def interrupt(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            if job.get("status") != "running":
                return False
            job["interrupt_requested"] = True
            thread = job.get("thread")
        if thread is not None:
            try:
                thread.submit(Interrupt())
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                return False
            return True
        return True

    def steer(self, job_id: str, text: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or job.get("status") != "running":
                return False
            thread = job.get("thread")
        if thread is not None:
            try:
                thread.submit(Steer(text=str(text or "")))
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                return False
            return True
        return False
