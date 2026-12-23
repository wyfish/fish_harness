#!/usr/bin/env python3
"""Post-Fix Obligation Tracker — Tracks hotfix 24h regression test obligations.

Usage:
    python3 track_post_fix_obligation.py record --incident-id INC001 \
        --task "add regression test for null-pointer in payment" \
        --due "2026-08-29T14:30:00" --state-dir .hermes/state/

    python3 track_post_fix_obligation.py list --state-dir .hermes/state/

    python3 track_post_fix_obligation.py check --state-dir .hermes/state/
    # Exit 0: all obligations resolved or within deadline
    # Exit 1: one or more obligations overdue
    # Exit 2: no obligations found (no hotfixes tracked)

Output (JSON):
    {"obligations": [...], "overdue": [...], "status": "ok|overdue|empty"}
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone


OBLIGATIONS_FILE = "post_fix_obligations.json"


def load_obligations(state_dir):
    path = os.path.join(state_dir, OBLIGATIONS_FILE)
    if not os.path.exists(path):
        return [], None
    try:
        with open(path) as f:
            obligations = json.load(f)
        if not isinstance(obligations, list):
            return None, "obligation state must be a JSON array"
        return obligations, None
    except (json.JSONDecodeError, IOError) as exc:
        return None, f"obligation state is corrupt or unreadable: {exc}"


def save_obligations(state_dir, obligations):
    path = os.path.join(state_dir, OBLIGATIONS_FILE)
    os.makedirs(state_dir, exist_ok=True)
    with open(path, "w") as f:
        json.dump(obligations, f, indent=2)


def cmd_record(args):
    obligations, error = load_obligations(args.state_dir)
    if error:
        print(json.dumps({"status": "corrupt_state", "error": error}, indent=2), file=sys.stderr)
        return 1
    now = datetime.now(timezone.utc).isoformat()
    obligations.append({
        "incident_id": args.incident_id,
        "task": args.task,
        "due": args.due,
        "created_at": now,
        "status": "pending",
        "resolved_at": None,
    })
    save_obligations(args.state_dir, obligations)
    print(json.dumps({"status": "recorded", "count": len(obligations)}, indent=2))


def cmd_list(args):
    obligations, error = load_obligations(args.state_dir)
    if error:
        print(json.dumps({"status": "corrupt_state", "error": error}, indent=2), file=sys.stderr)
        return 1
    if not obligations:
        print(json.dumps({"obligations": [], "status": "empty"}, indent=2))
        return
    print(json.dumps({"obligations": obligations, "count": len(obligations)}, indent=2))


def cmd_check(args):
    obligations, error = load_obligations(args.state_dir)
    if error:
        print(json.dumps({"obligations": [], "overdue": [], "status": "corrupt_state", "error": error}, indent=2))
        sys.exit(1)
    if not obligations:
        print(json.dumps({"obligations": [], "overdue": [], "status": "empty"}, indent=2))
        sys.exit(2)

    now = datetime.now(timezone.utc)
    overdue = []
    for o in obligations:
        if o["status"] == "resolved":
            continue
        try:
            due = datetime.fromisoformat(o["due"])
            # Normalize: if due is naive, make it UTC-aware for comparison
            if due.tzinfo is None:
                due = due.replace(tzinfo=timezone.utc)
            if now > due:
                overdue.append(o)
        except (ValueError, KeyError):
            overdue.append(o)

    status = "overdue" if overdue else "ok"
    result = {
        "obligations": obligations,
        "overdue": overdue,
        "overdue_count": len(overdue),
        "status": status,
    }
    print(json.dumps(result, indent=2))
    sys.exit(1 if overdue else 0)


def cmd_resolve(args):
    obligations, error = load_obligations(args.state_dir)
    if error:
        print(json.dumps({"status": "corrupt_state", "error": error}, indent=2), file=sys.stderr)
        return 1
    found = False
    for o in obligations:
        if o["incident_id"] == args.incident_id and o["status"] == "pending":
            o["status"] = "resolved"
            o["resolved_at"] = datetime.now(timezone.utc).isoformat()
            found = True
    if not found:
        print(json.dumps({"status": "not_found", "incident_id": args.incident_id}, indent=2))
        sys.exit(1)
    save_obligations(args.state_dir, obligations)
    print(json.dumps({"status": "resolved", "incident_id": args.incident_id}, indent=2))


def main():
    parser = argparse.ArgumentParser(
        description="Post-Fix Obligation Tracker — Hotfix 24h regression test tracking"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_record = subparsers.add_parser("record", help="Record a new post-fix obligation")
    p_record.add_argument("--incident-id", required=True, help="Incident identifier")
    p_record.add_argument("--task", required=True, help="Description of the required test")
    p_record.add_argument("--due", required=True, help="ISO timestamp deadline (24h from hotfix)")
    p_record.add_argument("--state-dir", default=".hermes/state/", help="State directory")

    p_list = subparsers.add_parser("list", help="List all obligations")
    p_list.add_argument("--state-dir", default=".hermes/state/", help="State directory")

    p_check = subparsers.add_parser("check", help="Check for overdue obligations")
    p_check.add_argument("--state-dir", default=".hermes/state/", help="State directory")

    p_resolve = subparsers.add_parser("resolve", help="Mark an obligation as resolved")
    p_resolve.add_argument("--incident-id", required=True, help="Incident identifier")
    p_resolve.add_argument("--state-dir", default=".hermes/state/", help="State directory")

    args = parser.parse_args()

    if args.command == "record":
        return cmd_record(args)
    elif args.command == "list":
        return cmd_list(args)
    elif args.command == "check":
        cmd_check(args)
    elif args.command == "resolve":
        return cmd_resolve(args)


if __name__ == "__main__":
    sys.exit(main() or 0)