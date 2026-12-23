#!/usr/bin/env python3
"""Review Batcher — batch eligible tasks into single review packets.

Efficiency optimization P0b: batches independent tasks so one reviewer subagent
covers N tasks in one call, saving ~40% review tokens for 2-task batches.

Usage:
  # Check which tasks are eligible for batching
  python3 review_batcher.py check --tasks-dir .hermes/state/tasks

  # Create a batched review packet
  python3 review_batcher.py batch --tasks-dir .hermes/state/tasks --output .hermes/state/reviews/

  # Estimate savings vs individual reviews
  python3 review_batcher.py estimate --tasks-dir .hermes/state/tasks
"""

import argparse
import json
import sys
from pathlib import Path
from collections import defaultdict


def load_tasks(tasks_dir: str) -> list[dict]:
    """Load all completed task JSONs from tasks directory."""
    path = Path(tasks_dir)
    if not path.exists():
        return []
    tasks = []
    for f in sorted(path.glob("*.json")):
        if f.name.startswith("."):
            continue
        try:
            t = json.loads(f.read_text())
            t["_file"] = str(f)
            tasks.append(t)
        except (json.JSONDecodeError, OSError):
            continue
    return tasks


def extract_files(task: dict) -> set:
    """Extract file paths from task definition."""
    files = set()
    for field in ("files", "changed_files", "file_surface", "touches"):
        items = task.get(field, [])
        if isinstance(items, list):
            files.update(items)
        elif isinstance(items, str):
            files.add(items)
    evidence = task.get("evidence", {})
    if isinstance(evidence, dict):
        cf = evidence.get("changed_files", [])
        if isinstance(cf, list):
            files.update(cf)
    return files


def are_batch_eligible(tasks: list[dict]) -> tuple[bool, list[str]]:
    """Check if tasks can be batched into one review.
    
    Conditions:
    1. All tasks must be COMPLETE
    2. No file surface overlap
    3. No inter-dependencies (no task depends on another in the batch)
    4. At least 2 tasks
    """
    reasons = []
    
    if len(tasks) < 2:
        return False, ["Need at least 2 tasks for a batch"]
    
    statuses = {t.get("task_id", t.get("id", "?")): t.get("status", "") for t in tasks}
    incomplete = [tid for tid, s in statuses.items() if s not in ("complete", "done", "DONE")]
    if incomplete:
        reasons.append(f"Incomplete tasks: {incomplete}")
    
    # Check file overlap
    file_sets = {t.get("task_id", t.get("id", "?")): extract_files(t) for t in tasks}
    task_ids = list(file_sets.keys())
    for i in range(len(task_ids)):
        for j in range(i + 1, len(task_ids)):
            overlap = file_sets[task_ids[i]] & file_sets[task_ids[j]]
            if overlap:
                reasons.append(f"File overlap: {task_ids[i]} ∩ {task_ids[j]} = {sorted(overlap)}")
    
    # Check inter-dependencies
    all_ids = set(task_ids)
    for t in tasks:
        deps = set(t.get("depends_on", []))
        inter_deps = deps & all_ids
        if inter_deps:
            reasons.append(f"{t.get('task_id', '?')} depends on batch member(s): {inter_deps}")
    
    return len(reasons) == 0, reasons


def create_batch_packet(tasks: list[dict], output_dir: str) -> dict:
    """Create a batched review packet."""
    batch_id = f"batch-{tasks[0].get('task_id', 'T0')}-to-{tasks[-1].get('task_id', 'TN')}"
    task_ids = [t.get("task_id", t.get("id", "?")) for t in tasks]
    all_files = sorted(set().union(*(extract_files(t) for t in tasks)))
    
    packet = {
        "batch_id": batch_id,
        "type": "batched_review",
        "task_count": len(tasks),
        "task_ids": task_ids,
        "all_files": all_files,
        "acceptance_criteria": _collect_acceptance(tasks),
        "tasks": [
            {
                "task_id": t.get("task_id", t.get("id", "?")),
                "status": t.get("status", "?"),
                "files": sorted(extract_files(t)),
                "evidence": t.get("evidence", {}),
                "tdd": t.get("tdd", {}),
                "token_usage": t.get("token_usage", {}),
            }
            for t in tasks
        ],
        "batch_rationale": f"Tasks have DISJOINT file surfaces and NO inter-dependencies — safe for single-reviewer batch.",
    }
    
    # Write packet
    output_path = Path(output_dir) / f"{batch_id}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(packet, indent=2))
    
    return {"packet_path": str(output_path), "batch_id": batch_id, "task_count": len(tasks)}


def _collect_acceptance(tasks: list[dict]) -> list[str]:
    """Collect acceptance criteria from all tasks."""
    ac = []
    for t in tasks:
        a = t.get("acceptance") or t.get("done_definition") or t.get("objective", "")
        if a:
            ac.append(f"[{t.get('task_id', '?')}] {a}")
    return ac


def estimate_savings(tasks: list[dict]) -> dict:
    """Estimate token savings from batching vs individual reviews."""
    if not tasks:
        return {
            "total_tasks": 0,
            "eligible_batches": 0,
            "eligible_task_count": 0,
            "individual_est_tokens": 0,
            "batched_est_tokens": 0,
            "savings_tokens": 0,
            "savings_pct": 0,
        }

    total_tasks = len(tasks)
    if total_tasks < 2:
        return {
            "total_tasks": total_tasks,
            "eligible_batches": 0,
            "eligible_task_count": 0,
            "individual_est_tokens": 0,
            "batched_est_tokens": 0,
            "savings_tokens": 0,
            "savings_pct": 0,
        }
    
    # Individual reviews: each task gets its own ~8K token review
    individual_tokens = total_tasks * 8000
    
    # Find eligible batches
    eligible, _ = find_batches(tasks)
    batched_count = sum(len(b) for b in eligible)
    solo_count = total_tasks - batched_count
    
    # Batched: one ~8K review covers N tasks, + ~2K per extra task
    batched_tokens = len(eligible) * 8000 + (batched_count - len(eligible)) * 2000
    solo_tokens = solo_count * 8000
    total_batched = batched_tokens + solo_tokens
    
    savings = individual_tokens - total_batched
    savings_pct = round(savings / individual_tokens * 100, 1) if individual_tokens > 0 else 0
    
    return {
        "total_tasks": total_tasks,
        "eligible_batches": len(eligible),
        "eligible_task_count": batched_count,
        "individual_est_tokens": individual_tokens,
        "batched_est_tokens": total_batched,
        "savings_tokens": savings,
        "savings_pct": savings_pct,
    }


def find_batches(tasks: list[dict]) -> tuple[list[list[dict]], list[dict]]:
    """Find maximal batches of eligible tasks. Returns (batches, solo_tasks)."""
    if not tasks:
        return [], []
    completed = [t for t in tasks if t.get("status") in ("complete", "done", "DONE")]
    
    # Greedy grouping: sort by file count, then pack non-overlapping
    remaining = sorted(completed, key=lambda t: len(extract_files(t)))
    batches = []
    solo = []
    
    while len(remaining) >= 2:
        seed = remaining[0]
        batch = [seed]
        batch_files = extract_files(seed)
        new_remaining = []
        
        for t in remaining[1:]:
            if extract_files(t).isdisjoint(batch_files) and not _has_inter_deps(batch + [t]):
                batch.append(t)
                batch_files.update(extract_files(t))
            else:
                new_remaining.append(t)
        
        if len(batch) >= 2:
            batches.append(batch)
        else:
            solo.append(batch[0])
        remaining = new_remaining
    
    solo.extend(remaining)
    return batches, solo


def plan_review(tasks: list[dict]) -> dict:
    """Return the default review plan: batch every eligible disjoint group."""
    batches, solo = find_batches(tasks)
    return {
        "verdict": "PASS",
        "mode": "batch_preferred",
        "batches": [[t.get("task_id", t.get("id", "?")) for t in group] for group in batches],
        "solo_tasks": [t.get("task_id", t.get("id", "?")) for t in solo],
        "reason": "batch eligible disjoint completed tasks; retain solo review for unsafe or incomplete tasks",
    }


def _has_inter_deps(tasks: list[dict]) -> bool:
    """Check if any task in the list depends on another."""
    ids = {t.get("task_id", t.get("id", "?")) for t in tasks}
    for t in tasks:
        deps = set(t.get("depends_on", []))
        if deps & ids:
            return True
    return False


# ─── CLI ──────────────────────────────────────────────────────────────────────

def cmd_check(args):
    """Check batch eligibility."""
    tasks = load_tasks(args.tasks_dir)
    if not tasks:
        print("No task files found.")
        return 0
    
    batches, solo = find_batches(tasks)
    
    if args.json:
        print(json.dumps({
            "total_tasks": len(tasks),
            "eligible_batches": len(batches),
            "eligible_task_count": sum(len(b) for b in batches),
            "solo_task_count": len(solo),
            "batches": [[t.get("task_id", "?") for t in b] for b in batches],
            "solo": [t.get("task_id", "?") for t in solo],
        }, indent=2))
    else:
        print(f"\nReview Batching Report")
        print(f"=====================")
        print(f"Total tasks: {len(tasks)}")
        print(f"Eligible batches: {len(batches)}")
        print(f"Tasks in batches: {sum(len(b) for b in batches)}")
        print(f"Solo tasks: {len(solo)}")
        if batches:
            print(f"\nBatches:")
            for i, b in enumerate(batches):
                ids = [t.get("task_id", "?") for t in b]
                files = sorted(set().union(*(extract_files(t) for t in b)))
                print(f"  Batch {i+1}: {', '.join(ids)} — {len(files)} unique files")
        if solo:
            print(f"\nSolo: {', '.join(t.get('task_id', '?') for t in solo)}")
    
    return 0


def cmd_batch(args):
    """Create batched review packets."""
    tasks = load_tasks(args.tasks_dir)
    if not tasks:
        print("No task files found.")
        return 1
    
    batches, solo = find_batches(tasks)
    if not batches:
        print("No eligible batches found.")
        return 0
    
    if args.dry_run:
        print(f"Would create {len(batches)} batch review packets:")
        for b in batches:
            ids = [t.get("task_id", "?") for t in b]
            print(f"  {', '.join(ids)}")
        return 0
    
    created = []
    for b in batches:
        result = create_batch_packet(b, args.output)
        created.append(result)
        print(f"Created: {result['batch_id']} ({result['task_count']} tasks)")
    
    if args.json:
        print(json.dumps({"batches_created": len(created), "packets": created}, indent=2))
    
    return 0


def cmd_estimate(args):
    """Estimate savings from batching."""
    tasks = load_tasks(args.tasks_dir)
    result = estimate_savings(tasks)
    
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"\nReview Batching Savings Estimate")
        print(f"================================")
        print(f"Total tasks: {result['total_tasks']}")
        print(f"Eligible batches: {result['eligible_batches']}")
        print(f"Individual review cost:  {result['individual_est_tokens']:,} tokens")
        print(f"Batched review cost:     {result['batched_est_tokens']:,} tokens")
        print(f"Estimated savings:       {result['savings_tokens']:,} tokens ({result['savings_pct']}%)")
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="Review Batcher — batch eligible tasks for review")
    sub = parser.add_subparsers(dest="cmd", required=True)
    
    p_check = sub.add_parser("check", help="Check batch eligibility")
    p_check.add_argument("--tasks-dir", default=".hermes/state/tasks")
    p_check.add_argument("--json", action="store_true")
    
    p_batch = sub.add_parser("batch", help="Create batched review packets")
    p_batch.add_argument("--tasks-dir", default=".hermes/state/tasks")
    p_batch.add_argument("--output", "-o", default=".hermes/state/reviews")
    p_batch.add_argument("--dry-run", action="store_true")
    p_batch.add_argument("--json", action="store_true")
    
    p_est = sub.add_parser("estimate", help="Estimate batch savings")
    p_est.add_argument("--tasks-dir", default=".hermes/state/tasks")
    p_est.add_argument("--json", action="store_true")
    
    args = parser.parse_args()
    return {"check": cmd_check, "batch": cmd_batch, "estimate": cmd_estimate}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main() or 0)
