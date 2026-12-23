"""Token cost estimation, per-session ledger and budget helpers.

Pricing is supplied by configuration (``model_pricing`` mapping model-name or
prefix patterns to per-million-token USD prices).  Unknown models are tracked
with ``priced: false`` and zero cost rather than inventing prices.  The ledger
is local to the harness home and uses atomic 0600 writes.
"""
from __future__ import annotations

import fnmatch
import json
import os
import pathlib
import threading
import time

from .context_accounting import extract_usage

DEFAULT_CACHE_READ_RATIO = 0.1
DEFAULT_CACHE_WRITE_RATIO = 1.25
_LOCKS_GUARD = threading.Lock()
_LOCKS: dict[str, threading.RLock] = {}


def _lock_for(path: str) -> threading.RLock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(path)
        if lock is None:
            lock = threading.RLock()
            _LOCKS[path] = lock
        return lock


def _atomic_write(path: pathlib.Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Unique temp name per writer: two processes sharing a home must never
    # interleave writes into the same tmp file and produce corrupt JSON.
    tmp = path.with_name(
        f"{path.name}.{os.getpid()}.{threading.get_ident()}.{int(time.time() * 1000)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    finally:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    os.replace(tmp, path)


def price_for(model: str, config: dict | None = None) -> dict | None:
    """Return a pricing dict for ``model`` from ``model_pricing`` config.

    Keys are matched exactly first, then as glob patterns (``deepseek-*``).
    Values accept ``input``/``output`` (per 1M tokens, aliases ``input_per_mtok``
    / ``output_per_mtok``) plus optional ``cache_read`` / ``cache_write``.
    """
    pricing = (config or {}).get("model_pricing") or {}
    if not isinstance(pricing, dict) or not pricing:
        return None
    name = str(model or "")
    entry = pricing.get(name)
    if not isinstance(entry, dict):
        entry = None
        for pattern in sorted(pricing):
            value = pricing.get(pattern)
            if isinstance(value, dict) and fnmatch.fnmatch(name, str(pattern)):
                entry = value
                break
    if not isinstance(entry, dict):
        return None
    try:
        input_price = float(entry.get("input", entry.get("input_per_mtok", 0)) or 0)
        output_price = float(entry.get("output", entry.get("output_per_mtok", 0)) or 0)
        cache_read = float(entry.get("cache_read", input_price * DEFAULT_CACHE_READ_RATIO) or 0)
        cache_write = float(entry.get("cache_write", input_price * DEFAULT_CACHE_WRITE_RATIO) or 0)
    except (TypeError, ValueError):
        return None
    if input_price < 0 or output_price < 0 or cache_read < 0 or cache_write < 0:
        return None
    return {"input": input_price, "output": output_price,
            "cache_read": cache_read, "cache_write": cache_write}


def compute_cost_usd(usage: dict | None, model: str, config: dict | None = None) -> dict:
    """Compute USD cost for one provider response usage payload."""
    norm = extract_usage(usage or {})
    price = price_for(model, config)
    if price is None:
        return {"usd": 0.0, "priced": False, "model": str(model or ""),
                "input_tokens": norm["uncached_input_tokens"],
                "output_tokens": norm["output_tokens"],
                "cache_read_tokens": norm["cache_read_tokens"],
                "cache_write_tokens": norm["cache_write_tokens"]}
    # cached input is disjoint from uncached_input_tokens in extract_usage.
    cost = (
        norm["uncached_input_tokens"] * price["input"]
        + norm["cache_read_tokens"] * price["cache_read"]
        + norm["cache_write_tokens"] * price["cache_write"]
        + norm["output_tokens"] * price["output"]
    ) / 1_000_000.0
    return {"usd": round(cost, 8), "priced": True, "model": str(model or ""),
            "input_tokens": norm["uncached_input_tokens"],
            "output_tokens": norm["output_tokens"],
            "cache_read_tokens": norm["cache_read_tokens"],
            "cache_write_tokens": norm["cache_write_tokens"]}


class CostLedger:
    """Per-session cumulative cost ledger + daily global totals."""

    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.root = self.home / "costs"

    def _path(self, session_id: str) -> pathlib.Path:
        safe = "".join(ch for ch in str(session_id or "default")
                       if ch.isalnum() or ch in "._-")[:128] or "default"
        return self.root / f"{safe}.json"

    def _daily_path(self) -> pathlib.Path:
        return self.root / "_daily.json"

    @staticmethod
    def _empty(session_id: str, agent: str = "") -> dict:
        return {"session_id": str(session_id or ""), "agent": str(agent or ""),
                "usd": 0.0, "input_tokens": 0, "output_tokens": 0,
                "cache_read_tokens": 0, "cache_write_tokens": 0,
                "priced_calls": 0, "unpriced_calls": 0, "calls": 0,
                "updated_at": 0.0}

    def get(self, session_id: str) -> dict:
        path = self._path(session_id)
        with _lock_for(str(path)):
            if not path.is_file():
                return self._empty(session_id)
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else self._empty(session_id)
            except (OSError, ValueError):
                return self._empty(session_id)

    def add(self, session_id: str, usage: dict | None, model: str,
            config: dict | None = None, agent: str = "") -> dict:
        from .platform_utils import file_lock

        computed = compute_cost_usd(usage, model, config)
        path = self._path(session_id)
        with file_lock(str(path) + ".lock"), _lock_for(str(path)):
            row = self.get(session_id)
            if not row.get("session_id"):
                row["session_id"] = str(session_id or "")
            if agent:
                row["agent"] = str(agent)
            row["usd"] = round(float(row.get("usd", 0.0)) + float(computed["usd"]), 8)
            row["input_tokens"] = int(row.get("input_tokens", 0)) + int(computed["input_tokens"])
            row["output_tokens"] = int(row.get("output_tokens", 0)) + int(computed["output_tokens"])
            row["cache_read_tokens"] = int(row.get("cache_read_tokens", 0)) + int(computed["cache_read_tokens"])
            row["cache_write_tokens"] = int(row.get("cache_write_tokens", 0)) + int(computed["cache_write_tokens"])
            row["calls"] = int(row.get("calls", 0)) + 1
            if computed["priced"]:
                row["priced_calls"] = int(row.get("priced_calls", 0)) + 1
            else:
                row["unpriced_calls"] = int(row.get("unpriced_calls", 0)) + 1
            row["updated_at"] = time.time()
            _atomic_write(path, row)
        with file_lock(str(self._daily_path()) + ".lock"), _lock_for(str(self._daily_path())):
            daily_path = self._daily_path()
            daily: dict = {}
            if daily_path.is_file():
                try:
                    loaded = json.loads(daily_path.read_text(encoding="utf-8"))
                    daily = loaded if isinstance(loaded, dict) else {}
                except (OSError, ValueError):
                    daily = {}
            raw_days = daily.get("days")
            days: dict = dict(raw_days) if isinstance(raw_days, dict) else {}
            today = time.strftime("%Y-%m-%d", time.localtime())
            days[today] = round(float(days.get(today, 0.0)) + float(computed["usd"]), 8)
            if len(days) > 60:
                for key in sorted(days)[:-60]:
                    days.pop(key, None)
            _atomic_write(daily_path, {"days": days, "updated_at": time.time()})
        return {"cost": computed, "session": self.get(session_id),
                "daily_usd": self.daily_total()}

    def daily_total(self, day: str | None = None) -> float:
        path = self._daily_path()
        if not path.is_file():
            return 0.0
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            days = data.get("days") if isinstance(data, dict) else {}
            key = day or time.strftime("%Y-%m-%d", time.localtime())
            return round(float((days or {}).get(key, 0.0) or 0.0), 8)
        except (OSError, ValueError):
            return 0.0

    def agent_total(self, agent: str) -> float:
        """Cumulative spend for sessions tagged with ``agent``."""
        if not agent or not self.root.is_dir():
            return 0.0
        total = 0.0
        for path in self.root.glob("*.json"):
            if path.name.startswith("_"):
                continue
            try:
                row = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(row, dict) and str(row.get("agent") or "") == str(agent):
                total += float(row.get("usd", 0.0) or 0.0)
        return round(total, 8)

    def list_sessions(self, limit: int = 100) -> list[dict]:
        if not self.root.is_dir():
            return []
        rows: list[dict] = []
        for path in self.root.glob("*.json"):
            if path.name.startswith("_"):
                continue
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(item, dict):
                rows.append(item)
        rows.sort(key=lambda row: float(row.get("updated_at", 0.0) or 0.0), reverse=True)
        return rows[:max(1, int(limit or 100))]

    def budget_status(self, session_id: str, config: dict | None = None,
                      agent: str = "") -> dict:
        """Evaluate session/daily/agent budgets; ``action`` is ok|warn|block."""
        cfg = config or {}
        row = self.get(session_id)
        agent_name = str(agent or row.get("agent") or "")
        limits: dict[str, float] = {}
        try:
            session_limit = float(cfg.get("session_budget_usd", 0.0) or 0.0)
        except (TypeError, ValueError):
            session_limit = 0.0
        if session_limit > 0:
            limits["session"] = session_limit
        try:
            daily_limit = float(cfg.get("daily_budget_usd", 0.0) or 0.0)
        except (TypeError, ValueError):
            daily_limit = 0.0
        if daily_limit > 0:
            limits["daily"] = daily_limit
        agent_budgets = cfg.get("agent_budgets") or {}
        if isinstance(agent_budgets, dict) and agent_name:
            try:
                agent_limit = float(agent_budgets.get(agent_name, 0.0) or 0.0)
            except (TypeError, ValueError):
                agent_limit = 0.0
            if agent_limit > 0:
                limits["agent"] = agent_limit
        spend = {"session": float(row.get("usd", 0.0) or 0.0),
                 "daily": self.daily_total(),
                 "agent": self.agent_total(agent_name) if "agent" in limits else 0.0}
        try:
            warn_ratio = float(cfg.get("cost_warn_ratio", 0.8) or 0.8)
        except (TypeError, ValueError):
            warn_ratio = 0.8
        warn_ratio = min(max(warn_ratio, 0.1), 1.0)
        action = "ok"
        exceeded = ""
        warning = ""
        for scope, limit in limits.items():
            ratio = spend.get(scope, 0.0) / limit if limit > 0 else 0.0
            if ratio >= 1.0 and action != "block":
                action = "block"
                exceeded = scope
            elif ratio >= warn_ratio and action == "ok":
                action = "warn"
                warning = scope
        return {"action": action, "exceeded_scope": exceeded, "warning_scope": warning,
                "limits": limits, "spend": spend, "agent": agent_name,
                "session": row, "daily_usd": spend["daily"]}
