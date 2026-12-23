#!/usr/bin/env python3
from __future__ import annotations

"""Report strict route compliance using canonical contracts and gate_enforcer."""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from gate_enforcer import check_gates, _execution_binding, _binding_failure
from route_contracts import load_route_contracts


MANIFEST = load_route_contracts()
ROUTES = MANIFEST["routes"]


def report_compliance(route: str, evidence_dir: Path, candidate_root: Path | None = None,
                      *, lane_id: str | None = None) -> dict:
    try:
        route, state, root, lane = _execution_binding(route, evidence_dir, candidate_root, lane_id)
    except (OSError, ValueError, TypeError) as exc:
        return _project_compliance(route, _binding_failure(route, evidence_dir, exc))
    enforced = check_gates(route, state, root)
    report = _project_compliance(route, enforced)
    report.update(candidate_root=str(root), state_dir=str(state), lane_id=lane)
    return report


def _project_compliance(route: str, enforced: dict) -> dict:
    """Present native gate results or fail-closed binding diagnostics."""
    gates = []
    for gate_id, check_ids in ROUTES.get(route, {}).get("gate_checks", {}).items():
        related = {key: enforced["checks"].get(key, "MISSING") for key in check_ids}
        status = "PASS" if all(str(value).startswith(("PASS", "SKIPPED")) for value in related.values()) else "FAIL"
        if related and all(str(value).startswith("SKIPPED") for value in related.values()):
            status = "SKIPPED"
        canonical = enforced.get("gate_results", {}).get(gate_id)
        if canonical:
            status = canonical["status"]
        gates.append({"gate_id": gate_id, "status": status, "checks": related})
    return {
        "route": route,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "total_gates": len(gates),
        "passed": sum(gate["status"] == "PASS" for gate in gates),
        "skipped": sum(gate["status"] == "SKIPPED" for gate in gates),
        "failed": sum(gate["status"] not in {"PASS", "SKIPPED"} for gate in gates),
        "compliant": enforced["valid"] and all(gate["status"] in {"PASS", "SKIPPED"} for gate in gates),
        "gates": gates,
        "errors": enforced["errors"],
        "checks": enforced["checks"],
        **{key: enforced[key] for key in ("candidate_root", "state_dir", "lane_id", "candidate_fingerprint") if key in enforced},
    }


def format_text(report: dict) -> str:
    lines = [f"GATE COMPLIANCE — {report['route'].upper()}", f"Compliance: {report['passed']}/{report['total_gates']}"]
    for gate in report["gates"]:
        lines.append(f"  {gate['gate_id']}: {gate['status']}")
    for error in report["errors"]:
        lines.append(f"  FAIL: {error}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Strict Gate Compliance Reporter")
    parser.add_argument("--route", required=True, choices=list(ROUTES))
    parser.add_argument("--gates", default="all", help="Deprecated; canonical route gates are always checked")
    parser.add_argument("--evidence", default=".hermes/state/")
    parser.add_argument("--candidate-root", help="Explicit absolute candidate root; required for external evidence")
    parser.add_argument("--lane-id", help="Optional lane binding; conflicts with evidence fail closed")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--ci", action="store_true")
    args = parser.parse_args()
    evidence = Path(args.evidence)
    report = report_compliance(args.route, evidence,
                               args.candidate_root if args.candidate_root is not None else None,
                               lane_id=args.lane_id)
    print(json.dumps(report, indent=2) if args.json else format_text(report))
    if not report["compliant"] and (args.ci or report["checks"].get("binding") == "FAIL"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
