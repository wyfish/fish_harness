"""Append-only, replayable session log ("model-visible means logged").

Each session is one JSONL file: ``<root>/<session_id>.jsonl``. The log is the
single source of truth; ``messages()`` derives the model view by projection,
``fork()`` creates an independent child session, and resuming simply re-reads
the file (DeepSeek Harness event sourcing + Codex rollout persistence).
"""
from __future__ import annotations

import contextlib
import json
import os
import pathlib
import re
import threading
import time
import uuid
from datetime import datetime, timezone

import importlib

try:  # POSIX advisory file lock for cross-process append safety
    _fcntl = importlib.import_module("fcntl")
except ImportError:  # pragma: no cover - non-POSIX
    _fcntl = None

_msvcrt = None
if os.name == "nt":  # pragma: no cover - Windows only
    try:
        _msvcrt = importlib.import_module("msvcrt")
    except ImportError:
        _msvcrt = None

from .types import Event, Message, ToolCall

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}
_PATH_TAIL: dict[str, int] = {}
_PATH_SIZE: dict[str, int] = {}


def _path_key(path) -> str:
    try:
        return str(pathlib.Path(path).resolve())
    except (OSError, RuntimeError):
        return str(path)


def _path_lock(key: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock


@contextlib.contextmanager
def _cross_process_lock(path: pathlib.Path | None):
    """Advisory inter-process lock guarding JSONL append/refresh/repair.

    Uses a sidecar ``<log>.lock`` file: flock(2) on POSIX, msvcrt.locking on
    Windows, degrading to the in-process lock where neither exists.
    """
    if path is None:
        yield
        return
    lock_path = path.with_name(path.name + ".lock")
    fd = None
    try:
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    except OSError:
        yield
        return
    locked = False
    try:
        if _fcntl is not None:
            try:
                _fcntl.flock(fd, _fcntl.LOCK_EX)
                locked = True
            except OSError:
                pass
        elif _msvcrt is not None:
            try:
                locking = getattr(_msvcrt, "locking")
                lock_mode = getattr(_msvcrt, "LK_LOCK")
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"\0")
                os.lseek(fd, 0, os.SEEK_SET)
                locking(fd, lock_mode, 1)
                locked = True
            except OSError:
                pass
        yield
    finally:
        if locked:
            try:
                if _fcntl is not None:
                    _fcntl.flock(fd, _fcntl.LOCK_UN)
                elif _msvcrt is not None:
                    os.lseek(fd, 0, os.SEEK_SET)
                    getattr(_msvcrt, "locking")(fd, getattr(_msvcrt, "LK_UNLCK"), 1)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass


def _parse_events(raw: str) -> tuple[list[Event], bool]:
    events: list[Event] = []
    damaged = False
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
            if not isinstance(data, dict):
                raise ValueError("event must be an object")
            seq = data["seq"]
            ts = data["ts"]
            etype = data["type"]
            if not isinstance(seq, int) or not isinstance(ts, str) or not isinstance(etype, str):
                raise ValueError("malformed event envelope")
            payload = data.get("data") or {}
            if not isinstance(payload, dict):
                raise ValueError("malformed event data")
        except (ValueError, KeyError, TypeError):
            damaged = True
            continue
        events.append(Event(seq=seq, ts=ts, type=etype, data=payload))
    return events, damaged


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionLog:
    def __init__(self, path: pathlib.Path | None = None, session_id: str = "",
                 parent_id: str | None = None, events: list[Event] | None = None):
        self.path = path
        self.session_id = session_id
        self.parent_id = parent_id
        self.events: list[Event] = list(events or ())
        self._key = _path_key(path) if path is not None else ""
        self._lock = _path_lock(self._key) if self._key else threading.RLock()
        if self._key and self.events:
            with self._lock:
                _PATH_TAIL[self._key] = max(
                    int(_PATH_TAIL.get(self._key, 0)), self.events[-1].seq)
        if self._key and self.path is not None:
            try:
                if self.path.is_file():
                    _PATH_SIZE[self._key] = int(self.path.stat().st_size)
            except OSError:
                pass

    def _sync_from_disk_locked(self) -> None:
        """Refresh local projection if another process appended/rewrote the file.

        Caller must hold both the in-process RLock and the inter-process flock.
        """
        if self._key and self.path is not None and self.path.is_file():
            try:
                size = int(self.path.stat().st_size)
            except OSError:
                return
            local_last = self.events[-1].seq if self.events else 0
            tail = int(_PATH_TAIL.get(self._key, 0))
            known_size = _PATH_SIZE.get(self._key)
            if known_size == size and tail <= local_last and self.events:
                return
            try:
                raw = self.path.read_text(encoding="utf-8", errors="replace")
                refreshed, _damaged = _parse_events(raw)
            except OSError:
                return
            if refreshed:
                self.events = refreshed
            _PATH_TAIL[self._key] = max(
                tail, self.events[-1].seq if self.events else 0)
            _PATH_SIZE[self._key] = size

    # -- writing ----------------------------------------------------------
    def append(self, type: str, **data) -> Event:
        with self._lock:
            if self.path is not None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            with _cross_process_lock(self.path):
                return self._append_locked(type, data)

    def _append_locked(self, type: str, data: dict) -> Event:
        """Append while the caller already holds both the RLock and file lock."""
        if self._key:
            self._sync_from_disk_locked()
        local_last = self.events[-1].seq if self.events else 0
        tail = int(_PATH_TAIL.get(self._key, 0)) if self._key else 0
        seq = max(local_last, tail) + 1
        event = Event(seq=seq, ts=now_iso(), type=type, data=data)
        self.events.append(event)
        if self.path is not None:
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event.to_dict(), ensure_ascii=False) + "\n")
                fh.flush()
                if os.environ.get("FISH_SESSION_FSYNC", "1") != "0":
                    try:
                        os.fsync(fh.fileno())
                    except OSError:
                        pass
            if self._key:
                try:
                    _PATH_SIZE[self._key] = int(self.path.stat().st_size)
                except OSError:
                    pass
        if self._key:
            _PATH_TAIL[self._key] = seq
        return event

    # -- reading ----------------------------------------------------------
    SURFACE_REPLACEMENT_EVENTS = ("compaction", "tool_prune", "checkpoint/restore")

    def surface_generation(self) -> int:
        """Monotonic count of surface-replacement events (commit/prune/restore)."""
        return sum(1 for event in self.events
                   if event.type in self.SURFACE_REPLACEMENT_EVENTS)

    def latest_end_seed_seq(self) -> int:
        """Seq of the newest lifecycle end-seed, or 0 when none exists.

        A compaction/start at or before the newest end-seed belongs to a
        previous session lifetime and must not block the current one.
        """
        for event in reversed(self.events):
            if event.type == "session/end-seed":
                return event.seq
        return 0

    def append_end_seed(self, reason: str = "") -> Event | None:
        try:
            return self.append("session/end-seed", reason=reason)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            return None

    def active_compaction_start(self):
        """Return the newest unmatched compaction/start in the current epoch."""
        boundary = self.latest_end_seed_seq()
        active: dict = {}
        for event in self.events:
            if event.seq <= boundary:
                continue
            if event.type == "compaction/start":
                key = str(event.data.get("compaction_id") or f"seq-{event.seq}")
                active[key] = event
            elif event.type == "compaction/end":
                key = str(event.data.get("compaction_id") or "")
                active.pop(key, None)
        if not active:
            return None
        return list(active.values())[-1]

    def raw_messages(self) -> list[Message]:
        """Project raw message events only, ignoring compaction/prune/restore.

        Used to rehydrate a summary chain from original history when
        summary-of-summary depth exceeds the configured limit.
        """
        out: list[Message] = []
        for event in self.events:
            if event.type == "user_message":
                out.append(Message(role="user", content=event.data.get("text", ""), seq=event.seq))
            elif event.type == "assistant_message":
                calls = [ToolCall(c.get("id", ""), c.get("name", ""), c.get("arguments") or {})
                         for c in event.data.get("tool_calls") or []]
                out.append(Message(role="assistant", content=event.data.get("text", ""),
                                   tool_calls=calls, seq=event.seq))
            elif event.type == "tool_result":
                out.append(Message(role="tool", content=event.data.get("content", ""),
                                   tool_call_id=event.data.get("tool_call_id"),
                                   name=event.data.get("name"), seq=event.seq))
        return out

    def recover_orphan_compaction(self, current_pid: int | None = None):
        """Close an orphan compaction/start left by a dead owner process.

        A start owned by the current process is treated as an active compaction
        and is never auto-closed.  Starts with a dead/missing owner are closed
        with compaction/end(error=orphan_start) so future compactions are not
        permanently blocked; raw history remains untouched.
        """
        with self._lock:
            with _cross_process_lock(self.path):
                return self._recover_orphan_compaction_locked(current_pid)

    def _recover_orphan_compaction_locked(self, current_pid: int | None = None):
        if self._key:
            self._sync_from_disk_locked()
        current_pid = os.getpid() if current_pid is None else int(current_pid)
        start = self.active_compaction_start()
        if start is None:
            return None
        owner = start.data.get("owner")
        pid = owner.get("pid") if isinstance(owner, dict) else owner
        from .context_runtime import boot_id
        if isinstance(owner, dict) and owner.get("boot_id"):
            if owner.get("boot_id") != boot_id():
                # Previous boot: owner cannot still be alive even if pid was reused.
                pid = None
        if isinstance(pid, int) and pid > 0 and pid == current_pid:
            compaction_id = str(start.data.get("compaction_id") or f"seq-{start.seq}")
            try:
                from .context_runtime import is_compaction_active
                if is_compaction_active(compaction_id):
                    return None
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                return None
            # Same pid but no live compaction call registered: the writer died
            # (crash/exception) — treat as an orphan instead of blocking forever.
            pid = None
        if isinstance(pid, int) and pid > 0:
            from .platform_utils import pid_alive
            if pid_alive(pid):
                return None
        compaction_id = str(start.data.get("compaction_id") or f"seq-{start.seq}")
        return self._append_locked(
            "compaction/end",
            {"compaction_id": compaction_id,
             "error": {"code": "orphan_start",
                       "message": "unmatched compaction/start recovered on open"},
             "recovered": True})

    def recover_unfinished_turn(self, reason: str = "crash_recovered") -> Event | None:
        """Append a terminal ``turn_aborted`` when a prior turn crashed mid-way.

        Only acts when the newest turn boundary event is a ``turn_started``
        without a matching ``turn_completed``/``turn_aborted``.  Raw history and
        tool results stay untouched; the abort marker keeps replay/UI state
        consistent and makes the interruption auditable.
        """
        last_boundary = None
        for event in reversed(self.events):
            if event.type in ("turn_started", "turn_completed", "turn_aborted"):
                last_boundary = event
                break
        if last_boundary is None or last_boundary.type != "turn_started":
            return None
        return self.append("turn_aborted", reason=str(reason or "crash_recovered"),
                           recovered=True)

    def messages(self) -> list[Message]:
        """Project the event log into the model-visible message list.

        ``tool_prune`` events overlay deterministic stubs onto earlier tool
        results without rewriting raw events, so ``session_search`` can still
        recover the original output.
        """
        out: list[Message] = []
        pruned: dict[int, str] = {}
        for event in self.events:
            if event.type == "user_message":
                out.append(Message(role="user", content=event.data.get("text", ""), seq=event.seq))
            elif event.type == "assistant_message":
                calls = [ToolCall(c.get("id", ""), c.get("name", ""), c.get("arguments") or {})
                         for c in event.data.get("tool_calls") or []]
                out.append(Message(role="assistant", content=event.data.get("text", ""),
                                   tool_calls=calls, seq=event.seq))
            elif event.type == "tool_result":
                content = pruned.get(event.seq, event.data.get("content", ""))
                out.append(Message(role="tool", content=content,
                                   tool_call_id=event.data.get("tool_call_id"),
                                   name=event.data.get("name"), seq=event.seq))
            elif event.type == "tool_prune":
                for item in event.data.get("replacements") or []:
                    if not isinstance(item, dict):
                        continue
                    seq = item.get("seq")
                    content = item.get("content")
                    if isinstance(seq, int) and isinstance(content, str):
                        pruned[seq] = content
                        for message in out:
                            if getattr(message, "seq", None) == seq and message.role == "tool":
                                message.content = content
            elif event.type == "compaction":
                out = [Message(role="user",
                               content="[compaction summary]\n" + event.data.get("summary", ""))]
                for item in event.data.get("tail") or []:
                    if isinstance(item, dict):
                        out.append(Message.from_dict(item))
                    elif isinstance(item, Message):
                        out.append(item)
            elif event.type == "checkpoint/restore":
                out = [Message.from_dict(item) for item in event.data.get("messages") or []
                       if isinstance(item, dict)]
            elif event.type == "subagent_result":
                # Background subagent results are delivered as an event; project
                # them into the model-visible history so the next turn sees them.
                try:
                    summary = json.dumps(event.data, ensure_ascii=False, default=str)
                except (TypeError, ValueError):
                    summary = str(event.data)
                out.append(Message(role="user", seq=event.seq,
                                   content="[subagent result]\n" + summary))
        return out

    SETTING_KEYS = ("model", "provider", "reasoning_effort")

    def settings(self) -> dict:
        """Effective per-session settings from session_created + session_settings events."""
        out: dict = {}
        for event in self.events:
            if event.type == "session_created":
                for key in self.SETTING_KEYS:
                    if key in event.data and event.data[key] is not None:
                        out[key] = event.data[key]
            elif event.type == "session_settings":
                for key in self.SETTING_KEYS:
                    if key in event.data:
                        out[key] = event.data[key]
        return out

    def last_assistant_text(self) -> str:
        for message in reversed(self.messages()):
            if message.role == "assistant" and message.content:
                return message.content
        return ""


class SessionStore:
    def __init__(self, root: str | pathlib.Path):
        self.root = pathlib.Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> pathlib.Path:
        if (not isinstance(session_id, str) or not session_id
                or not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", session_id) or ".." in session_id):
            raise ValueError(f"invalid session id: {session_id!r}")
        return self.root / f"{session_id}.jsonl"

    def _new_id(self) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        return f"{stamp}-{uuid.uuid4().hex[:8]}"

    def create(self, cwd: str = ".", model: str = "mock-model",
               parent_id: str | None = None, extra: dict | None = None) -> SessionLog:
        session_id = self._new_id()
        log = SessionLog(self._path(session_id), session_id, parent_id=parent_id)
        data = {"session_id": session_id, "cwd": cwd, "model": model, "parent_id": parent_id}
        for key, value in (extra or {}).items():
            if value is not None and key not in data:
                data[key] = value
        log.append("session_created", **data)
        return log

    def cleanup_corrupt(self, max_age_days: float = 30.0) -> list[str]:
        """Remove stale `.jsonl.corrupt` backups older than ``max_age_days``."""
        removed: list[str] = []
        if not self.root.is_dir():
            return removed
        cutoff = time.time() - max(0.0, float(max_age_days)) * 86400.0
        for path in self.root.glob("*.jsonl.corrupt"):
            try:
                if path.stat().st_mtime <= cutoff:
                    path.unlink()
                    removed.append(path.name)
            except OSError:
                continue
        return removed

    def open(self, session_id: str) -> SessionLog:
        """Replay a session log, recovering safely from a torn/corrupt tail.

        A crash can leave a partially written JSONL line. The valid prefix is
        restored atomically (the damaged file is preserved as `.jsonl.corrupt`)
        so the session remains resumable instead of becoming unreadable.
        """
        path = self._path(session_id)
        if not path.is_file():
            raise KeyError(session_id)
        with _cross_process_lock(path):
            raw = path.read_text(encoding="utf-8", errors="replace")
            events, damaged = _parse_events(raw)
            if damaged and (events or not raw.endswith("\n")):
                self._repair_log(path, raw, events)
            parent_id = None
            if events and events[0].type == "session_created":
                parent_id = events[0].data.get("parent_id")
            log = SessionLog(path, session_id, parent_id, events)
            log._recover_orphan_compaction_locked()
        return log

    @staticmethod
    def _repair_log(path: pathlib.Path, raw: str, events: list[Event]) -> None:
        """Preserve the damaged original and atomically rewrite valid events."""
        backup = path.with_name(path.name + ".corrupt")
        try:
            backup.write_text(raw, encoding="utf-8")
        except OSError:
            pass
        tmp = path.with_name(path.name + ".tmp")
        lines = [json.dumps(event.to_dict(), ensure_ascii=False) for event in events]
        body = ("\n".join(lines) + "\n") if lines else ""
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(body)
                handle.flush()
                try:
                    os.fsync(handle.fileno())
                except OSError:
                    pass
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
        key = _path_key(path)
        try:
            _PATH_SIZE[key] = int(path.stat().st_size)
        except OSError:
            pass

    def fork(self, session_id: str) -> SessionLog:
        parent = self.open(session_id)
        new_id = self._new_id()
        child = SessionLog(self._path(new_id), new_id, parent_id=session_id)
        meta = parent.events[0].data if parent.events and parent.events[0].type == "session_created" else {}
        effective = parent.settings()
        created = {"session_id": new_id, "cwd": meta.get("cwd", "."),
                   "model": effective.get("model", meta.get("model", "mock-model")),
                   "parent_id": session_id}
        for key in ("source", "agent", "workspace_id", "provider", "reasoning_effort"):
            value = effective.get(key) if key in ("provider", "reasoning_effort") else meta.get(key)
            if value is not None:
                created[key] = value
        child.append("session_created", **created)
        copied = [event for event in parent.events if event.type != "session_created"]
        # Remap parent seq references to the child's own seq numbering so
        # tool_prune/compaction/restore projections stay consistent in the fork.
        seq_map: dict[int, int] = {1: 1}
        next_seq = 2  # seq 1 is session_created
        for event in copied:
            seq_map[event.seq] = next_seq
            next_seq += 1

        def _remap(payload):
            if isinstance(payload, list):
                return [_remap(item) for item in payload]
            if isinstance(payload, dict):
                out = {}
                for key, value in payload.items():
                    if key == "seq" and isinstance(value, int) and value in seq_map:
                        out[key] = seq_map[value]
                    elif key in ("forgotten_seqs", "shadowed_seqs") and isinstance(value, list):
                        out[key] = [seq_map.get(item, item) if isinstance(item, int) else item
                                    for item in value]
                    elif key in ("base_seq", "start_seq", "committed_seq") and isinstance(value, int):
                        out[key] = seq_map.get(value, value)
                    elif key == "shadowed_range" and isinstance(value, dict):
                        out[key] = {k: (seq_map.get(v, v) if isinstance(v, int) else v)
                                    for k, v in value.items()}
                    else:
                        out[key] = _remap(value)
                return out
            return payload

        import copy as _copy
        for event in copied:
            child.append(event.type, **_remap(_copy.deepcopy(event.data)))
        return child

    def list(self) -> list[str]:
        return sorted(p.stem for p in self.root.glob("*.jsonl"))
