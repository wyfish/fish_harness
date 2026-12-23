#!/usr/bin/env python3
"""Dynamic Orchestration Engine — bidirectional communication, dynamic dependency
discovery, shared artifact cache, and adaptive task sizing.

Four subsystems:
  1. Bidirectional Channel: Coordinator can send instructions to subagents mid-task
     via an "inbox" JSONL file that the subagent polls.
  2. Dynamic Dependency Discovery: subagents can signal that they discovered a
     dependency on another task's output during execution.
  3. Shared Artifact Cache: published artifacts (API schemas, type definitions,
     interface contracts) that subagents can read to avoid re-implementing.
  4. Adaptive Task Sizing: analyzes historical completion data to recommend
     optimal task granularity for future plans.

Usage:
  # Send instruction to a running subagent
  python3 dynamic_orchestrator.py instruct --task-id T1 --instruction "Switch to POST /api/v2/users"
  
  # Subagent reads its inbox
  python3 dynamic_orchestrator.py check-inbox --task-id T1 --since 0
  
  # Publish an artifact for other subagents
  python3 dynamic_orchestrator.py publish --task-id T1 --name "UserSchema" --file src/models/user.py --type "api_schema"
  
  # List available shared artifacts
  python3 dynamic_orchestrator.py artifacts --state-dir .hermes/state
  
  # Discover a dependency during execution
  python3 dynamic_orchestrator.py depends-on --task-id T2 --needs-task T1 --reason "Need UserSchema from T1"
  
  # Analyze adaptive task sizing
  python3 dynamic_orchestrator.py size-analyze --state-dir .hermes/state
  
  # Recommend task granularity for a new plan
  python3 dynamic_orchestrator.py recommend-size --complexity medium --max-concurrent 3
"""

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional


DEFAULT_STATE_DIR = Path.home() / ".hermes" / "state"


# ── Bidirectional Communication ───────────────────────────────

def send_instruction(task_id: str, instruction: str, priority: str = "normal",
                     state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """Send a Coordinator→subagent instruction via the task's inbox."""
    inbox_path = state_dir / "inbox" / f"{task_id}.jsonl"
    inbox_path.parent.mkdir(parents=True, exist_ok=True)
    
    # Get next sequence
    seq = 0
    if inbox_path.exists():
        try:
            for line in inbox_path.read_text().splitlines():
                if line.strip():
                    evt = json.loads(line)
                    seq = max(seq, evt.get("seq", -1) + 1)
        except (json.JSONDecodeError, OSError):
            pass
    
    message = {
        "seq": seq,
        "ts": datetime.now(timezone.utc).isoformat(),
        "from": "coordinator",
        "priority": priority,
        "instruction": instruction,
        "acknowledged": False,
    }
    
    with open(inbox_path, "a") as f:
        f.write(json.dumps(message) + "\n")
    
    return message


def read_inbox(task_id: str, since_seq: int = 0, state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """Subagent reads its inbox for new Coordinator instructions."""
    inbox_path = state_dir / "inbox" / f"{task_id}.jsonl"
    
    messages = []
    if inbox_path.exists():
        try:
            for line in inbox_path.read_text().splitlines():
                if line.strip():
                    msg = json.loads(line)
                    if msg.get("seq", -1) >= since_seq:
                        messages.append(msg)
        except (json.JSONDecodeError, OSError):
            pass
    
    unread = [m for m in messages if not m.get("acknowledged")]
    
    return {
        "task_id": task_id,
        "total_messages": len(messages),
        "unread": len(unread),
        "messages": messages,
        "latest_seq": messages[-1]["seq"] if messages else -1,
    }


# ── Dynamic Dependency Discovery ──────────────────────────────

def declare_dependency(task_id: str, needs_task: str, reason: str,
                       contract: Optional[dict] = None,
                       state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """A subagent signals that it depends on another task's output."""
    deps_path = state_dir / "dynamic_deps.json"
    
    deps = {}
    if deps_path.exists():
        try:
            deps = json.loads(deps_path.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    
    entry = {
        "discovered_at": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "needs_task": needs_task,
        "reason": reason,
        "resolved": False,
    }
    
    if contract:
        entry["contract"] = contract
    
    if task_id not in deps:
        deps[task_id] = []
    deps[task_id].append(entry)
    
    deps_path.write_text(json.dumps(deps, indent=2))
    
    return entry


def check_dynamic_deps(state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """Check for dynamically discovered dependencies."""
    deps_path = state_dir / "dynamic_deps.json"
    
    if not deps_path.exists():
        return {"dynamic_deps": {}, "conflicts": [], "recommendation": "No dynamic dependencies discovered"}
    
    try:
        deps = json.loads(deps_path.read_text())
    except (json.JSONDecodeError, OSError):
        return {"dynamic_deps": {}, "conflicts": [], "recommendation": "Error reading dynamic deps"}
    
    # Check for circular dependencies
    conflicts = []
    for tid, dep_list in deps.items():
        for dep in dep_list:
            needed = dep["needs_task"]
            # Check if needed task also depends on this task
            if needed in deps:
                for reverse_dep in deps[needed]:
                    if reverse_dep["needs_task"] == tid:
                        conflicts.append({
                            "type": "circular_dependency",
                            "tasks": [tid, needed],
                            "detail": f"Circular: {tid} needs {needed}, but {needed} also needs {tid}",
                        })
    
    unresolved = []
    for tid, dep_list in deps.items():
        for dep in dep_list:
            if not dep.get("resolved"):
                unresolved.append({
                    "task_id": tid,
                    "needs_task": dep["needs_task"],
                    "reason": dep.get("reason", ""),
                })
    
    return {
        "dynamic_deps": deps,
        "conflicts": conflicts,
        "unresolved": unresolved,
        "total_dynamic_deps": sum(len(v) for v in deps.values()),
        "recommendation": (
            f"Resolve {len(conflicts)} circular conflicts before continuing"
            if conflicts
            else f"{len(unresolved)} unresolved deps — inject needed task outputs"
            if unresolved
            else "All dynamic dependencies resolved"
        ),
    }


# ── Shared Artifact Cache ────────────────────────────────────

def publish_artifact(task_id: str, name: str, file_path: str, artifact_type: str,
                     content: Optional[str] = None,
                     state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """Publish a shared artifact for other subagents to consume."""
    artifacts_path = state_dir / "shared_artifacts.json"
    
    artifacts = {}
    if artifacts_path.exists():
        try:
            artifacts = json.loads(artifacts_path.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    
    key = f"{task_id}:{name}"
    entry = {
        "published_at": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "name": name,
        "file": file_path,
        "type": artifact_type,
        "version": len(artifacts.get(key, [])) + 1,
    }
    
    if content:
        entry["content_sample"] = content[:500]
    
    if key not in artifacts:
        artifacts[key] = []
    artifacts[key].append(entry)
    
    artifacts_path.write_text(json.dumps(artifacts, indent=2))
    
    return entry


def list_artifacts(state_dir: Path = DEFAULT_STATE_DIR, artifact_type: str = None) -> dict:
    """List available shared artifacts."""
    artifacts_path = state_dir / "shared_artifacts.json"
    
    if not artifacts_path.exists():
        return {"artifacts": [], "by_type": {}, "total": 0}
    
    try:
        artifacts = json.loads(artifacts_path.read_text())
    except (json.JSONDecodeError, OSError):
        return {"artifacts": [], "by_type": {}, "total": 0}
    
    all_entries = []
    by_type = defaultdict(list)
    
    for key, versions in artifacts.items():
        latest = versions[-1] if versions else None
        if latest:
            if artifact_type and latest.get("type") != artifact_type:
                continue
            all_entries.append(latest)
            by_type[latest.get("type", "unknown")].append(latest)
    
    return {
        "artifacts": sorted(all_entries, key=lambda a: a.get("published_at", "")),
        "by_type": {k: len(v) for k, v in by_type.items()},
        "total": len(all_entries),
    }


# ── Adaptive Task Sizing ──────────────────────────────────────

def analyze_completion_data(state_dir: Path = DEFAULT_STATE_DIR) -> dict:
    """Analyze historical task completion data to recommend optimal sizes."""
    tasks_dir = state_dir / "tasks"
    
    if not tasks_dir.exists():
        return {"recommendation": "No historical data available"}
    
    completions = []
    for result_file in tasks_dir.glob("[!_.]*.json"):
        if "_progress" in result_file.name or "_retry" in result_file.name:
            continue
        try:
            result = json.loads(result_file.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        
        if result.get("status") != "complete":
            continue
        
        changed_files = result.get("evidence", {}).get("changed_files", [])
        tests = result.get("evidence", {}).get("tests_passed", 0)
        
        # Estimate task size from changed files
        completions.append({
            "task_id": result.get("task_id", result_file.stem),
            "files_changed": len(changed_files),
            "tests_passed": tests,
        })
    
    if not completions:
        return {"recommendation": "No completed tasks to analyze"}
    
    file_counts = [c["files_changed"] for c in completions]
    test_counts = [c["tests_passed"] for c in completions]
    
    avg_files = sum(file_counts) / len(file_counts)
    avg_tests = sum(test_counts) / len(test_counts) if test_counts else 0
    
    # Optimal range: tasks that are neither too small (overhead dominates) nor too large (fail more)
    too_small = [c for c in completions if c["files_changed"] <= 1]
    too_large = [c for c in completions if c["files_changed"] >= 8]
    optimal = [c for c in completions if 2 <= c["files_changed"] <= 7]
    
    # Check retry data for correlation
    retries = []
    for retry_file in tasks_dir.glob("*_retry.json"):
        task_id = retry_file.stem.replace("_retry", "")
        try:
            retry_data = json.loads(retry_file.read_text())
            retries.append({
                "task_id": task_id,
                "attempts": len(retry_data.get("failures", [])) + 1,
            })
        except (json.JSONDecodeError, OSError):
            pass
    
    return {
        "tasks_analyzed": len(completions),
        "avg_files_per_task": round(avg_files, 1),
        "avg_tests_per_task": round(avg_tests, 1),
        "distribution": {
            "too_small (≤1 file)": len(too_small),
            "optimal (2-7 files)": len(optimal),
            "too_large (≥8 files)": len(too_large),
        },
        "too_small_pct": round(len(too_small) / len(completions) * 100, 1) if completions else 0,
        "too_large_pct": round(len(too_large) / len(completions) * 100, 1) if completions else 0,
        "retried_tasks": len(retries),
        "recommendation": _size_recommendation(avg_files, len(too_small), len(too_large)),
    }


def _size_recommendation(avg_files: float, too_small: int, too_large: int) -> str:
    if too_large > too_small:
        return f"Tasks tend to be too large (avg {avg_files:.1f} files). Split into 2-5 file chunks."
    elif too_small > too_large:
        return f"Tasks tend to be too small (avg {avg_files:.1f} files). Merge related micro-tasks to reduce overhead."
    else:
        return f"Task sizing looks healthy (avg {avg_files:.1f} files). Maintain current granularity."


def recommend_size(complexity: str = "medium", max_concurrent: int = 3) -> dict:
    """Recommend task granularity for a new plan based on complexity."""
    size_ranges = {
        "low":     {"files_per_task": (1, 2), "tests_per_task": (2, 5),  "tasks_total": (1, 2)},
        "medium":  {"files_per_task": (2, 5), "tests_per_task": (5, 12), "tasks_total": (2, 4)},
        "high":    {"files_per_task": (3, 7), "tests_per_task": (8, 20), "tasks_total": (3, 6)},
        "critical": {"files_per_task": (1, 3), "tests_per_task": (10, 25), "tasks_total": (1, 2)},
    }
    
    r = size_ranges.get(complexity, size_ranges["medium"])
    
    return {
        "complexity": complexity,
        "recommended_files_per_task": f"{r['files_per_task'][0]}-{r['files_per_task'][1]}",
        "recommended_tests_per_task": f"{r['tests_per_task'][0]}-{r['tests_per_task'][1]}",
        "recommended_total_tasks": f"{r['tasks_total'][0]}-{r['tasks_total'][1]}",
        "max_concurrent": max_concurrent,
        "phases_needed": max(1, (r['tasks_total'][1] + max_concurrent - 1) // max_concurrent),
        "note": (
            "Critical: prioritize correctness over parallelism — single file, exhaustive testing"
            if complexity == "critical"
            else "High complexity: design-before-implement, allow sequential dependencies"
            if complexity == "high"
            else "Medium: standard decomposition, 2-4 parallel-eligible tasks"
            if complexity == "medium"
            else "Low: ultra-small tasks, fast-path eligible, minimal overhead"
        ),
    }


# ── CLI Commands ──────────────────────────────────────────────

def cmd_instruct(args):
    result = send_instruction(args.task_id, args.instruction, 
                              priority=args.priority,
                              state_dir=Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"→ [{args.task_id}] Instruction sent (seq={result['seq']}, priority={args.priority})")
        print(f"  {args.instruction[:100]}")
    return 0


def cmd_check_inbox(args):
    result = read_inbox(args.task_id, since_seq=args.since, state_dir=Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n[{args.task_id}] Inbox: {result['unread']} unread / {result['total_messages']} total")
        for msg in result["messages"]:
            ack = "✓" if msg.get("acknowledged") else "○"
            print(f"  {ack} seq={msg['seq']} [{msg.get('priority','normal')}] {msg.get('instruction','')[:80]}")
    return 0


def cmd_depends_on(args):
    contract = None
    if args.contract:
        try:
            contract = json.loads(args.contract)
        except json.JSONDecodeError:
            pass
    
    result = declare_dependency(args.task_id, args.needs_task, args.reason,
                                contract=contract, state_dir=Path(args.state_dir))
    
    print(f"✓ [{args.task_id}] depends on [{args.needs_task}]: {args.reason[:80]}")
    return 0


def cmd_publish(args):
    result = publish_artifact(args.task_id, args.name, args.file, args.type,
                              content=args.content, state_dir=Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"✓ Published: {args.name} ({args.type}) v{result['version']} — {args.file}")
    return 0


def cmd_artifacts(args):
    result = list_artifacts(Path(args.state_dir), artifact_type=args.type)
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\nShared Artifacts ({result['total']} total)")
        if result["by_type"]:
            print(f"  By type: {dict(result['by_type'])}")
        for a in result["artifacts"]:
            print(f"  [{a.get('type','?')}] {a.get('name','?')} — {a.get('task_id')} ({a.get('file','?')})")
        if not result["artifacts"]:
            print("  (no artifacts published yet)")
    return 0


def cmd_size_analyze(args):
    result = analyze_completion_data(Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\nTask Size Analysis ({result.get('tasks_analyzed', 0)} tasks)")
        if result.get("tasks_analyzed", 0) > 0:
            print(f"  Avg files/task: {result.get('avg_files_per_task', '?')}")
            print(f"  Distribution: {result.get('distribution', {})}")
            print(f"  → {result.get('recommendation', '')}")
        else:
            print(f"  {result.get('recommendation', 'No data')}")
    return 0


def cmd_recommend_size(args):
    result = recommend_size(args.complexity, args.max_concurrent)
    
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"\nTask Size Recommendation ({args.complexity} complexity)")
        print(f"  Files per task: {result['recommended_files_per_task']}")
        print(f"  Tests per task: {result['recommended_tests_per_task']}")
        print(f"  Total tasks: {result['recommended_total_tasks']}")
        print(f"  Phases: {result['phases_needed']} (max {args.max_concurrent} concurrent)")
        print(f"  → {result['note']}")
    return 0


def cmd_check_deps(args):
    result = check_dynamic_deps(Path(args.state_dir))

    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\nDynamic Dependencies: {result['total_dynamic_deps']} total")
        if result["unresolved"]:
            print(f"  Unresolved ({len(result['unresolved'])}):")
            for u in result["unresolved"]:
                print(f"    {u['task_id']} → needs {u['needs_task']}: {u['reason'][:60]}")
        if result["conflicts"]:
            print(f"  ⚠️ Conflicts ({len(result['conflicts'])}):")
            for c in result["conflicts"]:
                print(f"    [{c['type']}] {c['detail']}")
        print(f"  → {result['recommendation']}")
    return 0


# ── P1-6: Dynamic Parallelism Adjustment ──────────────────────

def adjust_parallelism(state_dir: Path, current_max: int,
                       completion_times: list[float] | None = None,
                       target_utilization: float = 0.7) -> dict:
    """Dynamically adjust max_concurrent based on actual subagent completion speed.

    Uses a simple moving average of completion times to recommend increasing
    or decreasing parallelism. Conservative: never drops below 1 or exceeds
    current_max × 1.5.
    """
    if not completion_times or len(completion_times) < 2:
        return {
            "adjusted_max": current_max,
            "adjustment": "hold",
            "reason": "Not enough completion data (need ≥ 2 completions)",
            "avg_time_sec": None,
            "stalled_count": 0,
            "blocked_count": 0,
            "previous_max": current_max,
        }

    avg_time = sum(completion_times) / len(completion_times)

    # Read bus events to check for contention signals
    bus_dir = state_dir / "bus"
    stalled_count = 0
    blocked_count = 0
    if bus_dir.exists():
        for bus_file in bus_dir.glob("*.jsonl"):
            try:
                events_text = bus_file.read_text()
                if "task.stalled" in events_text:
                    stalled_count += 1
                if "task.blocker" in events_text:
                    blocked_count += 1
            except OSError:
                pass

    # Heuristic adjustment
    adjustment = "hold"
    adjusted = current_max
    reason = "No adjustment needed"

    if stalled_count > 0 or blocked_count > 0:
        # Reduce: contention signals detected
        adjusted = max(1, current_max - 1)
        adjustment = "reduce"
        reason = f"{stalled_count} stalled + {blocked_count} blocked tasks — reducing parallelism"
    elif avg_time < 30:
        # Fast completions — try increasing
        adjusted = min(int(current_max * 1.5), current_max + 2)
        adjustment = "increase"
        reason = f"Fast completions (avg {avg_time:.0f}s) — room to increase parallelism"
    elif avg_time > 300:
        adjusted = max(1, current_max - 1)
        adjustment = "reduce"
        reason = f"Slow completions (avg {avg_time:.0f}s) — tasks may be too large"

    return {
        "adjusted_max": adjusted,
        "adjustment": adjustment,
        "reason": reason,
        "avg_time_sec": round(avg_time, 1),
        "stalled_count": stalled_count,
        "blocked_count": blocked_count,
        "previous_max": current_max,
    }


def cmd_adjust_parallelism(args):
    # Read completion times from state
    tasks_dir = Path(args.state_dir) / "tasks"
    completion_times: list[float] = []
    if tasks_dir.exists():
        for f in sorted(tasks_dir.glob("*.json")):
            try:
                data = json.loads(f.read_text())
                if data.get("status") in ("complete", "done", "DONE"):
                    elapsed = data.get("elapsed_sec")
                    if elapsed and isinstance(elapsed, (int, float)):
                        completion_times.append(float(elapsed))
            except (json.JSONDecodeError, OSError):
                pass

    if args.completion_times:
        completion_times.extend(args.completion_times)

    result = adjust_parallelism(
        Path(args.state_dir), args.current_max,
        completion_times=completion_times or None,
    )

    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        direction = {"increase": "⬆️", "reduce": "⬇️", "hold": "⏸️"}
        print(f"\n{direction.get(result['adjustment'], '?')}  Parallelism Adjustment: {result['adjustment'].upper()}")
        print(f"  Current max: {result['previous_max']} → Adjusted: {result['adjusted_max']}")
        print(f"  Avg completion: {result.get('avg_time_sec', '?')}s")
        print(f"  Stalled: {result.get('stalled_count', 0)} | Blocked: {result.get('blocked_count', 0)}")
        print(f"  → {result['reason']}")

    return 0


# ── P1-7: Subagent Dependency Notification ────────────────────

def notify_dep_ready(state_dir: Path, completed_task_id: str,
                     plan_file: Path | None = None) -> dict:
    """Notify waiting subagents that their dependency is now complete.

    Scans the plan for tasks that depend_on the completed task and writes
    notification artifacts so subagents can discover readiness without
    polling the bus file continuously.
    """
    notifications: list[dict] = []
    no_plan = False

    # Try to find dependent tasks from the plan
    plan_path = plan_file or (state_dir / "plan.json")
    dependents: list[str] = []
    if plan_path.exists():
        try:
            plan = json.loads(plan_path.read_text())
            for t in plan.get("tasks", []):
                deps = t.get("depends_on", [])
                if completed_task_id in deps:
                    dependents.append(t.get("id", "unknown"))
        except (json.JSONDecodeError, OSError):
            no_plan = True
    else:
        no_plan = True

    # Write notification artifacts for each dependent
    notify_dir = state_dir / "notifications"
    notify_dir.mkdir(parents=True, exist_ok=True)

    for dep_id in dependents:
        notification = {
            "type": "dependency_ready",
            "dependency_task_id": completed_task_id,
            "dependent_task_id": dep_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "acknowledged": False,
        }
        notify_path = notify_dir / f"{dep_id}.json"
        notify_path.write_text(json.dumps(notification, indent=2))
        notifications.append(notification)

    return {
        "completed_task": completed_task_id,
        "dependents_notified": len(notifications),
        "dependent_ids": dependents,
        "no_plan": no_plan,
        "notifications": notifications,
    }


def cmd_notify_dep_ready(args):
    result = notify_dep_ready(
        Path(args.state_dir), args.completed_task,
        plan_file=Path(args.plan_file) if args.plan_file else None,
    )

    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n📢 Dependency Ready Notification")
        print(f"  Completed: {result['completed_task']}")
        print(f"  Dependents notified: {result['dependents_notified']}")
        if result.get("no_plan"):
            print(f"  ⚠️ No plan.json found — no dependents could be identified")
        elif result["dependent_ids"]:
            for dep in result["dependent_ids"]:
                print(f"    → {dep} can now proceed (notification written)")
        else:
            print(f"  No tasks depend on {result['completed_task']}")

    return 0


def main():
    parser = argparse.ArgumentParser(description="Dynamic Orchestration Engine")
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR), help="State directory")
    
    sub = parser.add_subparsers(dest="command")
    
    # instruct
    p_i = sub.add_parser("instruct", help="Send instruction to subagent")
    p_i.add_argument("--task-id", required=True)
    p_i.add_argument("--instruction", required=True)
    p_i.add_argument("--priority", choices=["low", "normal", "high", "critical"], default="normal")
    p_i.add_argument("--format", choices=["json", "text"], default="text")
    
    # check-inbox
    p_ci = sub.add_parser("check-inbox", help="Read subagent inbox")
    p_ci.add_argument("--task-id", required=True)
    p_ci.add_argument("--since", type=int, default=0, help="Sequence number to read from")
    p_ci.add_argument("--format", choices=["json", "text"], default="text")
    
    # depends-on
    p_dep = sub.add_parser("depends-on", help="Declare dynamic dependency")
    p_dep.add_argument("--task-id", required=True)
    p_dep.add_argument("--needs-task", required=True)
    p_dep.add_argument("--reason", required=True)
    p_dep.add_argument("--contract", help="JSON contract specification")
    
    # publish
    p_pub = sub.add_parser("publish", help="Publish shared artifact")
    p_pub.add_argument("--task-id", required=True)
    p_pub.add_argument("--name", required=True)
    p_pub.add_argument("--file", required=True)
    p_pub.add_argument("--type", required=True, help="api_schema, type_def, interface_contract, config, doc")
    p_pub.add_argument("--content", help="Sample content")
    p_pub.add_argument("--format", choices=["json", "text"], default="text")
    
    # artifacts
    p_art = sub.add_parser("artifacts", help="List shared artifacts")
    p_art.add_argument("--type", help="Filter by artifact type")
    p_art.add_argument("--format", choices=["json", "text"], default="text")
    
    # size-analyze
    p_sa = sub.add_parser("size-analyze", help="Analyze task size patterns")
    p_sa.add_argument("--format", choices=["json", "text"], default="text")
    
    # recommend-size
    p_rs = sub.add_parser("recommend-size", help="Recommend task granularity")
    p_rs.add_argument("--complexity", choices=["low", "medium", "high", "critical"], default="medium")
    p_rs.add_argument("--max-concurrent", type=int, default=3)
    p_rs.add_argument("--format", choices=["json", "text"], default="text")
    
    # check-deps
    p_cd = sub.add_parser("check-deps", help="Check dynamic dependencies")
    p_cd.add_argument("--format", choices=["json", "text"], default="text")

    # adjust-parallelism
    p_ap = sub.add_parser("adjust-parallelism", help="Dynamic parallelism adjustment")
    p_ap.add_argument("--current-max", type=int, required=True, help="Current max concurrent")
    p_ap.add_argument("--completion-times", type=float, nargs="*", help="Completion times in seconds")
    p_ap.add_argument("--format", choices=["json", "text"], default="text")

    # notify-dep-ready
    p_nd = sub.add_parser("notify-dep-ready", help="Notify dependents that a task is complete")
    p_nd.add_argument("--completed-task", required=True, help="Task ID that just completed")
    p_nd.add_argument("--plan-file", help="Path to plan.json (auto-detected if omitted)")
    p_nd.add_argument("--format", choices=["json", "text"], default="text")

    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    return {
        "instruct": cmd_instruct,
        "check-inbox": cmd_check_inbox,
        "depends-on": cmd_depends_on,
        "publish": cmd_publish,
        "artifacts": cmd_artifacts,
        "size-analyze": cmd_size_analyze,
        "recommend-size": cmd_recommend_size,
        "check-deps": cmd_check_deps,
        "adjust-parallelism": cmd_adjust_parallelism,
        "notify-dep-ready": cmd_notify_dep_ready,
    }[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
