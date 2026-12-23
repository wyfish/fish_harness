#!/usr/bin/env python3
from __future__ import annotations
"""Daily Work Log — middle-tier memory between session_search and permanent memory.

Inspired by Harness Engineering Guide's "two-tier memory" pattern:
  Daily Logs  → short-term decision context ("what did we fix today?")
  Long-term   → cross-session knowledge (memory tool)

Writes JSONL entries to .hermes/state/daily/<YYYY-MM-DD>.jsonl after each
completed task. Auto-loaded by planner for same-day context.

Usage:
  # Record a completed task
  python3 daily_log.py record --task-id T1 --route lean --verdict PASS --key-files '["csv.py"]' --pitfalls '["forgot quotes"]'

  # Load today's log (for planner/resumer context)
  python3 daily_log.py load --date $(date +%Y-%m-%d) --limit 10

  # Query logs by pattern
  python3 daily_log.py query --pattern "csv" --days 3

  # Summarize today
  python3 daily_log.py summary --date $(date +%Y-%m-%d)

  # Cleanup old logs (>30 days)
  python3 daily_log.py cleanup --days 30
"""

import argparse
import json
import math
import re
import sys
import os
from pathlib import Path
from datetime import datetime, date, timedelta, timezone
from collections import Counter


DEFAULT_LOG_DIR = ".hermes/state/daily"
DEFAULT_RETENTION_DAYS = 30

def _valid_cost(value) -> bool:
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value) and value >= 0)


def _money_metadata(entry) -> bool:
    currency = entry.get("cost_currency")
    basis = entry.get("cost_basis")
    return (entry.get("cost_unit") == "currency"
            and isinstance(currency, str) and re.fullmatch(r"[A-Z]{3}", currency) is not None
            and currency not in ("XXX",)
            and isinstance(basis, str) and bool(basis.strip())
            and basis.upper().strip() not in ("UNKNOWN", "UNVERIFIED", "N/A", "TOKENS", "TOKEN_USAGE.TOTAL"))


def log_path(date_str: str | None = None, log_dir: str = DEFAULT_LOG_DIR) -> Path:
    """Get path for a date's log file."""
    ds = date_str or date.today().isoformat()
    return Path(log_dir) / f"{ds}.jsonl"


def record_entry(
    task_id: str,
    route: str,
    verdict: str,
    key_files: list[str] | None = None,
    pitfalls: list[str] | None = None,
    cost: float | None = None,
    log_dir: str = DEFAULT_LOG_DIR,
    *,
    usage_tokens: int | None = None,
    cost_unit: str | None = None,
    cost_currency: str | None = None,
    cost_basis: str | None = None,
) -> dict:
    """Record a completed task entry to today's log."""
    if cost is not None and not _valid_cost(cost):
        raise ValueError("cost must be a finite nonnegative monetary amount")
    if cost_unit is not None and cost_unit != "currency":
        raise ValueError("cost_unit must be currency; token usage belongs in usage_tokens")
    if usage_tokens is not None and (type(usage_tokens) is not int or usage_tokens < 0):
        raise ValueError("usage_tokens must be a nonnegative integer")
    path = log_path(log_dir=log_dir)
    path.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "route": route,
        "verdict": verdict,
        "key_files": key_files or [],
        "pitfalls": pitfalls or [],
    }
    if cost is not None:
        entry["cost"] = round(cost, 4)
        for field, value in (("cost_unit", cost_unit), ("cost_currency", cost_currency), ("cost_basis", cost_basis)):
            if value is not None:
                entry[field] = value
        # Caller-reported amount/provenance is not authenticated provider billing.
        entry["cost_status"] = "REPORTED" if _money_metadata(entry) else "UNVERIFIED"
    if usage_tokens is not None:
        entry["usage_tokens"] = usage_tokens

    with open(path, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry


def auto_record_from_task_json(task_json_path: str, route: str = "lean",
                               log_dir: str = DEFAULT_LOG_DIR) -> dict | None:
    """Auto-record a completed task from its task JSON file.

    This is the automatic hook — called at Phase 3 (Collect Results) without
    requiring manual invocation. Reads task_id, evidence, and pitfalls from
    the completion JSON.
    """
    path = Path(task_json_path)
    if not path.exists():
        return None

    try:
        task = json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None

    task_id = task.get("task_id", path.stem)
    verdict = "PASS" if task.get("status") in ("complete", "done", "DONE") else "FAIL"
    key_files = task.get("files", task.get("evidence", {}).get("changed_files", []))
    if isinstance(key_files, str):
        key_files = [key_files]

    pitfalls = []
    if task.get("status") not in ("complete", "done", "DONE"):
        pitfalls.append(f"status={task.get('status', 'unknown')}")
    evidence = task.get("evidence", {})
    if evidence.get("tests_passed", 0) < evidence.get("tests_total", 0):
        pitfalls.append(f"tests: {evidence.get('tests_passed')}/{evidence.get('tests_total')}")

    token_usage = task.get("token_usage")
    usage_tokens = token_usage.get("total") if isinstance(token_usage, dict) else None

    return record_entry(
        task_id=task_id, route=route, verdict=verdict,
        key_files=key_files, pitfalls=pitfalls, cost=task.get("cost"), log_dir=log_dir,
        usage_tokens=usage_tokens, cost_unit=task.get("cost_unit"),
        cost_currency=task.get("cost_currency"), cost_basis=task.get("cost_basis"),
    )


def load_entries(date_str: str, limit: int = 50, log_dir: str = DEFAULT_LOG_DIR) -> list[dict]:
    """Load entries from a date's log."""
    path = log_path(date_str, log_dir)
    if not path.exists():
        return []

    entries = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
            if len(entries) >= limit:
                break
    return entries


def query_entries(pattern: str, days: int = 7, log_dir: str = DEFAULT_LOG_DIR) -> list[dict]:
    """Search recent logs for pattern matches."""
    results = []
    today = date.today()
    pattern_lower = pattern.lower()

    for d in range(days):
        ds = (today - timedelta(days=d)).isoformat()
        entries = load_entries(ds, log_dir=log_dir)
        for e in entries:
            text = json.dumps(e).lower()
            if pattern_lower in text:
                results.append({**e, "_date": ds})

    return results


def summarize(date_str: str, log_dir: str = DEFAULT_LOG_DIR) -> dict:
    """Summarize a day's work."""
    entries = load_entries(date_str, log_dir=log_dir)
    if not entries:
        return {"date": date_str, "total_tasks": 0}

    routes = Counter(e.get("route") for e in entries)
    verdicts = Counter(e.get("verdict") for e in entries)
    all_files = [f for e in entries for f in e.get("key_files", [])]
    amounts = {}
    unknown_cost = unverified_cost = 0
    for e in entries:
        if e.get("cost") is None:
            unknown_cost += 1
        elif not (_valid_cost(e["cost"]) and _money_metadata(e)
                  and e.get("cost_status") in (None, "REPORTED")):
            unverified_cost += 1
        else:
            key = (e["cost_currency"], e["cost_unit"], e["cost_basis"])
            amounts[key] = amounts.get(key, 0) + e["cost"]
    cost_totals = [{"currency": c, "unit": u, "basis": b, "amount": round(v, 4)}
                   for (c, u, b), v in sorted(amounts.items())]
    total = cost_totals[0] if len(cost_totals) == 1 and not (unknown_cost or unverified_cost) else None
    tokens = [e["usage_tokens"] for e in entries
              if type(e.get("usage_tokens")) is int and e["usage_tokens"] >= 0]

    return {
        "date": date_str,
        "total_tasks": len(entries),
        "routes": dict(routes),
        "verdicts": dict(verdicts),
        "top_files": [f[0] for f in Counter(all_files).most_common(5)],
        "total_cost": total["amount"] if total else None,
        "cost_currency": total["currency"] if total else None,
        "cost_unit": total["unit"] if total else None,
        "cost_basis": total["basis"] if total else None,
        "cost_totals": cost_totals,
        "unknown_cost_entries": unknown_cost,
        "unverified_cost_entries": unverified_cost,
        "usage_tokens": sum(tokens) if tokens else None,
        "pitfall_count": sum(len(e.get("pitfalls", [])) for e in entries),
    }


def cleanup_old(days: int = DEFAULT_RETENTION_DAYS, log_dir: str = DEFAULT_LOG_DIR) -> int:
    """Remove log files older than specified days."""
    path = Path(log_dir)
    if not path.exists():
        return 0

    cutoff = date.today() - timedelta(days=days)
    removed = 0
    for f in path.glob("*.jsonl"):
        try:
            file_date = date.fromisoformat(f.stem)
            if file_date < cutoff:
                f.unlink()
                removed += 1
        except ValueError:
            pass  # Skip files that don't match YYYY-MM-DD pattern

    return removed


# ─── CLI ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Daily Work Log — short-term task memory")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_rec = sub.add_parser("record", help="Record a completed task")
    p_rec.add_argument("--task-id", required=True)
    p_rec.add_argument("--route", default="lean")
    p_rec.add_argument("--verdict", default="PASS")
    p_rec.add_argument("--key-files", help="JSON array of file paths")
    p_rec.add_argument("--pitfalls", help="JSON array of pitfalls encountered")
    p_rec.add_argument("--cost", type=float)
    p_rec.add_argument("--cost-unit", choices=["currency"])
    p_rec.add_argument("--cost-currency", help="Explicit three-letter currency code; no conversion")
    p_rec.add_argument("--cost-basis", help="Reported amount provenance, e.g. provider invoice or estimate")
    p_rec.add_argument("--usage-tokens", type=int)
    p_rec.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    p_auto = sub.add_parser("auto", help="Auto-record from task JSON")
    p_auto.add_argument("--task-json", required=True, help="Path to task completion JSON")
    p_auto.add_argument("--route", default="lean")
    p_auto.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    p_load = sub.add_parser("load", help="Load today's log")
    p_load.add_argument("--date", default=date.today().isoformat())
    p_load.add_argument("--limit", type=int, default=50)
    p_load.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    p_query = sub.add_parser("query", help="Search logs by pattern")
    p_query.add_argument("--pattern", "-p", required=True)
    p_query.add_argument("--days", type=int, default=7)
    p_query.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    p_sum = sub.add_parser("summary", help="Summarize a day's work")
    p_sum.add_argument("--date", default=date.today().isoformat())
    p_sum.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    p_clean = sub.add_parser("cleanup", help="Remove old logs")
    p_clean.add_argument("--days", type=int, default=DEFAULT_RETENTION_DAYS)
    p_clean.add_argument("--log-dir", default=DEFAULT_LOG_DIR)

    args = parser.parse_args()

    if args.cmd == "record":
        key_files = json.loads(args.key_files) if args.key_files else []
        pitfalls = json.loads(args.pitfalls) if args.pitfalls else []
        entry = record_entry(
            task_id=args.task_id,
            route=args.route,
            verdict=args.verdict,
            key_files=key_files,
            pitfalls=pitfalls,
            cost=args.cost,
            log_dir=args.log_dir,
            cost_unit=args.cost_unit,
            cost_currency=args.cost_currency,
            cost_basis=args.cost_basis,
            usage_tokens=args.usage_tokens,
        )
        print(json.dumps(entry, indent=2))

    elif args.cmd == "auto":
        result = auto_record_from_task_json(
            args.task_json, route=args.route, log_dir=args.log_dir)
        if result:
            print(json.dumps(result, indent=2))
        else:
            print(json.dumps({"error": "failed to auto-record", "task_json": args.task_json}))

    elif args.cmd == "load":
        entries = load_entries(args.date, args.limit, args.log_dir)
        print(json.dumps(entries, indent=2))

    elif args.cmd == "query":
        results = query_entries(args.pattern, args.days, args.log_dir)
        print(json.dumps(results, indent=2))

    elif args.cmd == "summary":
        summary = summarize(args.date, args.log_dir)
        print(json.dumps(summary, indent=2))

    elif args.cmd == "cleanup":
        removed = cleanup_old(args.days, args.log_dir)
        print(f"Removed {removed} old log files (> {args.days} days)")


if __name__ == "__main__":
    try:
        main()
    except ValueError as exc:
        print(f"daily_log.py: {exc}", file=sys.stderr)
        sys.exit(2)
