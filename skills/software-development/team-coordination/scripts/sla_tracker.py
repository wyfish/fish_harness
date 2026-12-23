#!/usr/bin/env python3
"""SLA tracker for multi-developer team workflows.

Tracks review latency, task completion velocity, and gate passage times
against configurable SLA thresholds. Integrates with the observability-standards
skill's SLO/SLI templates and the team-coordination dashboard.

Metrics tracked:
  - review_latency: time from task completion to human review completion
  - gate_latency: time spent at each gate (spec, plan, review, verify)
  - task_velocity: tasks completed per day
  - merge_latency: time from PR open to merge
  - blocker_resolution_time: time from blocker raised to resolution

Config file: .hermes/state/sla_config.json (generated on first run if missing)

Usage:
    python3 sla_tracker.py report                    # Full SLA report
    python3 sla_tracker.py report --json             # JSON output
    python3 sla_tracker.py check --slo review_latency  # Check specific SLO
    python3 sla_tracker.py init                      # Create default SLA config
"""

import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

STATE_DIR = Path(".hermes/state")
SLA_CONFIG = STATE_DIR / "sla_config.json"
SLA_LOG = STATE_DIR / "sla_events.jsonl"

DEFAULT_SLA = {
    "slo_definitions": {
        "review_latency": {
            "description": "Time from task completion to human review approval",
            "threshold_hours": 4,
            "warning_hours": 2,
            "unit": "hours"
        },
        "gate_latency": {
            "description": "Time spent at each workflow gate",
            "threshold_hours": 24,
            "warning_hours": 12,
            "unit": "hours"
        },
        "task_velocity": {
            "description": "Tasks completed per day",
            "threshold_tasks_per_day": 2,
            "warning_tasks_per_day": 3,
            "unit": "tasks/day"
        },
        "merge_latency": {
            "description": "Time from PR open to merge to main",
            "threshold_hours": 8,
            "warning_hours": 4,
            "unit": "hours"
        },
        "blocker_resolution": {
            "description": "Time from blocker raised to resolution",
            "threshold_hours": 6,
            "warning_hours": 3,
            "unit": "hours"
        }
    },
    "error_budget": {
        "review_latency_pct": 0.05,
        "merge_latency_pct": 0.10,
        "blocker_resolution_pct": 0.05
    }
}


def _ensure_config() -> dict:
    if not SLA_CONFIG.exists():
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        SLA_CONFIG.write_text(json.dumps(DEFAULT_SLA, indent=2))
        return DEFAULT_SLA
    try:
        return json.loads(SLA_CONFIG.read_text())
    except json.JSONDecodeError:
        return DEFAULT_SLA


def _read_events() -> list[dict]:
    if not SLA_LOG.exists():
        return []
    events = []
    for line in SLA_LOG.read_text().strip().split("\n"):
        if line.strip():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return events


def _recent_events(hours: int = 168) -> list[dict]:
    """Get events from the last N hours (default: 7 days)."""
    cutoff = time.time() - hours * 3600
    return [e for e in _read_events() if e.get("timestamp", 0) >= cutoff]


def cmd_init() -> None:
    config = _ensure_config()
    print("SLA config initialized at", SLA_CONFIG)
    print(json.dumps(config, indent=2))


def cmd_report(json_fmt: bool = False) -> None:
    config = _ensure_config()
    events = _recent_events(168)  # 7-day window

    if not events:
        msg = {"status": "no_data", "message": "No SLA events in the last 7 days"} if json_fmt else "No SLA events in the last 7 days"
        print(json.dumps(msg, indent=2) if json_fmt else msg)
        return

    # Analyze review latency
    reviews = [e for e in events if e.get("type") == "review_complete"]
    review_times = []
    for r in reviews:
        dur = r.get("duration_hours", 0)
        if dur > 0:
            review_times.append(dur)

    # Analyze merge latency
    merges = [e for e in events if e.get("type") == "merge"]
    merge_times = [m.get("duration_hours", 0) for m in merges if m.get("duration_hours", 0) > 0]

    # Analyze blockers
    blockers = [e for e in events if e.get("type") == "blocker_resolved"]
    blocker_times = [b.get("duration_hours", 0) for b in blockers if b.get("duration_hours", 0) > 0]

    # Task velocity
    task_completions = [e for e in events if e.get("type") == "task_complete"]
    if task_completions:
        first_ts = min(e["timestamp"] for e in task_completions)
        last_ts = max(e["timestamp"] for e in task_completions)
        days = max((last_ts - first_ts) / 86400, 1)
        velocity = len(task_completions) / days
    else:
        velocity = 0

    def pct_breach(values: list[float], threshold: float) -> float:
        if not values:
            return 0.0
        return sum(1 for v in values if v > threshold) / len(values) * 100

    def avg_or_na(values: list[float]) -> str:
        if not values:
            return "N/A"
        return f"{sum(values)/len(values):.1f}h"

    slo_r = config["slo_definitions"]["review_latency"]
    slo_m = config["slo_definitions"]["merge_latency"]
    slo_b = config["slo_definitions"]["blocker_resolution"]

    if json_fmt:
        result = {
            "window_hours": 168,
            "event_count": len(events),
            "review_latency": {
                "count": len(review_times),
                "avg_hours": round(sum(review_times)/len(review_times), 1) if review_times else None,
                "breach_pct": round(pct_breach(review_times, slo_r["threshold_hours"]), 1),
                "slo_threshold_hours": slo_r["threshold_hours"],
                "status": "BREACH" if pct_breach(review_times, slo_r["threshold_hours"]) > config["error_budget"]["review_latency_pct"] * 100 else "OK"
            },
            "merge_latency": {
                "count": len(merge_times),
                "avg_hours": round(sum(merge_times)/len(merge_times), 1) if merge_times else None,
                "breach_pct": round(pct_breach(merge_times, slo_m["threshold_hours"]), 1),
                "status": "BREACH" if pct_breach(merge_times, slo_m["threshold_hours"]) > config["error_budget"]["merge_latency_pct"] * 100 else "OK"
            },
            "task_velocity": round(velocity, 1),
            "blocker_resolution": {
                "count": len(blocker_times),
                "avg_hours": round(sum(blocker_times)/len(blocker_times), 1) if blocker_times else None,
                "breach_pct": round(pct_breach(blocker_times, slo_b["threshold_hours"]), 1),
                "status": "BREACH" if pct_breach(blocker_times, slo_b["threshold_hours"]) > config["error_budget"]["blocker_resolution_pct"] * 100 else "OK"
            }
        }
        print(json.dumps(result, indent=2))
    else:
        print("SLA Report — Last 7 Days")
        print("=" * 55)
        print(f"  Events tracked:  {len(events)}")
        print(f"  Task velocity:   {velocity:.1f} tasks/day")
        print()
        print(f"  Review Latency:   avg {avg_or_na(review_times):>6}  "
              f"SLO ≤{slo_r['threshold_hours']}h  "
              f"breach {pct_breach(review_times, slo_r['threshold_hours']):.0f}%")
        print(f"  Merge Latency:    avg {avg_or_na(merge_times):>6}  "
              f"SLO ≤{slo_m['threshold_hours']}h  "
              f"breach {pct_breach(merge_times, slo_m['threshold_hours']):.0f}%")
        print(f"  Blocker Resolve:  avg {avg_or_na(blocker_times):>6}  "
              f"SLO ≤{slo_b['threshold_hours']}h  "
              f"breach {pct_breach(blocker_times, slo_b['threshold_hours']):.0f}%")

        # Breach warnings
        breaches = []
        if pct_breach(review_times, slo_r["threshold_hours"]) > config["error_budget"]["review_latency_pct"] * 100:
            breaches.append("review_latency")
        if pct_breach(merge_times, slo_m["threshold_hours"]) > config["error_budget"]["merge_latency_pct"] * 100:
            breaches.append("merge_latency")
        if breaches:
            print(f"\n  SLO BREACH: {', '.join(breaches)} — review team process")


def cmd_check(slo_name: str) -> None:
    config = _ensure_config()
    if slo_name not in config["slo_definitions"]:
        print(f"Unknown SLO: {slo_name}")
        sys.exit(1)

    slo = config["slo_definitions"][slo_name]
    events = _recent_events(168)
    print(f"SLO: {slo_name} — {slo['description']}")
    print(f"  Threshold: {slo.get('threshold_hours', slo.get('threshold_tasks_per_day', 'N/A'))} {slo['unit']}")
    print(f"  Events in window: {len(events)}")


def cmd_log_event(event_type: str, duration_hours: float, task_id: str = "", detail: str = "") -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    event = {
        "timestamp": time.time(),
        "type": event_type,
        "duration_hours": duration_hours,
        "task_id": task_id,
        "detail": detail,
    }
    with open(SLA_LOG, "a") as f:
        f.write(json.dumps(event) + "\n")
    print(f"Logged: {event_type} ({duration_hours}h)")


def cmd_collect(days: int = 7) -> None:
    """Auto-collect SLA metrics from git log and merge commits.

    Extracts:
      - merge_latency: time between PR open and merge
      - task_velocity: merge commits per day
    Logs collected data to sla_events.jsonl for weekly reporting.
    """
    import subprocess

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    since_date = f"{days} days ago"
    collected = 0

    try:
        # Collect merge commits with timestamps
        result = subprocess.run(
            ["git", "log", "--merges", "--since", since_date,
             "--format=%H|%ct|%s"],
            capture_output=True, text=True, timeout=15
        )
        if result.returncode == 0 and result.stdout.strip():
            merges = []
            for line in result.stdout.strip().split("\n"):
                parts = line.split("|", 2)
                if len(parts) >= 3:
                    merges.append({
                        "hash": parts[0],
                        "ts": int(parts[1]),
                        "subject": parts[2],
                    })

            for m in merges:
                # Find the first parent commit (pre-merge state) to estimate
                # merge latency
                parent_result = subprocess.run(
                    ["git", "log", "--format=%ct", f"{m['hash']}^1..{m['hash']}^2",
                     "--since", since_date],
                    capture_output=True, text=True, timeout=10
                )
                if parent_result.returncode == 0:
                    timestamps = [int(t) for t in parent_result.stdout.strip().split("\n") if t.strip()]
                    if timestamps:
                        first_commit_ts = min(timestamps)
                        latency_hours = (m["ts"] - first_commit_ts) / 3600
                        if 0 < latency_hours < 720:  # sanity: < 30 days
                            cmd_log_event("merge", latency_hours, m["hash"][:8], m["subject"][:80])
                            collected += 1

            # Also log task completion count for velocity
            if merges:
                velocity = len(merges) / days
                # Log as a summary event
                cmd_log_event("task_complete", 0, f"auto:{len(merges)}_merges",
                              f"Velocity: {velocity:.1f} merges/day over {days} days")

    except (subprocess.TimeoutExpired, FileNotFoundError, OSError) as e:
        print(f"Auto-collect warning: {e}")

    print(f"Auto-collected {collected} SLA events from git history ({days} days)")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="SLA tracker for team workflows")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize SLA config")
    sub.add_parser("report", help="Full SLA report").add_argument("--json", action="store_true")
    p_check = sub.add_parser("check", help="Check specific SLO")
    p_check.add_argument("--slo", required=True)

    p_log = sub.add_parser("log", help="Log an SLA event")
    p_log.add_argument("--type", required=True, dest="event_type")
    p_log.add_argument("--duration", type=float, required=True, dest="duration_hours")
    p_log.add_argument("--task", default="")
    p_log.add_argument("--detail", default="")

    p_collect = sub.add_parser("collect", help="Auto-collect SLA metrics from git history")
    p_collect.add_argument("--days", type=int, default=7, help="Days of history to collect (default: 7)")

    args = parser.parse_args()

    if args.command == "init":
        cmd_init()
    elif args.command == "report":
        cmd_report(getattr(args, "json", False))
    elif args.command == "check":
        cmd_check(args.slo)
    elif args.command == "log":
        cmd_log_event(args.event_type, args.duration_hours, args.task, args.detail)
    elif args.command == "collect":
        cmd_collect(getattr(args, "days", 7))
    else:
        cmd_report()


if __name__ == "__main__":
    main()
