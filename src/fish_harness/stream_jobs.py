"""Background streaming turn jobs for the desktop app.

Each job runs one agent turn on a worker thread, captures ``thread/event``
events as they are emitted (assistant deltas, tool results, approval requests)
and exposes them for polling through the desktop API. Approval requests block
the tool pipeline until the desktop UI calls :meth:`TurnJobManager.decide`.

Turns are serialized per session (one active turn at a time) and the
underlying FishRuntime is reused across turns via :mod:`runtime_cache`.
"""
from __future__ import annotations

import threading
import time
import uuid

from . import runtime_cache
from .conversations import ConversationIndex
from .types import Interrupt, Steer, UserInput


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
    def __init__(self, max_jobs: int = 60):
        self._lock = threading.RLock()
        self._jobs: dict[str, dict] = {}
        self._max_jobs = max_jobs
        self._active_sessions: dict[str, str] = {}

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
              agent: str | None = None, provider=None) -> str:
        job_id = uuid.uuid4().hex[:12]
        # Serialize turns per session: a concurrent turn raises SessionBusyError
        # which the API layer maps to HTTP 409.
        self.reserve(session_id, owner=job_id)
        job = {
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
        }
        with self._lock:
            self._jobs[job_id] = job
            if len(self._jobs) > self._max_jobs:
                oldest = sorted(self._jobs.values(), key=lambda item: item["created_at"])
                for stale in oldest[: len(self._jobs) - self._max_jobs]:
                    if stale["status"] != "running":
                        self._jobs.pop(stale["id"], None)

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
                except Exception:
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
            except Exception:
                return
            with job["cond"]:
                # Job-local monotonic sequence: transient deltas and persisted
                # log events share one cursor without touching the session log.
                job["event_counter"] += 1
                record["seq"] = job["event_counter"]
                job["events"].append(record)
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
                thread.start()
                thread.submit(UserInput(text=text))
                finished = thread.wait_idle(timeout=float(run_cfg.get("turn_timeout_seconds", 300) or 300))
                reply = thread.log.last_assistant_text() if thread.log is not None else ""
                aborted = any(item.get("type") == "turn_aborted" for item in job["events"])
                try:
                    ConversationIndex(home).sync()
                except Exception:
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
            except Exception as exc:
                with self._lock:
                    job["status"] = "error"
                    job["error"] = f"{type(exc).__name__}: {exc}"
            finally:
                if listener is not None:
                    try:
                        listener.dispose()
                    except Exception:
                        pass
                if thread is not None:
                    try:
                        thread.stop(timeout=2)
                    except Exception:
                        pass
                # The runtime is cached per session; its MCP clients stay open
                # for the next turn and are closed on LRU eviction.
                self.release(session_id)
                with job["cond"]:
                    job["cond"].notify_all()

        try:
            worker_thread = threading.Thread(target=worker, name=f"fish-turn-{job_id}", daemon=True)
            job["worker"] = worker_thread
            worker_thread.start()
        except Exception:
            self.release(session_id)
            raise
        return job_id

    def get(self, job_id: str, since: int = 0) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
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
                "status": job["status"],
                "reply": job["reply"],
                "error": job["error"],
                "events": events,
                "pending_approvals": pending,
            }

    def wait(self, job_id: str, since: int, last_signature, timeout: float = 1.0):
        """Block until the job produces a new event/state change, or timeout.

        Returns the fresh snapshot when the observable signature changed, or
        ``None`` on timeout (used by SSE to emit keepalive comments).
        """
        deadline = time.time() + max(0.05, float(timeout))
        while True:
            snapshot = self.get(job_id, since)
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
            job["interrupt_requested"] = True
            thread = job.get("thread")
        if thread is not None:
            try:
                thread.submit(Interrupt())
            except Exception:
                return False
            return True
        return True

    def steer(self, job_id: str, text: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return False
            thread = job.get("thread")
        if thread is not None:
            try:
                thread.submit(Steer(text=str(text or "")))
            except Exception:
                return False
            return True
        return False
