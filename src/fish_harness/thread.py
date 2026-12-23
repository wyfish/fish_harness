"""Thread: Op/Event submission queue decoupled from any UI (Codex CLI model).

Clients call :meth:`Thread.submit` with an :class:`Op`; the engine (agent loop)
consumes ops via :meth:`Thread.next_op` and publishes :class:`Event`s through
:meth:`Thread.emit_event`, which appends to the session log, fans out to
``ctx`` listeners and to :meth:`Thread.next_event` consumers (CLI, JSONL exec
and the JSON-RPC app-server all read the same stream).
"""
from __future__ import annotations

import threading
import time
from collections import deque

from .session import SessionLog, now_iso
from .types import Event, Interrupt, Shutdown, Steer


class Thread:
    def __init__(self, ctx, log: SessionLog | None = None, engine=None, cwd: str = ".",
                 trace_id: str | None = None, parent_trace_id: str = ""):
        self.ctx = ctx
        self.log = log
        self.engine = engine
        self.cwd = cwd
        self._cond = threading.Condition()
        self._ops: deque = deque()
        self._events: deque = deque()
        self._steering: list[str] = []
        self._interrupt = False
        self._busy = False
        self._stopped = False
        self._thread: threading.Thread | None = None
        self._op_counter = 0
        self._event_counter = 0
        self._end_seed_done = False
        self.session_id = log.session_id if log else None
        from .tracing import new_trace_id
        self.trace_id = str(trace_id or new_trace_id())
        self.parent_trace_id = str(parent_trace_id or "")

    # -- lifecycle --------------------------------------------------------
    def start(self) -> "Thread":
        if self.engine is None:
            return self
        if self._thread is not None:
            return self
        self._thread = threading.Thread(target=self._run_engine, name="fish-thread", daemon=True)
        self._thread.start()
        return self

    def _run_engine(self):
        try:
            self.engine(self)
        finally:
            with self._cond:
                self._stopped = True
                self._busy = False
                self._cond.notify_all()

    def stop(self, timeout: float = 2.0) -> None:
        if self._thread is not None and self._thread.is_alive():
            with self._cond:
                # Interrupt any in-flight provider/tool call so stop() actually
                # ends the turn instead of queueing a Shutdown behind it.
                self._interrupt = True
                if not any(isinstance(op, Shutdown) for _, op in self._ops):
                    self._op_counter += 1
                    self._ops.append((f"op-{self._op_counter}", Shutdown()))
                    self._busy = True
                self._cond.notify_all()
            self._thread.join(timeout)
        if self.log is not None and not self.is_alive() and not self._end_seed_done:
            try:
                self.log.append_end_seed(reason="thread_stopped")
                self._end_seed_done = True
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass

    def is_alive(self) -> bool:
        return bool(self._thread is not None and self._thread.is_alive())

    # -- submission side --------------------------------------------------
    def submit(self, op) -> str:
        with self._cond:
            self._op_counter += 1
            op_id = f"op-{self._op_counter}"
            if isinstance(op, Steer):
                self._steering.append(op.text)
            if isinstance(op, Interrupt):
                self._interrupt = True
            self._ops.append((op_id, op))
            self._busy = True
            self._cond.notify_all()
        return op_id

    def next_op(self, timeout: float | None = None):
        deadline = None if timeout is None else time.monotonic() + max(0.0, float(timeout))
        with self._cond:
            # Spurious wakeups (e.g. emit_event notifying the same Condition
            # from a background subagent) must NOT make the engine exit: keep
            # waiting until an op arrives or an explicit timeout elapses.
            while not self._ops:
                if deadline is None:
                    self._cond.wait()
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._cond.wait(remaining)
            _, op = self._ops.popleft()
            return op

    def take_steering(self) -> list[str]:
        with self._cond:
            items, self._steering = self._steering, []
            return items

    def clear_interrupt(self) -> None:
        with self._cond:
            self._interrupt = False

    @property
    def interrupted(self) -> bool:
        with self._cond:
            return self._interrupt

    def mark_idle(self) -> None:
        with self._cond:
            if not self._ops:
                self._busy = False
            self._cond.notify_all()

    def wait_idle(self, timeout: float = 2.0) -> bool:
        deadline = None if timeout is None else timeout
        with self._cond:
            ok = self._cond.wait_for(lambda: not self._busy and not self._ops, timeout=deadline)
            return ok

    # -- event side -------------------------------------------------------
    def emit_event(self, type: str, *, persist: bool = True, **data) -> Event:
        """Append an event to the log (default) and broadcast it.

        ``persist=False`` keeps high-frequency transient events (token-level
        streaming deltas) out of the append-only session log while still
        fanning them out to ``next_event`` / ``thread/event`` consumers.
        """
        payload = dict(data)
        payload.setdefault("trace_id", self.trace_id)
        if self.parent_trace_id:
            payload.setdefault("parent_trace_id", self.parent_trace_id)
        if persist and self.log is not None:
            event = self.log.append(type, **payload)
        else:
            self._event_counter += 1
            event = Event(seq=0, ts=now_iso(), type=type, data=payload)
        with self._cond:
            self._events.append(event)
            self._cond.notify_all()
        self.ctx.emit("thread/event", event=event)
        return event

    def next_event(self, timeout: float | None = None) -> Event | None:
        with self._cond:
            if not self._events:
                self._cond.wait(timeout)
            if not self._events:
                return None
            return self._events.popleft()

    def drain_events(self) -> list[Event]:
        with self._cond:
            items = list(self._events)
            self._events.clear()
            return items
