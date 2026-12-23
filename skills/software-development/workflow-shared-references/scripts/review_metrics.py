#!/usr/bin/env python3
"""Review effectiveness metrics — observable facts about one change's review chain.

Answers question that matters for delivery speed: did reviews spend their findings
on business defects, or on side issues that never changed the code?

Reads only local state artifacts. Reports what is observable and marks the rest
NEEDS DATA; it never invents an implementation duration it cannot measure.

Usage:
    python3.11 review_metrics.py --state-dir <repo>/.hermes/state [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROLE_TYPES = ("independent", "acceptance", "quality")


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}
    return data if isinstance(data, dict) else {}


def timestamp(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def collect(state_dir: Path) -> dict:
    state = state_dir.resolve()
    lane = read_json(state / "lane_event.json")
    plan = read_json(state / "plan.json")
    verification = read_json(state / "verification.json")
    reviews = []
    for path in sorted((state / "reviews").glob("*.json")) if (state / "reviews").is_dir() else []:
        review = read_json(path)
        if review:
            review["_id"] = path.stem
            reviews.append(review)
    active = [review for review in reviews if str(review.get("status", "active")).lower() != "superseded"]
    superseded = [review for review in reviews if str(review.get("status", "")).lower() == "superseded"]

    replacements = 0
    ledger = state / "review-replacements.jsonl"
    if ledger.is_file():
        for line in ledger.read_text().splitlines():
            if line.strip():
                replacements += 1

    rounds = {role: sum(1 for review in active if review.get("review_type") == role) for role in ROLE_TYPES}
    blocking = sum(review["blocking_findings"] for review in active
                   if type(review.get("blocking_findings")) is int)
    nonblocking = sum(review["nonblocking_findings"] for review in active
                      if type(review.get("nonblocking_findings")) is int)
    findings = blocking + nonblocking

    started = timestamp(lane.get("created_at") or lane.get("recorded_at"))
    finished = timestamp(verification.get("verified_at"))
    if finished is None and (state / "verification.json").is_file():
        finished = datetime.fromtimestamp((state / "verification.json").stat().st_mtime, tz=timezone.utc)
    gate_span_hours = None
    if started and finished and finished >= started:
        gate_span_hours = round((finished - started).total_seconds() / 3600, 2)

    return {
        "state_dir": str(state),
        "route": str(plan.get("route") or lane.get("route") or ""),
        "review_rounds": rounds,
        "review_artifacts": len(active),
        "superseded_reviews": len(superseded),
        "authorized_replacements": replacements,
        "restaged_events": len(superseded) + replacements,
        "blocking_findings": blocking,
        "nonblocking_findings": nonblocking,
        "blocking_share": round(blocking / findings, 2) if findings else None,
        "gate_span_hours": gate_span_hours,
        "implementation_span_hours": None,
        "verification_status": verification.get("status"),
        "verification_mode": verification.get("verification_mode", "unspecified"),
    }


def targets(metrics: dict) -> list[dict]:
    blocking_share = metrics["blocking_share"]
    findings = metrics["blocking_findings"] + metrics["nonblocking_findings"]
    rounds = max(metrics["review_rounds"].values()) if metrics["review_rounds"] else 0
    graded = metrics["review_artifacts"] > 0
    return [
        {
            "target": "blocking_findings_share >= 0.60",
            "observed": blocking_share if findings else "NEEDS DATA",
            "status": ("PASS" if blocking_share is not None and blocking_share >= 0.6
                       else "NEEDS DATA" if blocking_share is None else "MISS"),
            "meaning": "reviews spend their findings on business defects, not side issues",
        },
        {
            "target": "max_review_rounds_per_role <= 2",
            "observed": rounds if graded else "NEEDS DATA",
            "status": ("PASS" if rounds <= 2 else "MISS") if graded else "NEEDS DATA",
            "meaning": "a change is not re-reviewed repeatedly inside one role",
        },
        {
            "target": "restaged_events <= 1",
            "observed": metrics["restaged_events"],
            "status": "PASS" if metrics["restaged_events"] <= 1 else "MISS",
            "meaning": "scope-scoped staleness keeps unrelated edits from restaging reviews",
        },
        {
            "target": "gate_span_hours <= 0.5 * implementation_span_hours",
            "observed": metrics["gate_span_hours"],
            "status": "NEEDS DATA" if metrics["implementation_span_hours"] is None else "REPORTED",
            "meaning": "review overhead stays below half of the implementation effort",
        },
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description="Review effectiveness metrics from local state")
    parser.add_argument("--state-dir", default=".hermes/state", help="State directory of one change")
    parser.add_argument("--json", action="store_true", help="Machine-readable output")
    args = parser.parse_args()
    state = Path(args.state_dir)
    if not state.is_dir():
        print(f"review_metrics: no state directory at {state}", file=sys.stderr)
        raise SystemExit(2)
    metrics = collect(state)
    metrics["targets"] = targets(metrics)
    if args.json:
        print(json.dumps(metrics, ensure_ascii=False, indent=1))
        return
    print(f"route={metrics['route'] or 'unknown'} artifacts={metrics['review_artifacts']} "
          f"restaged={metrics['restaged_events']} blocking={metrics['blocking_findings']} "
          f"nonblocking={metrics['nonblocking_findings']} share={metrics['blocking_share']}")
    for row in metrics["targets"]:
        print(f"[{row['status']}] {row['target']} — observed {row['observed']}")
    print("Targets are tuning signals, not a gate. They never authorize skipping review.")


if __name__ == "__main__":
    main()
