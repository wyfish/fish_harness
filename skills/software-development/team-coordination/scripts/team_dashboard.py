#!/usr/bin/env python3
from __future__ import annotations
"""Real-time team dashboard generator for multi-developer/multi-agent projects.

Reads .hermes/state/ artifacts (plan.json, tasks/*.json, reviews/*.json, locks/*.lock)
and generates a live status view. Supports terminal output (default), JSON (--json),
and Markdown (--markdown) for pasting into team channels.

Usage:
    python3 team_dashboard.py                    # Terminal view
    python3 team_dashboard.py --json             # JSON for programmatic use
    python3 team_dashboard.py --markdown         # Markdown for Slack/Discord/GitHub
    python3 team_dashboard.py --watch 30         # Auto-refresh every 30s
"""

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

STATE_DIR = Path(".hermes/state")
TASKS_DIR = STATE_DIR / "tasks"
REVIEWS_DIR = STATE_DIR / "reviews"
LOCKS_DIR = STATE_DIR / "locks"
PLAN_FILE = STATE_DIR / "plan.json"


def _read_json(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (json.JSONDecodeError, OSError):
        return None


def _read_plan() -> dict:
    return _read_json(PLAN_FILE) or {}


def _read_tasks() -> list[dict]:
    tasks = []
    if TASKS_DIR.exists():
        for f in sorted(TASKS_DIR.glob("*.json")):
            data = _read_json(f)
            if data:
                data["_file"] = f.stem
                tasks.append(data)
    return tasks


def _read_reviews() -> dict[str, dict]:
    reviews = {}
    if REVIEWS_DIR.exists():
        for f in sorted(REVIEWS_DIR.glob("*.json")):
            data = _read_json(f)
            if data:
                reviews[f.stem] = data
    return reviews


def _read_locks() -> list[dict]:
    locks = []
    if LOCKS_DIR.exists():
        for f in sorted(LOCKS_DIR.glob("*.lock")):
            data = _read_json(f)
            if data:
                age = time.time() - data.get("acquired_at", 0)
                ttl = data.get("ttl_seconds", 3600)
                if age <= ttl:
                    data["_remaining"] = int(ttl - age)
                    locks.append(data)
    return locks


def _task_status(task: dict, reviews: dict) -> str:
    task_id = task.get("task_id", task.get("_file", "?"))
    status = task.get("status", "unknown")

    if status == "blocked":
        return "BLOCKED"
    if status in ("failed", "error"):
        return "FAILED"

    review = reviews.get(task_id, {})
    if review:
        rv = review.get("verdict", review.get("status", ""))
        if rv == "PASS":
            return "REVIEWED"
        if rv in ("FAIL", "NEEDS_CHANGE"):
            return "RECHECK"

    if status == "complete":
        return "DONE"
    if status == "in_progress":
        return "IN PROG"
    return status.upper()


def _color_status(s: str) -> str:
    colors = {
        "DONE":     "\033[32m",  # green
        "REVIEWED": "\033[36m",  # cyan
        "IN PROG":  "\033[33m",  # yellow
        "BLOCKED":  "\033[31m",  # red
        "FAILED":   "\033[31m",  # red
        "RECHECK":  "\033[35m",  # magenta
        "TODO":     "\033[90m",  # gray
    }
    reset = "\033[0m"
    c = colors.get(s, "")
    return f"{c}{s:<9}{reset}"


def terminal_view(tasks: list[dict], reviews: dict, locks: list[dict], plan: dict) -> str:
    lines = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    lines.append(f"Team Dashboard — {ts}")
    lines.append("=" * 78)

    # Plan summary
    plan_name = plan.get("name", plan.get("feature", "(unnamed)"))
    total = len(tasks)
    done = sum(1 for t in tasks if _task_status(t, reviews) in ("DONE", "REVIEWED"))
    blocked = sum(1 for t in tasks if _task_status(t, reviews) == "BLOCKED")
    lines.append(f"Feature: {plan_name}  |  Tasks: {done}/{total} done"
                 + (f"  |  {blocked} blocked" if blocked else ""))

    # Task table
    lines.append("")
    header = f"  {'TASK':<6} {'STATUS':<11} {'OWNER':<12} {'REVIEW':<10} {'BLOCKER':<20}"
    lines.append(header)
    lines.append("  " + "-" * 65)

    for t in tasks:
        tid = t.get("task_id", t.get("_file", "?"))
        status = _task_status(t, reviews)
        owner = t.get("owner", t.get("owner_id", "—"))
        review_v = reviews.get(tid, {}).get("verdict", "—")
        blocker = t.get("blocked_by", t.get("blocker", "—"))
        if isinstance(blocker, list):
            blocker = ",".join(blocker)
        lines.append(f"  {tid:<6} {_color_status(status)} {owner:<12} "
                     f"{str(review_v):<10} {str(blocker):<20}")

    # Active locks
    if locks:
        lines.append("")
        lines.append("Active Locks:")
        for lk in locks:
            lines.append(f"  {lk['resource']:<35} {lk['owner']:<12} "
                         f"({lk['_remaining']}s remaining)")
    else:
        lines.append("")
        lines.append("Active Locks: none")

    # Review queue
    pending_review = [(t.get("task_id", t.get("_file", "?")), _task_status(t, reviews))
                      for t in tasks if _task_status(t, reviews) == "DONE"]
    if pending_review:
        lines.append("")
        lines.append("Review Queue (needs human review):")
        for tid, _ in pending_review:
            lines.append(f"  → {tid}")

    # Health
    ref_check = STATE_DIR.parent / "check_references_result.txt"
    lines.append("")
    lines.append("Pack Health: run check_references.py + check_templates.py for integrity")

    return "\n".join(lines)


def markdown_view(tasks: list[dict], reviews: dict, locks: list[dict], plan: dict) -> str:
    lines = []
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    plan_name = plan.get("name", plan.get("feature", "(unnamed)"))
    done = sum(1 for t in tasks if _task_status(t, reviews) in ("DONE", "REVIEWED"))
    lines.append(f"## Team Dashboard — {ts}")
    lines.append(f"**Feature:** {plan_name} | **Progress:** {done}/{len(tasks)} tasks done")
    lines.append("")
    lines.append("| Task | Status | Owner | Review | Blocker |")
    lines.append("|------|--------|-------|--------|---------|")
    for t in tasks:
        tid = t.get("task_id", t.get("_file", "?"))
        status = _task_status(t, reviews)
        owner = t.get("owner", t.get("owner_id", "—"))
        review_v = reviews.get(tid, {}).get("verdict", "—")
        blocker = t.get("blocked_by", t.get("blocker", "—"))
        if isinstance(blocker, list):
            blocker = ", ".join(blocker)
        lines.append(f"| {tid} | {status} | {owner} | {review_v} | {blocker} |")

    if locks:
        lines.append("")
        lines.append("### Active Locks")
        for lk in locks:
            lines.append(f"- `{lk['resource']}` — {lk['owner']} ({lk['_remaining']}s remaining)")

    return "\n".join(lines)


def json_view(tasks: list[dict], reviews: dict, locks: list[dict], plan: dict) -> str:
    result = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "feature": plan.get("name", plan.get("feature", "(unnamed)")),
        "task_count": len(tasks),
        "tasks": [],
        "active_locks": len(locks),
        "lock_details": locks,
    }
    for t in tasks:
        tid = t.get("task_id", t.get("_file", "?"))
        result["tasks"].append({
            "task_id": tid,
            "status": _task_status(t, reviews),
            "owner": t.get("owner", t.get("owner_id", "—")),
            "review_verdict": reviews.get(tid, {}).get("verdict"),
            "blocker": t.get("blocked_by", t.get("blocker")),
        })
    return json.dumps(result, indent=2)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Team dashboard generator")
    parser.add_argument("--json", action="store_true", help="JSON output")
    parser.add_argument("--markdown", action="store_true", help="Markdown output for team channels")
    parser.add_argument("--watch", type=int, default=0, metavar="SECONDS",
                        help="Auto-refresh every N seconds")
    args = parser.parse_args()

    while True:
        tasks = _read_tasks()
        reviews = _read_reviews()
        locks = _read_locks()
        plan = _read_plan()

        if args.json:
            output = json_view(tasks, reviews, locks, plan)
        elif args.markdown:
            output = markdown_view(tasks, reviews, locks, plan)
        else:
            output = terminal_view(tasks, reviews, locks, plan)

        # Clear screen in watch mode
        if args.watch > 0:
            os.system("clear" if sys.platform != "win32" else "cls")

        print(output)

        if args.watch <= 0:
            break
        time.sleep(args.watch)


if __name__ == "__main__":
    main()
