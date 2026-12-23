#!/usr/bin/env python3
"""Handoff Validator — runtime handoff hooks for typed edges (Harness Engineering P0a).

Inspired by OpenAI Agents SDK Handoffs + Guardrails. Runs before a downstream
task starts, validating that the upstream task's output meets the edge contract.

Hooks:
  - validate_output: check schema compliance, test pass rate, file existence
  - strip_boilerplate: remove verbose agent chatter, keep structured evidence
  - extract_contract: pull out specific fields per output_filter

Usage:
  # Validate a handoff edge
  python3 handoff_validator.py check --edge '{"from":"T1","to":"T2",...}' --from-task /path/to/T1.json

  # Filter task output for downstream context
  python3 handoff_validator.py filter --output-filter '["tests_passed","changed_files"]' --task-json /path/to/T1.json

  # Run all handoff hooks for a plan
  python3 handoff_validator.py handoff --plan-file .hermes/state/plan.json
"""

import argparse
import json
import sys
import os
from pathlib import Path
from typing import Optional


def validate_output(edge: dict, from_task_json: dict) -> tuple[bool, str]:
    """Validate that upstream task output meets edge contract.

    Checks:
      - schema: if edge declares expected artifact shape, verify fields exist
      - precondition: if edge declares e.g. "T1.tests_passed >= 80%", verify it
    """
    schema = edge.get("schema", {})
    precondition = edge.get("precondition", "")

    # Schema check
    if schema:
        if "fields" in schema:
            evidence = from_task_json.get("evidence", {})
            missing = [f for f in schema["fields"] if f not in evidence]
            if missing:
                return False, f"Schema violation: missing fields {missing}"

        if "class" in schema:
            # Check that the expected artifact class exists in changed_files
            class_name = schema["class"]
            changed = from_task_json.get("evidence", {}).get("changed_files", [])
            found = any(class_name.lower() in f.lower() for f in changed)
            if not found:
                return False, f"Schema violation: no file matches class '{class_name}'"

    # Precondition check
    if precondition:
        try:
            parts = precondition.split()
            if len(parts) == 3:
                field, op, threshold = parts
                field = field.split(".")[-1]  # strip "T1." prefix
                evidence = from_task_json.get("evidence", {})
                value = evidence.get(field, from_task_json.get(field, 0))
                threshold = float(threshold.rstrip("%")) / 100 if "%" in threshold else float(threshold)
                if op == ">=" and value < threshold:
                    return False, f"Precondition failed: {field}={value} {op} {threshold}"
                if op == "==" and value != threshold:
                    return False, f"Precondition failed: {field}={value} {op} {threshold}"
                if op == ">" and value <= threshold:
                    return False, f"Precondition failed: {field}={value} {op} {threshold}"
        except (ValueError, IndexError):
            pass  # Can't parse — non-fatal

    return True, "OK"


HANDOFF_HOOKS = {
    "validate_output": validate_output,
}


def strip_boilerplate(task_json: dict) -> dict:
    """Remove verbose agent chatter, keep structured evidence fields."""
    keep_fields = {"task_id", "status", "files", "evidence", "tdd", "token_usage", "cache_key"}
    return {k: v for k, v in task_json.items() if k in keep_fields}


def extract_contract(task_json: dict, output_filter: list[str]) -> dict:
    """Extract only specified fields for downstream context."""
    if not output_filter:
        return task_json
    result = {}
    for field in output_filter:
        parts = field.split(".")
        value = task_json
        for p in parts:
            if isinstance(value, dict):
                value = value.get(p, {})
            else:
                value = {}
                break
        result[field] = value
    return result


def run_handoff(edge: dict, from_task_json: dict) -> dict:
    """Run all handoff hooks for a single edge. Returns structured result."""
    hook_name = edge.get("on_handoff", "")
    output_filter = edge.get("output_filter")

    result = {
        "edge": f"{edge.get('from', '?')}→{edge.get('to', '?')}",
        "hook": hook_name or "none",
        "valid": True,
        "message": "OK",
        "filtered_output": None,
    }

    # Run validation hook
    if hook_name and hook_name in HANDOFF_HOOKS:
        hook_fn = HANDOFF_HOOKS[hook_name]
        valid, msg = hook_fn(edge, from_task_json)
        result["valid"] = valid
        result["message"] = msg

    # Apply output filter
    if output_filter:
        result["filtered_output"] = extract_contract(from_task_json, output_filter)
    else:
        result["filtered_output"] = strip_boilerplate(from_task_json)

    return result


def run_all_handoffs(plan: dict, tasks_dir: str = ".hermes/state/tasks") -> dict:
    """Run all handoff hooks for a plan's typed edges.

    Returns: {overall_valid: bool, results: [...], blocked_edges: [...]}
    """
    edges = plan.get("edges", [])
    tasks = plan.get("tasks", [])
    if not edges:
        return {"overall_valid": True, "results": [], "blocked_edges": [], "message": "No typed edges"}

    results = []
    blocked = []

    for edge in edges:
        from_id = edge.get("from", "")
        task_file = Path(tasks_dir) / f"{from_id}.json"

        if not task_file.exists():
            blocked.append({
                "edge": f"{from_id}→{edge.get('to', '?')}",
                "reason": f"Upstream task file not found: {task_file}",
            })
            continue

        try:
            from_task = json.loads(task_file.read_text())
        except (json.JSONDecodeError, OSError) as e:
            blocked.append({
                "edge": f"{from_id}→{edge.get('to', '?')}",
                "reason": f"Cannot read {task_file}: {e}",
            })
            continue

        result = run_handoff(edge, from_task)
        results.append(result)
        if not result["valid"]:
            blocked.append(result)

    overall_valid = len(blocked) == 0
    return {
        "overall_valid": overall_valid,
        "results": results,
        "blocked_edges": blocked,
        "total_edges": len(edges),
        "passed": len(results) - len(blocked),
        "failed": len(blocked),
    }


# ─── CLI ──────────────────────────────────────────────────────────────────────

def cmd_check(args):
    """Check a single handoff edge against upstream task output."""
    edge = json.loads(args.edge)
    with open(args.from_task) as f:
        from_task = json.load(f)

    if args.on_handoff:
        edge["on_handoff"] = args.on_handoff
    if args.output_filter:
        edge["output_filter"] = json.loads(args.output_filter)

    result = run_handoff(edge, from_task)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        status = "✓ PASS" if result["valid"] else "✗ FAIL"
        print(f"Handoff {result['edge']}: {status}")
        print(f"  Hook: {result['hook']}")
        print(f"  Message: {result['message']}")
        if result.get("filtered_output"):
            print(f"  Filtered: {json.dumps(result['filtered_output'], indent=2)[:200]}")

    sys.exit(0 if result["valid"] else 1)


def cmd_filter(args):
    """Filter task output for downstream consumption."""
    with open(args.task_json) as f:
        task = json.load(f)
    output_filter = json.loads(args.output_filter) if args.output_filter else None

    if output_filter:
        result = extract_contract(task, output_filter)
    else:
        result = strip_boilerplate(task)

    print(json.dumps(result, indent=2))


def cmd_handoff(args):
    """Run all handoff hooks for a plan."""
    with open(args.plan_file) as f:
        plan = json.load(f)

    result = run_all_handoffs(plan, args.tasks_dir)

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\nHandoff Validation Report")
        print(f"=========================")
        print(f"Edges: {result['total_edges']}  |  Passed: {result['passed']}  |  Failed: {result['failed']}")
        if result["blocked_edges"]:
            print(f"\nBlocked:")
            for b in result["blocked_edges"]:
                print(f"  ✗ {b.get('edge', '?')}: {b.get('reason', b.get('message', '?'))}")
        else:
            print(f"\nAll handoffs PASSED")
        if result["results"]:
            print(f"\nResults:")
            for r in result["results"][:5]:
                status = "✓" if r["valid"] else "✗"
                print(f"  {status} {r['edge']} [{r['hook']}]: {r['message'][:60]}")

    sys.exit(0 if result["overall_valid"] else 1)


def main():
    parser = argparse.ArgumentParser(description="Handoff Validator — typed edge runtime hooks")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Check a single handoff edge")
    p_check.add_argument("--edge", required=True, help="JSON edge definition")
    p_check.add_argument("--from-task", required=True, help="Path to upstream task JSON")
    p_check.add_argument("--on-handoff", help="Override on_handoff hook")
    p_check.add_argument("--output-filter", help="Override output_filter (JSON array)")
    p_check.add_argument("--json", action="store_true")

    p_filter = sub.add_parser("filter", help="Filter task output")
    p_filter.add_argument("--task-json", required=True)
    p_filter.add_argument("--output-filter", help="JSON array of dot-notated fields")

    p_handoff = sub.add_parser("handoff", help="Run all handoff hooks for a plan")
    p_handoff.add_argument("--plan-file", default=".hermes/state/plan.json")
    p_handoff.add_argument("--tasks-dir", default=".hermes/state/tasks")
    p_handoff.add_argument("--json", action="store_true")

    args = parser.parse_args()

    if args.cmd == "check":
        cmd_check(args)
    elif args.cmd == "filter":
        cmd_filter(args)
    elif args.cmd == "handoff":
        cmd_handoff(args)


if __name__ == "__main__":
    main()
