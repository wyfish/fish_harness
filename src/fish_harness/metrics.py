"""Aggregated operational metrics derived from local session logs and ledgers.

Exposed through ``GET /api/v1/metrics`` and usable from scripts/tests without
an external metrics backend.
"""
from __future__ import annotations

import json
import pathlib
from datetime import datetime, timezone

from .conversations import ConversationIndex


def _parse_ts(value) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[index], 3)


def collect_metrics(home, limit_sessions: int = 500) -> dict:
    home_path = pathlib.Path(home)
    sessions_dir = home_path / "sessions"
    counters = {
        "sessions": 0, "events": 0, "turns_completed": 0, "turns_aborted": 0,
        "errors": 0, "tool_results": 0, "tool_errors": 0, "compactions": 0,
        "prompt_builds": 0, "provider_cost_updates": 0, "approvals_requested": 0,
    }
    abort_reasons: dict[str, int] = {}
    errors_by_code: dict[str, int] = {}
    errors_by_category: dict[str, int] = {}
    tool_counts: dict[str, int] = {}
    token_totals = {"input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0,
                    "cache_write_tokens": 0}
    durations: list[float] = []
    files: list[pathlib.Path] = []
    if sessions_dir.is_dir():
        files = sorted(sessions_dir.glob("*.jsonl"),
                       key=lambda p: p.stat().st_mtime, reverse=True)[:max(1, int(limit_sessions))]
    for path in files:
        counters["sessions"] += 1
        started: datetime | None = None
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            counters["events"] += 1
            etype = str(event.get("type") or "")
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            ts = _parse_ts(event.get("ts"))
            if etype == "turn_started":
                started = ts
            elif etype in ("turn_completed", "turn_aborted"):
                if etype == "turn_completed":
                    counters["turns_completed"] += 1
                else:
                    counters["turns_aborted"] += 1
                    reason = str(data.get("reason") or "unknown")
                    abort_reasons[reason] = abort_reasons.get(reason, 0) + 1
                if started is not None and ts is not None:
                    durations.append(max(0.0, (ts - started).total_seconds()))
                started = None
            elif etype == "error":
                counters["errors"] += 1
                code = str(data.get("code") or data.get("category") or "unknown")
                category = str(data.get("category") or "unknown")
                errors_by_code[code] = errors_by_code.get(code, 0) + 1
                errors_by_category[category] = errors_by_category.get(category, 0) + 1
            elif etype == "tool_result":
                counters["tool_results"] += 1
                if data.get("is_error"):
                    counters["tool_errors"] += 1
                name = str(data.get("name") or "tool")
                tool_counts[name] = tool_counts.get(name, 0) + 1
            elif etype == "compaction":
                counters["compactions"] += 1
            elif etype == "prompt_built":
                counters["prompt_builds"] += 1
            elif etype == "cost_update":
                counters["provider_cost_updates"] += 1
                for key in token_totals:
                    try:
                        token_totals[key] += int(data.get(key, 0) or 0)
                    except (TypeError, ValueError):
                        pass
            elif etype == "approval_request":
                counters["approvals_requested"] += 1
    cost_total = 0.0
    daily_cost = 0.0
    try:
        from .costs import CostLedger
        ledger = CostLedger(home_path)
        for row in ledger.list_sessions(limit=10_000):
            try:
                cost_total += float(row.get("usd", 0.0) or 0.0)
            except (TypeError, ValueError):
                pass
        daily_cost = ledger.daily_total()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass
    session_rows = []
    try:
        for row in ConversationIndex(home_path).list(include_archived=True)[:50]:
            session_rows.append({"id": row.get("id"), "updated_at": row.get("updated_at"),
                                 "message_count": row.get("message_count")})
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        pass
    total_turns = counters["turns_completed"] + counters["turns_aborted"]
    return {
        "version": 1,
        "counters": counters,
        "error_rate": round(counters["errors"] / max(1, total_turns), 4),
        "abort_reasons": abort_reasons,
        "errors_by_code": errors_by_code,
        "errors_by_category": errors_by_category,
        "tools": tool_counts,
        "tokens": token_totals,
        "cost": {"total_usd": round(cost_total, 6), "today_usd": round(daily_cost, 6)},
        "latency_seconds": {
            "turns": len(durations),
            "avg": round(sum(durations) / len(durations), 3) if durations else 0.0,
            "p50": _percentile(durations, 50),
            "p95": _percentile(durations, 95),
            "max": round(max(durations), 3) if durations else 0.0,
        },
        "recent_sessions": session_rows,
    }
