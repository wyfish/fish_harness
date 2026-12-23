"""Per-session FishRuntime cache for the desktop backend.

Building a FishRuntime is expensive: it scans skills, loads plugins and starts
MCP servers.  The desktop backend turns otherwise rebuild all of that on every
message; this cache keeps one runtime per (session, home, cwd, agent, config)
and evicts the least-recently-used or idle runtimes (closing their MCP clients).
"""
from __future__ import annotations

import atexit
import collections
import hashlib
import json
import os
import threading
import time

DEFAULT_MAX_RUNTIMES = 8
DEFAULT_IDLE_SECONDS = 1800.0


def _env_idle_seconds() -> float:
    raw = os.environ.get("FISH_RUNTIME_IDLE_SECONDS")
    if not raw:
        return DEFAULT_IDLE_SECONDS
    try:
        return max(1.0, float(raw))
    except ValueError:
        return DEFAULT_IDLE_SECONDS


def runtime_key(*, session_id: str, home, cwd, cfg: dict, agent: str | None = None,
                provider=None) -> str:
    payload = {key: cfg.get(key) for key in sorted(cfg or {}) if key != "home"}
    try:
        blob = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    except (ValueError, TypeError, KeyError, IndexError, OSError):
        blob = str(sorted(payload.items(), key=lambda item: str(item[0])))
    digest = hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    provider_tag = str(id(provider)) if provider is not None else ""
    return "|".join([str(session_id or ""), str(home), str(cwd), str(agent or ""),
                     provider_tag, digest])


class RuntimeCache:
    def __init__(self, max_size: int = DEFAULT_MAX_RUNTIMES,
                 idle_seconds: float | None = None):
        self._lock = threading.RLock()
        self._items: "collections.OrderedDict[str, tuple[object, float]]" = \
            collections.OrderedDict()
        self._max = max(1, int(max_size or DEFAULT_MAX_RUNTIMES))
        self._idle = float(idle_seconds if idle_seconds is not None else _env_idle_seconds())

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    @staticmethod
    def _dispose(runtime) -> None:
        try:
            runtime.mcp.close_all()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass

    def _pop_expired(self, now: float) -> list:
        expired: list = []
        for key in list(self._items.keys()):
            runtime, stamp = self._items.get(key, (None, 0.0))
            if runtime is not None and now - stamp > self._idle:
                expired.append(self._items.pop(key)[0])
        return expired

    def acquire(self, key: str, factory):
        """Return ``(runtime, cached)``; builds via ``factory`` on a miss."""
        now = time.monotonic()
        with self._lock:
            expired = self._pop_expired(now)
            existing = self._items.get(key)
            if existing is not None:
                runtime = existing[0]
                self._items.move_to_end(key)
                self._items[key] = (runtime, now)
            else:
                runtime = None
        for stale in expired:
            self._dispose(stale)
        if runtime is not None:
            return runtime, True
        built = factory()
        now = time.monotonic()
        evicted: list = []
        with self._lock:
            evicted.extend(self._pop_expired(now))
            existing = self._items.get(key)
            if existing is not None:
                self._items.move_to_end(key)
                self._items[key] = (existing[0], now)
                evicted.append(built)
                return existing[0], True
            self._items[key] = (built, now)
            while len(self._items) > self._max:
                _old_key, old = self._items.popitem(last=False)
                evicted.append(old[0])
        for stale in evicted:
            self._dispose(stale)
        return built, False

    def clear(self) -> None:
        with self._lock:
            items = [runtime for runtime, _stamp in self._items.values()]
            self._items.clear()
        for runtime in items:
            self._dispose(runtime)

    def evict_under(self, home_prefix) -> int:
        """Dispose cached runtimes whose home lies under ``home_prefix``."""
        import pathlib
        target = os.path.normcase(str(pathlib.Path(str(home_prefix)).resolve()))
        removed: list = []
        with self._lock:
            for key in list(self._items.keys()):
                parts = str(key).split("|")
                home = parts[1] if len(parts) > 1 else ""
                if not home:
                    continue
                normalized = os.path.normcase(str(pathlib.Path(home).resolve()))
                if normalized == target or normalized.startswith(target + os.sep):
                    removed.append(self._items.pop(key)[0])
        for runtime in removed:
            self._dispose(runtime)
        return len(removed)


_RUNTIMES = RuntimeCache()


def _cleanup_runtimes() -> None:
    try:
        _RUNTIMES.clear()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass


atexit.register(_cleanup_runtimes)


def get_runtime(*, session_id: str, home, cwd, cfg: dict, agent: str | None = None,
                provider=None, approval_handler=None):
    """Return ``(runtime, reused)`` for the given session context."""
    from .agent import FishRuntime

    key = runtime_key(session_id=session_id, home=home, cwd=cwd, cfg=cfg,
                      agent=agent, provider=provider)

    def _build():
        return FishRuntime(cwd, config=dict(cfg), home=home, provider=provider,
                           approval_handler=approval_handler, agent=agent)

    runtime, reused = _RUNTIMES.acquire(key, _build)
    if reused:
        runtime.config = dict(cfg)
        runtime.tool_ctx.config = runtime.config
        runtime.tool_ctx.approve = approval_handler
        try:
            runtime.pipeline.tool_ctx.config = runtime.config
            runtime.pipeline.tool_ctx.approve = approval_handler
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        try:
            runtime.memory.refresh()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
    return runtime, reused


def clear_runtime_cache() -> None:
    _RUNTIMES.clear()


def evict_runtimes_under(home_prefix) -> int:
    return _RUNTIMES.evict_under(home_prefix)
