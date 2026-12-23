#!/usr/bin/env python3
"""Graceful Degradation Manager for multi-agent execution.

When subagents fail (timeout/error/stall), instead of blocking the entire phase:
  1. Accept partial completion from successful subagents
  2. Diagnose failed subagent's root cause
  3. Decide: retry with smaller scope, split into sub-tasks, or escalate to human
  4. Track partial plan completion — mark which acceptance criteria are satisfied
  5. Allow dependent tasks that don't need the failed task to proceed

Degradation strategies (ordered by severity):
  RETRY_SAME      — retry with identical scope (transient error)
  RETRY_REDUCED   — retry with narrowed scope, defer remainder to new task
  SPLIT           — split failed task into 2-3 micro-tasks, redispatch individually
  SKIP_NONBLOCKING — skip this task, allow non-dependent tasks to proceed
  ESCALATE        — stop phase, require human intervention

Usage:
  # Evaluate a failed task and recommend a strategy
  python3 graceful_degradation.py evaluate \
      --task-id T3 \
      --failure-class timeout \
      --plan-file .hermes/state/plan.json \
      --state-dir .hermes/state
  
  # Apply a degradation strategy (split failed task, adjust plan)
  python3 graceful_degradation.py apply \
      --task-id T3 \
      --strategy SPLIT \
      --plan-file .hermes/state/plan.json \
      --state-dir .hermes/state
  
  # Check if phase can proceed with partial completion
  python3 graceful_degradation.py can-proceed \
      --plan-file .hermes/state/plan.json \
      --state-dir .hermes/state
  
  # Generate a degraded plan (new plan.json with adjustments)
  python3 graceful_degradation.py generate-plan \
      --plan-file .hermes/state/plan.json \
      --state-dir .hermes/state \
      --output .hermes/state/degraded_plan.json
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


STRATEGIES = ["RETRY_SAME", "RETRY_REDUCED", "SPLIT", "SKIP_NONBLOCKING", "ESCALATE"]
FAILURE_CLASSES = ["timeout", "stall", "env_error", "logic_error", "ambiguous_acceptance"]


def parse_plan(plan_file: Path) -> dict:
    if not plan_file.exists():
        return {"tasks": [], "meta": {}}
    return json.loads(plan_file.read_text())


def read_task_result(state_dir: Path, task_id: str) -> Optional[dict]:
    result_path = state_dir / "tasks" / f"{task_id}.json"
    if result_path.exists():
        return json.loads(result_path.read_text())
    return None


def read_retry_state(state_dir: Path, task_id: str) -> Optional[dict]:
    retry_path = state_dir / "tasks" / f"{task_id}_retry.json"
    if retry_path.exists():
        return json.loads(retry_path.read_text())
    return None


def read_bus_events(state_dir: Path, task_id: str) -> list[dict]:
    bus_path = state_dir / "bus" / f"{task_id}.jsonl"
    if not bus_path.exists():
        return []
    events = []
    try:
        for line in bus_path.read_text().splitlines():
            line = line.strip()
            if line:
                events.append(json.loads(line))
    except (json.JSONDecodeError, OSError):
        pass
    return events


def get_task_status(state_dir: Path, task_id: str) -> str:
    """Determine current task status from all available sources."""
    # Check bus first (most real-time)
    events = read_bus_events(state_dir, task_id)
    if events:
        last_evt = events[-1].get("event", "")
        if last_evt == "task.complete":
            return "complete"
        if last_evt == "task.failed":
            return "failed"
    
    # Check result file
    result = read_task_result(state_dir, task_id)
    if result:
        return result.get("status", "unknown")
    
    # Check retry state
    retry = read_retry_state(state_dir, task_id)
    if retry:
        last_attempt = retry.get("failures", [{}])[-1]
        if last_attempt.get("failure_class"):
            return f"failed:{last_attempt['failure_class']}"
    
    # Check if there are any bus events at all
    if events:
        return "in_progress"
    
    return "not_started"


def evaluate_failure(task_id: str, failure_class: str, plan: dict, state_dir: Path) -> dict:
    """Evaluate a failed task and recommend a degradation strategy."""
    tasks = plan.get("tasks", [])
    task = next((t for t in tasks if t.get("id") == task_id), None)
    
    if not task:
        return {"strategy": "ESCALATE", "reason": f"Task '{task_id}' not found in plan"}
    
    retry = read_retry_state(state_dir, task_id)
    attempts = len(retry.get("failures", [])) if retry else 0
    
    # Check how many other tasks depend on this one
    dependents = [t["id"] for t in tasks if task_id in t.get("depends_on", [])]
    is_blocking = len(dependents) > 0
    
    # Check if there's partial output worth keeping
    result = read_task_result(state_dir, task_id)
    has_partial = result is not None and result.get("evidence", {}).get("changed_files")
    
    # Strategy selection matrix
    if failure_class == "env_error":
        # Environment issue — retry same after environment repair
        if attempts < 2:
            return {
                "strategy": "RETRY_SAME",
                "reason": "Environment error — retry with same scope after repair",
                "repair_needed": True,
                "confidence": "high",
            }
        else:
            return {
                "strategy": "ESCALATE",
                "reason": f"Persistent environment error after {attempts} attempts",
            }
    
    elif failure_class == "ambiguous_acceptance":
        # Clarify goal text, retry same
        return {
            "strategy": "RETRY_SAME",
            "reason": "Ambiguous acceptance criteria — clarify goal and retry",
            "clarify_needed": True,
            "confidence": "high",
        }
    
    elif failure_class == "timeout":
        if attempts == 0:
            return {
                "strategy": "RETRY_SAME",
                "reason": "First timeout — retry with 2× longer deadline",
                "deadline_multiplier": 2.0,
                "confidence": "medium",
            }
        elif attempts == 1:
            if has_partial:
                return {
                    "strategy": "RETRY_REDUCED",
                    "reason": "Second timeout with partial output — narrow scope to remaining work",
                    "confidence": "medium",
                }
            elif not is_blocking:
                return {
                    "strategy": "SKIP_NONBLOCKING",
                    "reason": f"No tasks depend on '{task_id}' — skip and proceed",
                    "confidence": "high",
                }
            else:
                return {
                    "strategy": "SPLIT",
                    "reason": f"Second timeout, {len(dependents)} dependents — split into micro-tasks",
                    "dependent_tasks": dependents,
                    "confidence": "medium",
                }
        else:
            if not is_blocking:
                return {
                    "strategy": "SKIP_NONBLOCKING",
                    "reason": f"Exhausted retries, no dependents — skip",
                    "confidence": "high",
                }
            else:
                return {
                    "strategy": "ESCALATE",
                    "reason": f"Exhausted {attempts} retries with {len(dependents)} dependents blocked",
                    "dependent_tasks": dependents,
                }
    
    elif failure_class == "stall":
        if attempts <= 1:
            return {
                "strategy": "RETRY_SAME",
                "reason": "Stall detected — restart with same scope (likely transient)",
                "confidence": "medium",
            }
        elif has_partial:
            return {
                "strategy": "RETRY_REDUCED",
                "reason": "Repeated stall with partial output — resume from last checkpoint",
                "confidence": "medium",
            }
        else:
            return {
                "strategy": "SPLIT",
                "reason": "Repeated stall with no output — split into smaller units",
                "confidence": "low",
            }
    
    elif failure_class == "logic_error":
        # Wrong approach entirely
        return {
            "strategy": "SPLIT",
            "reason": "Logic error — wrong approach. Split into explore-then-implement tasks",
            "split_pattern": "explore_first",
            "confidence": "medium",
        }
    
    # Default: escalate
    return {
        "strategy": "ESCALATE",
        "reason": f"Unhandled failure class '{failure_class}' after {attempts} attempts",
    }


def apply_strategy(task_id: str, strategy: str, plan: dict, state_dir: Path) -> dict:
    """Apply a degradation strategy and produce an adjusted plan."""
    tasks = plan.get("tasks", [])
    task = next((t for t in tasks if t.get("id") == task_id), None)
    
    if not task:
        return {"error": f"Task '{task_id}' not found"}
    
    actions = []
    new_tasks = []
    removed_tasks = []
    
    if strategy == "RETRY_SAME":
        actions.append({
            "action": "retry",
            "task_id": task_id,
            "scope": "same",
            "note": "Retry with identical scope"
        })
    
    elif strategy == "RETRY_REDUCED":
        # Narrow the scope — keep core objective, defer edge cases
        reduced_task = dict(task)
        reduced_task["id"] = f"{task_id}r"
        reduced_task["objective"] = f"[REDUCED] {task.get('objective', '')}"
        reduced_task["depends_on"] = task.get("depends_on", []).copy()
        
        # Create a deferred task for the remainder
        deferred_task = {
            "id": f"{task_id}d",
            "name": f"{task.get('name', '')} (deferred)",
            "objective": f"[DEFERRED from {task_id}] Remaining scope",
            "depends_on": [f"{task_id}r"],
            "parallel_eligible": False,
            "files": task.get("files", []),
            "toolsets": task.get("toolsets", ["terminal", "file"]),
            "acceptance": task.get("acceptance", ""),
            "tdd_status": task.get("tdd_status", "required"),
            "from_degraded": task_id,
        }
        
        removed_tasks.append(task_id)
        new_tasks.append(reduced_task)
        new_tasks.append(deferred_task)
        
        actions.append({
            "action": "retry_reduced",
            "task_id": task_id,
            "reduced": f"{task_id}r",
            "deferred": f"{task_id}d",
            "note": "Split into reduced retry + deferred remainder"
        })
    
    elif strategy == "SPLIT":
        # Split into 2-3 micro-tasks based on original scope
        objective = task.get("objective", task.get("name", ""))
        files = task.get("files", [])
        
        # Heuristic split: split files into groups, or split objective into phases
        if len(files) >= 2:
            # Split by file groups
            mid = len(files) // 2
            for i, file_group in enumerate([files[:mid], files[mid:]]):
                micro_task = {
                    "id": f"{task_id}_m{i+1}",
                    "name": f"{task.get('name', '')} (part {i+1}/{2})",
                    "objective": f"[SPLIT from {task_id}] {objective} — files: {file_group}",
                    "depends_on": task.get("depends_on", []).copy(),
                    "parallel_eligible": True,  # Micro-tasks can run in parallel
                    "files": file_group,
                    "toolsets": task.get("toolsets", ["terminal", "file"]),
                    "acceptance": task.get("acceptance", ""),
                    "tdd_status": task.get("tdd_status", "required"),
                    "from_degraded": task_id,
                }
                new_tasks.append(micro_task)
        else:
            # Split by objective phases: explore → implement
            micro_tasks = [
                {
                    "id": f"{task_id}_m1",
                    "name": f"{task.get('name', '')} (explore)",
                    "objective": f"[SPLIT from {task_id}] Explore and design approach for: {objective}",
                    "depends_on": task.get("depends_on", []).copy(),
                    "parallel_eligible": False,
                    "files": [],
                    "toolsets": task.get("toolsets", ["terminal", "file"]),
                    "acceptance": "Clear implementation plan with file list and approach",
                    "tdd_status": "not_applicable",
                    "from_degraded": task_id,
                },
                {
                    "id": f"{task_id}_m2",
                    "name": f"{task.get('name', '')} (implement)",
                    "objective": f"[SPLIT from {task_id}] Implement: {objective}",
                    "depends_on": [f"{task_id}_m1"],
                    "parallel_eligible": False,
                    "files": files,
                    "toolsets": task.get("toolsets", ["terminal", "file"]),
                    "acceptance": task.get("acceptance", ""),
                    "tdd_status": task.get("tdd_status", "required"),
                    "from_degraded": task_id,
                },
            ]
            new_tasks.extend(micro_tasks)
        
        removed_tasks.append(task_id)
        actions.append({
            "action": "split",
            "task_id": task_id,
            "micro_tasks": [t["id"] for t in new_tasks],
            "note": f"Split into {len(new_tasks)} micro-tasks"
        })
    
    elif strategy == "SKIP_NONBLOCKING":
        removed_tasks.append(task_id)
        actions.append({
            "action": "skip",
            "task_id": task_id,
            "note": "Skipped — no dependent tasks blocked"
        })
    
    elif strategy == "ESCALATE":
        actions.append({
            "action": "escalate",
            "task_id": task_id,
            "note": "Escalated to human — cannot auto-resolve"
        })
    
    # Build adjusted plan
    adjusted_tasks = []
    for t in tasks:
        if t["id"] in removed_tasks:
            continue
        adjusted_tasks.append(t)
    adjusted_tasks.extend(new_tasks)
    
    return {
        "strategy": strategy,
        "task_id": task_id,
        "actions": actions,
        "removed_tasks": removed_tasks,
        "new_tasks": [t["id"] for t in new_tasks],
        "adjusted_plan": {
            "tasks": adjusted_tasks,
            "meta": {
                **plan.get("meta", {}),
                "degraded_from": task_id,
                "degraded_at": datetime.now(timezone.utc).isoformat(),
                "degraded_strategy": strategy,
            }
        }
    }


def check_can_proceed(plan: dict, state_dir: Path) -> dict:
    """Check if the current phase can proceed with partial completion."""
    tasks = plan.get("tasks", [])
    
    results = {}
    for t in tasks:
        tid = t["id"]
        results[tid] = get_task_status(state_dir, tid)
    
    complete = [tid for tid, s in results.items() if s == "complete"]
    failed = [tid for tid, s in results.items() if s.startswith("failed") or s == "failed"]
    in_progress = [tid for tid, s in results.items() if s == "in_progress"]
    not_started = [tid for tid, s in results.items() if s == "not_started"]
    
    # Check which not-yet-complete tasks block others
    blocked_dependents = defaultdict(list)
    for t in tasks:
        for dep in t.get("depends_on", []):
            if dep not in complete:
                blocked_dependents[dep].append(t["id"])
    
    # Determine if we can proceed
    blocking_failures = []
    nonblocking_failures = []
    
    for tid in failed:
        if tid in blocked_dependents:
            blocking_failures.append({
                "task_id": tid,
                "blocks": blocked_dependents[tid],
                "status": results[tid],
            })
        else:
            nonblocking_failures.append({
                "task_id": tid,
                "status": results[tid],
            })
    
    can_proceed = len(blocking_failures) == 0
    
    return {
        "can_proceed": can_proceed,
        "summary": {
            "total": len(tasks),
            "complete": len(complete),
            "failed": len(failed),
            "in_progress": len(in_progress),
            "not_started": len(not_started),
        },
        "complete_tasks": complete,
        "failed_tasks": failed,
        "blocking_failures": blocking_failures,
        "nonblocking_failures": nonblocking_failures,
        "blocked_dependents": {k: v for k, v in blocked_dependents.items()},
        "recommendation": (
            "PROCEED — all failures are non-blocking"
            if can_proceed and nonblocking_failures
            else "PROCEED — all tasks complete"
            if can_proceed
            else "BLOCKED — failures block dependent tasks. Evaluate each failed task."
        ),
    }


def cmd_evaluate(args):
    """Evaluate a failed task and recommend strategy."""
    plan = parse_plan(Path(args.plan_file))
    result = evaluate_failure(args.task_id, args.failure_class, plan, Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"\n[{args.task_id}] Failure: {args.failure_class}")
        print(f"  Strategy: {result['strategy']}")
        print(f"  Reason: {result['reason']}")
        print(f"  Confidence: {result.get('confidence', 'unknown')}")
        if result.get("repair_needed"):
            print(f"  ⚠️ Repair environment before retry")
        if result.get("dependent_tasks"):
            print(f"  Blocks: {result['dependent_tasks']}")
    return 0


def cmd_apply(args):
    """Apply a degradation strategy."""
    plan = parse_plan(Path(args.plan_file))
    result = apply_strategy(args.task_id, args.strategy, plan, Path(args.state_dir))
    
    if "error" in result:
        print(f"Error: {result['error']}", file=sys.stderr)
        return 1
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n[{args.task_id}] Strategy: {args.strategy}")
        for action in result["actions"]:
            print(f"  → {action['action']}: {action.get('note', '')}")
        if result["new_tasks"]:
            print(f"  New tasks: {result['new_tasks']}")
        if result["removed_tasks"]:
            print(f"  Removed: {result['removed_tasks']}")
    return 0


def cmd_can_proceed(args):
    """Check if phase can proceed with partial completion."""
    plan = parse_plan(Path(args.plan_file))
    result = check_can_proceed(plan, Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\nPhase Progress:")
        print(f"  Complete: {result['summary']['complete']}/{result['summary']['total']}")
        print(f"  Failed: {result['summary']['failed']} | In Progress: {result['summary']['in_progress']} | Not Started: {result['summary']['not_started']}")
        
        if result["blocking_failures"]:
            print(f"\n  🛑 BLOCKING FAILURES:")
            for bf in result["blocking_failures"]:
                print(f"    {bf['task_id']} ({bf['status']}) blocks: {bf['blocks']}")
        
        if result["nonblocking_failures"]:
            print(f"\n  ⚡ NON-BLOCKING FAILURES (can skip):")
            for nf in result["nonblocking_failures"]:
                print(f"    {nf['task_id']} ({nf['status']})")
        
        status = "✓ CAN PROCEED" if result["can_proceed"] else "✗ BLOCKED"
        print(f"\n  → {status}")
        print(f"  → {result['recommendation']}")
    
    return 0 if result["can_proceed"] else 1


def cmd_generate_plan(args):
    """Generate a degraded plan with adjustments for all failed tasks."""
    plan = parse_plan(Path(args.plan_file))
    state_dir = Path(args.state_dir)
    
    # Find all failed tasks
    all_failures = []
    for t in plan.get("tasks", []):
        status = get_task_status(state_dir, t["id"])
        if status.startswith("failed"):
            # Determine failure class from retry state
            retry = read_retry_state(state_dir, t["id"])
            failure_class = "timeout"
            if retry:
                failures = retry.get("failures", [])
                if failures:
                    failure_class = failures[-1].get("failure_class", "timeout")
            
            evaluation = evaluate_failure(t["id"], failure_class, plan, state_dir)
            all_failures.append((t["id"], evaluation))
    
    # Apply strategies
    adjusted_plan = dict(plan)
    all_actions = []
    
    for tid, evaluation in all_failures:
        strategy = evaluation["strategy"]
        result = apply_strategy(tid, strategy, adjusted_plan, state_dir)
        if "error" not in result:
            adjusted_plan = result["adjusted_plan"]
            all_actions.extend(result["actions"])
    
    # Save to output file
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(adjusted_plan, indent=2))
    
    if args.format == "json":
        print(json.dumps({
            "output": str(output_path),
            "actions": all_actions,
            "task_count": len(adjusted_plan["tasks"]),
        }, indent=2, default=str))
    else:
        print(f"\nDegraded plan written to: {output_path}")
        print(f"Tasks: {len(plan.get('tasks', []))} → {len(adjusted_plan['tasks'])} ({len(all_actions)} adjustments)")
        for action in all_actions:
            print(f"  [{action['task_id']}] {action['action']}: {action.get('note', '')}")
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="Graceful Degradation Manager for multi-agent execution")
    
    sub = parser.add_subparsers(dest="command")
    
    p_eval = sub.add_parser("evaluate", help="Evaluate failed task and recommend strategy")
    p_eval.add_argument("--task-id", required=True)
    p_eval.add_argument("--failure-class", required=True, choices=FAILURE_CLASSES)
    p_eval.add_argument("--plan-file", required=True)
    p_eval.add_argument("--state-dir", required=True)
    p_eval.add_argument("--format", choices=["json", "text"], default="text")
    
    p_apply = sub.add_parser("apply", help="Apply degradation strategy")
    p_apply.add_argument("--task-id", required=True)
    p_apply.add_argument("--strategy", required=True, choices=STRATEGIES)
    p_apply.add_argument("--plan-file", required=True)
    p_apply.add_argument("--state-dir", required=True)
    p_apply.add_argument("--format", choices=["json", "text"], default="text")
    
    p_proceed = sub.add_parser("can-proceed", help="Check if phase can proceed")
    p_proceed.add_argument("--plan-file", required=True)
    p_proceed.add_argument("--state-dir", required=True)
    p_proceed.add_argument("--format", choices=["json", "text"], default="text")
    
    p_gen = sub.add_parser("generate-plan", help="Generate degraded plan")
    p_gen.add_argument("--plan-file", required=True)
    p_gen.add_argument("--state-dir", required=True)
    p_gen.add_argument("--output", required=True, help="Output path for degraded plan")
    p_gen.add_argument("--format", choices=["json", "text"], default="text")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    commands = {
        "evaluate": cmd_evaluate,
        "apply": cmd_apply,
        "can-proceed": cmd_can_proceed,
        "generate-plan": cmd_generate_plan,
    }
    
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
