#!/usr/bin/env python3
from __future__ import annotations
"""Review request notification checker for multi-developer teams.

Scans .hermes/state/ for tasks that are DONE (implementation complete, agent
dual-review passed) but awaiting human review. Produces a notification summary
that can be sent to team channels or used as a cron job.

Usage:
    python3 review_notifier.py                    # Check for pending reviews
    python3 review_notifier.py --slack            # Slack-formatted message
    python3 review_notifier.py --json             # JSON output
    python3 review_notifier.py --since 2h         # Only reviews awaiting >2 hours
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path(".hermes/state")
TASKS_DIR = STATE_DIR / "tasks"
REVIEWS_DIR = STATE_DIR / "reviews"


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _parse_since(since_str: str) -> float:
    """Parse duration string like '30m', '2h', '1d' into seconds."""
    import re
    m = re.match(r"(\d+)\s*(m|h|d)", since_str)
    if not m:
        return 0
    n = int(m.group(1))
    unit = m.group(2)
    return n * {"m": 60, "h": 3600, "d": 86400}[unit]


def find_pending_reviews(since_seconds: float = 0) -> list[dict]:
    """Find tasks that need human review."""
    pending = []
    if not TASKS_DIR.exists():
        return pending

    for f in sorted(TASKS_DIR.glob("*.json")):
        task = _read_json(f)
        if not task:
            continue

        tid = task.get("task_id", f.stem)
        status = task.get("status", "")

        # Check if task is done and needs human oversight
        needs_human = (
            task.get("requires_human_review", False)
            or task.get("human_oversight_required", False)
            or any(kw in str(task.get("objective", "")).lower()
                   for kw in ["auth", "payment", "billing", "pii", "security"])
        )

        if status != "complete" or not needs_human:
            continue

        # Check if already reviewed by human
        review = _read_json(REVIEWS_DIR / f"{tid}.json")
        if review and review.get("human_review"):
            continue

        # Check how long it's been waiting
        review_mtime = 0
        review_path = REVIEWS_DIR / f"{tid}.json"
        if review_path.exists():
            review_mtime = review_path.stat().st_mtime

        task_mtime = f.stat().st_mtime
        waiting_since = max(task_mtime, review_mtime)
        waiting_seconds = time.time() - waiting_since

        if waiting_seconds >= since_seconds:
            pending.append({
                "task_id": tid,
                "objective": task.get("objective", task.get("title", "(unnamed)")),
                "owner": task.get("owner", task.get("owner_id", "unassigned")),
                "waiting_hours": round(waiting_seconds / 3600, 1),
                "changed_files": task.get("changed_files", []),
                "review_verdict": review.get("verdict", "none") if review else "none",
            })

    return pending


def terminal_output(pending: list[dict]) -> str:
    if not pending:
        return "No pending human reviews. All caught up."

    lines = [f"Pending Human Reviews: {len(pending)}"]
    lines.append("-" * 65)
    for p in pending:
        lines.append(f"  {p['task_id']:<8} waiting {p['waiting_hours']}h — {p['objective'][:50]}")
        lines.append(f"            owner: {p['owner']} | review: {p['review_verdict']} | "
                     f"files: {len(p['changed_files'])}")

    # Urgent flag for reviews waiting >4 hours
    urgent = [p for p in pending if p["waiting_hours"] > 4]
    if urgent:
        lines.append("")
        lines.append(f"URGENT: {len(urgent)} review(s) waiting >4 hours!")
        for p in urgent:
            lines.append(f"  → {p['task_id']}: {p['waiting_hours']}h — assigned to {p['owner']}")

    return "\n".join(lines)


def slack_output(pending: list[dict]) -> str:
    if not pending:
        return ":white_check_mark: All human reviews caught up."

    lines = [f":eyes: *{len(pending)} task(s) need human review*"]
    for p in sorted(pending, key=lambda x: -x["waiting_hours"]):
        emoji = ":red_circle:" if p["waiting_hours"] > 4 else ":large_yellow_circle:" if p["waiting_hours"] > 2 else ":large_green_circle:"
        lines.append(f"{emoji} `{p['task_id']}` — {p['objective'][:60]} "
                     f"(_waiting {p['waiting_hours']}h, owner: {p['owner']}_)")

    urgent = [p for p in pending if p["waiting_hours"] > 4]
    if urgent:
        lines.append(f"\n:warning: *{len(urgent)} review(s) blocked >4h!* "
                     f"Ping: {', '.join(p['owner'] for p in urgent)}")

    return "\n".join(lines)


def json_output(pending: list[dict]) -> str:
    return json.dumps({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "pending_count": len(pending),
        "urgent_count": len([p for p in pending if p["waiting_hours"] > 4]),
        "pending": pending,
    }, indent=2)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Review request notification checker")
    parser.add_argument("--slack", action="store_true", help="Slack-formatted output")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--since", default="0m", help="Only reviews awaiting >DURATION (e.g., 2h, 30m)")
    args = parser.parse_args()

    since_seconds = _parse_since(args.since)
    pending = find_pending_reviews(since_seconds)

    if args.json:
        print(json_output(pending))
    elif args.slack:
        print(slack_output(pending))
    else:
        print(terminal_output(pending))

    # Exit code: 1 if urgent reviews exist (for CI/cron alerting)
    if any(p["waiting_hours"] > 4 for p in pending):
        sys.exit(1)


if __name__ == "__main__":
    main()
