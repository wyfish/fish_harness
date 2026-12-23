#!/usr/bin/env python3
"""Lane Event Emitter — Structured lane event output and validation.

Called at lane state transitions. Validates that event names and fault
classes match the shared lane event schema.

Usage:
    # Emit a lane event
    python3 lane_event.py --event lane.blocked --phase execution \\
        --fault review_stale --provenance live_lane \\
        --route lean --lane-id my-feature-001

    # Validate a lane event JSON
    python3 lane_event.py --validate event.json

Output (JSON):
    {"event": "lane.blocked", "phase": "execution", "fault_class": "review_stale",
     "provenance": "live_lane", "route": "lean", "lane_id": "my-feature-001",
     "sequence": 3, "timestamp": "2026-05-22T..."}
"""

import argparse
import json
import fcntl
import os
import uuid
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from route_contracts import load_route_contracts


VALID_EVENTS = {
    "lane.started", "lane.ready", "lane.blocked",
    "lane.red", "lane.green", "lane.commit.created",
    "lane.pr.opened", "lane.merge.ready", "lane.finished",
    "lane.failed", "lane.reconciled", "lane.superseded",
    "lane.closed", "lane.upgraded", "lane.downgraded",
    "branch.stale_against_main",
}

VALID_PROVENANCE = {"live_lane", "test", "healthcheck", "replay", "transport"}

VALID_FAULTS = {
    "authority_gap", "approval_stale", "trust_gate", "packet_stale",
    "review_stale", "evidence_missing", "evidence_mismatch",
    "environment", "branch_divergence", "compile_red", "test_red",
    "mcp_handshake", "provider_failure", "tool_runtime",
}

VALID_ROUTES = frozenset(load_route_contracts()["routes"])

EVENT_LOG = Path.home() / ".hermes" / "state" / "lane_events.jsonl"


def validate_event(event_data):
    """Validate an event against the schema."""
    errors = []
    if not isinstance(event_data, dict):
        return ["Event must be an object"]
    for field in ("event", "provenance", "fault_class", "route"):
        if field in event_data and not isinstance(event_data[field], str):
            errors.append(f"{field} must be a string")
    # Type-check before enum membership (lists/dicts are not hashable).
    if errors:
        return errors

    event = event_data.get("event", "")
    if event not in VALID_EVENTS:
        errors.append(f"Invalid event: {event} (valid: {sorted(VALID_EVENTS)})")

    provenance = event_data.get("provenance", "")
    if provenance and provenance not in VALID_PROVENANCE:
        errors.append(f"Invalid provenance: {provenance}")

    fault = event_data.get("fault_class", "")
    if fault and fault not in VALID_FAULTS:
        errors.append(f"Invalid fault_class: {fault} (valid: {sorted(VALID_FAULTS)})")

    route = event_data.get("route", "")
    if route and route not in VALID_ROUTES:
        errors.append(f"Invalid route: {route}")

    if not event_data.get("lane_id"):
        errors.append("Missing lane_id")

    if not event_data.get("timestamp"):
        errors.append("Missing timestamp")

    return errors


def append_event(event, log_path):
    """Synchronous locked reducer; sequence local to each lane."""
    path = Path(log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        rows = []
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict) or validate_event(row):
                raise ValueError(f"Invalid event JSONL line {number}")
            rows.append(row)
        lane_rows = [r for r in rows if r["lane_id"] == event["lane_id"]]
        previous = lane_rows[-1] if lane_rows else None
        key = event.get("idempotency_key")
        if key:
            matches = [r for r in lane_rows if r.get("idempotency_key") == key]
            if matches:
                prior = matches[-1]
                fields = ("event", "phase", "fault_class", "route", "candidate_fingerprint", "blocked_ref")
                if any(prior.get(k) != event.get(k) for k in fields):
                    raise ValueError("Idempotency key reused with conflicting payload")
                return dict(prior, idempotent=True)
        terminal = {"lane.finished", "lane.failed", "lane.closed", "lane.superseded"}
        if previous and previous["event"] in terminal:
            if previous["event"] == event["event"]:
                if any(previous.get(k) != event.get(k) for k in ("candidate_fingerprint", "route", "fault_class", "phase")):
                    raise ValueError("Conflicting duplicate terminal event")
                return dict(previous, idempotent=True)
            if event["event"] != "lane.closed":
                raise ValueError(f"Lane is terminal ({previous['event']}); event rejected")
        if event["event"] == "lane.reconciled":
            ref = event.get("blocked_ref")
            blocked = next((r for r in lane_rows if r.get("event_id") == ref and r["event"] == "lane.blocked"), None)
            if (not ref or not blocked or not previous or previous["event"] != "lane.blocked"
                    or ref != previous.get("event_id")):
                raise ValueError("Reconciliation must reference current blocked event")
        event.update(schema_version=2, sequence=len(lane_rows) + 1, event_id=uuid.uuid4().hex)
        errors = validate_event(event)
        if errors:
            raise ValueError("; ".join(errors))
        stream.seek(0, 2)
        stream.write(json.dumps(event) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
        return event


def emit_event(args):
    event = {
        "event": args.event, "phase": args.phase or "", "fault_class": args.fault or "",
        "provenance": args.provenance or "live_lane", "route": args.route or "",
        "lane_id": args.lane_id or "unknown", "timestamp": datetime.utcnow().isoformat() + "Z",
        "idempotency_key": getattr(args, "idempotency_key", None),
        "blocked_ref": getattr(args, "blocked_ref", None),
        "candidate_fingerprint": getattr(args, "candidate_fingerprint", None),
    }
    try:
        result = append_event(event, EVENT_LOG)
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": "transition_rejected", "errors": [str(exc)]}))
        sys.exit(1)
    print(json.dumps(result, indent=2))
    sys.exit(0)


def main():
    parser = argparse.ArgumentParser(description="Lane Event Emitter & Validator")
    sub = parser.add_subparsers(dest="command")

    # Emit subcommand
    emit_p = sub.add_parser("emit", help="Emit a lane event")
    emit_p.add_argument("--event", required=True, help="Event name (lane.started, lane.blocked, etc.)")
    emit_p.add_argument("--phase", help="Current phase (routing, execution, review, verification)")
    emit_p.add_argument("--fault", help="Fault class (only for lane.blocked/lane.failed)")
    emit_p.add_argument("--provenance", default="live_lane", help="Event provenance")
    emit_p.add_argument("--route", help="Current route (fast, exploratory, investigation, lean, full, hotfix, ai_release, audit)")
    emit_p.add_argument("--lane-id", default="unknown", help="Unique lane identifier")

    emit_p.add_argument("--idempotency-key", help="Stable producer retry key")
    emit_p.add_argument("--blocked-ref", help="Current blocked event_id")
    emit_p.add_argument("--candidate-fingerprint", help="Candidate lineage, not authorization")

    # Validate subcommand
    val_p = sub.add_parser("validate", help="Validate a lane event JSON file")
    val_p.add_argument("file", help="JSON file to validate")

    # Query subcommand
    q_p = sub.add_parser("query", help="Query event log")
    q_p.add_argument("--last", type=int, default=10, help="Show last N events")
    q_p.add_argument("--lane-id", help="Filter by lane ID")
    q_p.add_argument("--event", help="Filter by event name")

    args = parser.parse_args()

    if args.command == "emit":
        emit_event(args)
    elif args.command == "validate":
        with open(args.file) as f:
            data = json.load(f)
        errors = validate_event(data)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            sys.exit(1)
        print(json.dumps({"valid": True}, indent=2))
        sys.exit(0)
    elif args.command == "query":
        if not EVENT_LOG.exists():
            print(json.dumps({"events": [], "count": 0}))
            sys.exit(0)
        events = []
        for line in EVENT_LOG.read_text().strip().split("\n"):
            if not line.strip():
                continue
            e = json.loads(line)
            if args.lane_id and e.get("lane_id") != args.lane_id:
                continue
            if args.event and e.get("event") != args.event:
                continue
            events.append(e)
        events = events[-args.last:]
        print(json.dumps({"events": events, "count": len(events)}, indent=2))
    else:
        parser.print_help()


if __name__ == "__main__":
    main()