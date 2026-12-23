#!/usr/bin/env python3
"""Runtime Conflict Detector for multi-agent execution.

Monitors active subagent file operations and detects emerging conflicts
BEFORE they cause merge issues. Uses advisory lock files and progress
artifact polling to provide real-time conflict awareness.

Detection strategies:
  1. Static pre-flight: "are any two subagents assigned the same file in plan.json?"
     → Covered by pre_dispatch_validator.py (static analysis)
  
  2. Runtime lock-based: "did a subagent acquire a lock on a file another agent needs?"
     → This script tracks .lock files in .hermes/state/locks/
  
  3. Runtime progress-based: "did a subagent touch a file another subagent is editing?"
     → This script reads _progress.json artifacts from active subagents
  
  4. Post-hoc cross-check: "did two subagents actually write to the same file?"
     → Covered by Phase 3 Collect (changed_files cross-check)

Usage:
  # Register a lock before a subagent starts editing a file
  python3 runtime_conflict_detector.py lock --task-id T1 --file src/api/users.py
  
  # Release a lock when done
  python3 runtime_conflict_detector.py unlock --task-id T1 --file src/api/users.py
  
  # Check for conflicts among active subagents
  python3 runtime_conflict_detector.py check --plan-file .hermes/state/plan.json --state-dir .hermes/state
  
  # Watch mode: continuously monitor for conflicts (Coordinator polls this)
  python3 runtime_conflict_detector.py watch --state-dir .hermes/state --interval 30 --max-cycles 20
  
  # Release all locks for a task (cleanup on subagent completion/failure)
  python3 runtime_conflict_detector.py release-all --task-id T1
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


DEFAULT_LOCK_DIR = Path.home() / ".hermes" / "state" / "locks"


def get_lock_dir(state_dir: Optional[Path] = None) -> Path:
    if state_dir:
        return state_dir / "locks"
    return DEFAULT_LOCK_DIR


def get_lock_path(task_id: str, file_path: str, state_dir: Optional[Path] = None) -> Path:
    """Generate a lock file path from task_id + sanitized file path."""
    safe_path = file_path.replace("/", "_").replace("\\", "_").replace("..", "_")
    return get_lock_dir(state_dir) / f"{task_id}__{safe_path}.lock"


def cmd_lock(args):
    """Acquire an advisory lock on a file for a specific task."""
    lock_dir = get_lock_dir(args.state_dir)
    lock_dir.mkdir(parents=True, exist_ok=True)
    
    lock_path = get_lock_path(args.task_id, args.file, args.state_dir)
    
    # Check if another task already holds a lock on this file
    existing_locks = list(lock_dir.glob(f"*__{args.file.replace('/', '_')}.lock"))
    other_locks = [l for l in existing_locks if not l.name.startswith(f"{args.task_id}__")]
    
    if other_locks:
        other_task = other_locks[0].name.split("__")[0]
        lock_data = json.loads(other_locks[0].read_text())
        print(f"⚠️  CONFLICT: File '{args.file}' already locked by task '{other_task}'")
        print(f"   Locked at: {lock_data['acquired_at']}")
        print(f"   Your task '{args.task_id}' should NOT edit this file")
        return 1
    
    # Write lock file
    lock_data = {
        "task_id": args.task_id,
        "file": args.file,
        "acquired_at": datetime.now(timezone.utc).isoformat(),
        "operation": args.operation or "edit",
        "scope": args.scope or "full_file",
        "owner": args.owner or "unknown",
    }
    
    lock_path.write_text(json.dumps(lock_data, indent=2))
    print(f"✓ Locked: {args.file} → task '{args.task_id}' ({lock_data['operation']})")
    return 0


def cmd_unlock(args):
    """Release a lock on a file."""
    lock_path = get_lock_path(args.task_id, args.file, args.state_dir)
    
    if lock_path.exists():
        lock_path.unlink()
        print(f"✓ Unlocked: {args.file} (was held by task '{args.task_id}')")
    else:
        print(f"Note: No lock found for {args.file} by task '{args.task_id}'")
    return 0


def cmd_release_all(args):
    """Release all locks held by a specific task."""
    lock_dir = get_lock_dir(args.state_dir)
    
    if not lock_dir.exists():
        print(f"No locks to release for task '{args.task_id}'")
        return 0
    
    task_locks = list(lock_dir.glob(f"{args.task_id}__*.lock"))
    for lock_path in task_locks:
        lock_data = json.loads(lock_path.read_text())
        lock_path.unlink()
        print(f"✓ Released: {lock_data['file']} (was held by task '{args.task_id}')")
    
    if not task_locks:
        print(f"No locks found for task '{args.task_id}'")
    
    return 0


def read_progress_artifact(state_dir: Path, task_id: str) -> Optional[dict]:
    """Read a subagent's progress artifact from .hermes/state/tasks/."""
    progress_path = state_dir / "tasks" / f"{task_id}_progress.json"
    if progress_path.exists():
        try:
            return json.loads(progress_path.read_text())
        except json.JSONDecodeError:
            return None
    return None


def read_task_result(state_dir: Path, task_id: str) -> Optional[dict]:
    """Read a subagent's completion artifact."""
    result_path = state_dir / "tasks" / f"{task_id}.json"
    if result_path.exists():
        try:
            return json.loads(result_path.read_text())
        except json.JSONDecodeError:
            return None
    return None


def parse_plan(plan_file: Path) -> list[dict]:
    """Parse plan.json and return tasks."""
    if not plan_file.exists():
        return []
    plan = json.loads(plan_file.read_text())
    return plan.get("tasks", [])


def check_conflicts(state_dir: Path, plan_tasks: list[dict]) -> dict:
    """Check all active agents for emerging conflicts.
    
    Returns: {
        "conflicts": [...],
        "warnings": [...],
        "active_locks": {...},
        "active_tasks": [...],
        "recommendation": "..."
    }
    """
    conflicts = []
    warnings = []
    active_locks = {}
    active_tasks = []
    
    lock_dir = get_lock_dir(state_dir)
    
    # 1. Check lock conflicts (two tasks holding locks on the same file)
    if lock_dir.exists():
        file_locks: dict[str, list[dict]] = {}
        
        for lock_path in sorted(lock_dir.glob("*.lock")):
            try:
                lock_data = json.loads(lock_path.read_text())
            except json.JSONDecodeError:
                continue
            
            file_path = lock_data["file"]
            task_id = lock_data["task_id"]
            
            if file_path not in file_locks:
                file_locks[file_path] = []
            file_locks[file_path].append(lock_data)
            
            active_locks[task_id] = active_locks.get(task_id, [])
            active_locks[task_id].append(lock_data)
        
        # Detect same-file conflicts
        for file_path, holders in file_locks.items():
            if len(holders) > 1:
                task_ids = [h["task_id"] for h in holders]
                conflicts.append({
                    "type": "lock_conflict",
                    "severity": "BLOCKER",
                    "file": file_path,
                    "tasks": task_ids,
                    "detail": f"File '{file_path}' is locked by multiple tasks: {task_ids}",
                    "locked_at": [h["acquired_at"] for h in holders],
                })
    
    # 2. Check progress artifact conflicts
    task_ids_from_plan = {t.get("id") for t in plan_tasks}
    
    tasks_dir = state_dir / "tasks"
    if tasks_dir.exists():
        for progress_file in sorted(tasks_dir.glob("*_progress.json")):
            task_id = progress_file.stem.replace("_progress", "")
            progress = read_progress_artifact(state_dir, task_id)
            if not progress:
                continue
            
            status = progress.get("status", "unknown")
            if status in ("complete", "failed", "cancelled"):
                continue
            
            files_touched = progress.get("files_touched_so_far", [])
            active_tasks.append({
                "task_id": task_id,
                "status": status,
                "phase": progress.get("phase", ""),
                "current_step": progress.get("current_step", ""),
                "files_touched": files_touched,
                "last_activity": progress.get("last_activity", ""),
            })
            
            # Check if any of this task's touched files are also claimed by another task
            for other_task in active_tasks:
                if other_task["task_id"] == task_id:
                    continue
                shared = set(files_touched) & set(other_task.get("files_touched", []))
                if shared:
                    conflicts.append({
                        "type": "progress_conflict",
                        "severity": "BLOCKER",
                        "files": list(shared),
                        "tasks": [task_id, other_task["task_id"]],
                        "detail": f"Tasks '{task_id}' and '{other_task['task_id']}' both touched: {shared}",
                    })
        
        # 3. Check completion results for cross-task file overlap
        for result_file in sorted(tasks_dir.glob("[!_.]*.json")):
            if "_progress" in result_file.name or "_retry" in result_file.name:
                continue
            task_id = result_file.stem
            result = read_task_result(state_dir, task_id)
            if not result:
                continue
            
            if result.get("status") != "complete":
                continue
            
            changed_files = result.get("evidence", {}).get("changed_files", [])
            if not changed_files:
                continue
            
            # Check against active task locks
            for file_path in changed_files:
                for active_task in active_tasks:
                    if active_task["task_id"] == task_id:
                        continue
                    if file_path in active_task.get("files_touched", []):
                        warnings.append({
                            "type": "post_hoc_risk",
                            "severity": "WARNING",
                            "file": file_path,
                            "completed_task": task_id,
                            "active_task": active_task["task_id"],
                            "detail": f"Task '{task_id}' completed with changes to '{file_path}', but task '{active_task['task_id']}' is also touching this file",
                        })
    
    return {
        "conflicts": conflicts,
        "warnings": warnings,
        "active_locks": {tid: [l["file"] for l in locks] for tid, locks in active_locks.items()},
        "active_tasks": active_tasks,
        "blocker_count": sum(1 for c in conflicts if c["severity"] == "BLOCKER"),
        "warning_count": len(warnings),
        "recommendation": "PROCEED" if not conflicts else "BLOCKED — resolve conflicts before continuing",
    }


def cmd_check(args):
    """One-shot conflict check."""
    plan_tasks = parse_plan(Path(args.plan_file))
    result = check_conflicts(Path(args.state_dir), plan_tasks)
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        state = "⚠️  BLOCKED" if result["conflicts"] else "✓ CLEAN"
        print(f"\nRuntime Conflict Check: {state}")
        print(f"  Active tasks: {len(result['active_tasks'])}")
        print(f"  Active locks: {sum(len(v) for v in result['active_locks'].values())}")
        print(f"  Conflicts: {len(result['conflicts'])}  |  Warnings: {result['warning_count']}")
        
        if result["conflicts"]:
            print(f"\n  ⚠️  CONFLICTS:")
            for c in result["conflicts"]:
                print(f"    [{c['type']}] {c['detail']}")
        
        if result["warnings"]:
            print(f"\n  ⚡ WARNINGS:")
            for w in result["warnings"]:
                print(f"    [{w['type']}] {w['detail']}")
        
        if result["active_locks"]:
            print(f"\n  Active file locks:")
            for tid, files in result["active_locks"].items():
                print(f"    {tid}: {files}")
        
        print(f"\n  → {result['recommendation']}")
    
    return 1 if result["conflicts"] else 0


def cmd_watch(args):
    """Continuous conflict monitoring (for Coordinator polling)."""
    plan_tasks = parse_plan(Path(args.plan_file))
    state_dir = Path(args.state_dir)
    interval = args.interval
    max_cycles = args.max_cycles
    
    print(f"Watching for conflicts (interval={interval}s, max_cycles={max_cycles})...")
    print(f"State dir: {state_dir}")
    
    cycle = 0
    last_conflicts = 0
    
    try:
        while cycle < max_cycles:
            cycle += 1
            result = check_conflicts(state_dir, plan_tasks)
            
            timestamp = datetime.now(timezone.utc).isoformat()
            conflict_count = len(result["conflicts"])
            
            if conflict_count != last_conflicts:
                if conflict_count == 0:
                    print(f"[{timestamp}] Cycle {cycle}/{max_cycles}: ✓ No conflicts")
                else:
                    print(f"[{timestamp}] Cycle {cycle}/{max_cycles}: ⚠️  {conflict_count} conflict(s) detected!")
                    for c in result["conflicts"]:
                        print(f"  [{c['type']}] {c['detail']}")
                
                last_conflicts = conflict_count
            
            # Stop if all active tasks are done
            if not result["active_tasks"] and not result["active_locks"]:
                print(f"[{timestamp}] All tasks complete, stopping watch.")
                break
            
            if cycle < max_cycles:
                time.sleep(interval)
    
    except KeyboardInterrupt:
        print("\nWatch stopped by user.")
    
    final_result = check_conflicts(state_dir, plan_tasks)
    if final_result["conflicts"]:
        print(f"\n⚠️  {len(final_result['conflicts'])} unresolved conflicts remain:")
        for c in final_result["conflicts"]:
            print(f"  - {c['detail']}")
        return 1
    
    print("\n✓ No unresolved conflicts.")
    return 0


def cmd_status(args):
    """Show current lock/runtime status."""
    plan_tasks = parse_plan(Path(args.plan_file))
    result = check_conflicts(Path(args.state_dir), plan_tasks)
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n=== Multi-Agent Runtime Status ===")
        print(f"Active tasks: {len(result['active_tasks'])}")
        for t in result["active_tasks"]:
            age = ""
            if t.get("last_activity"):
                try:
                    last = datetime.fromisoformat(t["last_activity"])
                    age_sec = (datetime.now(timezone.utc) - last).total_seconds()
                    if age_sec > 300:
                        age = f" ⚠️ STALLED ({int(age_sec)}s)"
                    else:
                        age = f" ({int(age_sec)}s ago)"
                except ValueError:
                    pass
            print(f"  {t['task_id']}: {t['status']} — {t.get('current_step', 'unknown')}{age}")
            if t.get("files_touched"):
                print(f"    Files: {t['files_touched']}")
        
        if result["active_locks"]:
            print(f"\nActive locks: {sum(len(v) for v in result['active_locks'].values())}")
            for tid, files in sorted(result["active_locks"].items()):
                print(f"  {tid}: {files}")
        
        if result["conflicts"]:
            print(f"\n⚠️  {len(result['conflicts'])} CONFLICTS:")
            for c in result["conflicts"]:
                print(f"  [{c['severity']}] {c['detail']}")
        
        if result["warnings"]:
            print(f"\n⚡ {len(result['warnings'])} WARNINGS:")
            for w in result["warnings"]:
                print(f"  [{w['severity']}] {w['detail']}")
        
        if not result["active_tasks"] and not result["active_locks"]:
            print("\nNo active agents. All tasks completed or not yet dispatched.")
        
        print(f"\n→ {result['recommendation']}")
    
    return 1 if result["conflicts"] else 0


def main():
    parser = argparse.ArgumentParser(description="Runtime Conflict Detector for multi-agent execution")
    parser.add_argument("--state-dir", type=Path, help="State directory (.hermes/state/)")
    
    sub = parser.add_subparsers(dest="command")
    
    p_lock = sub.add_parser("lock", help="Acquire advisory lock on a file")
    p_lock.add_argument("--task-id", required=True)
    p_lock.add_argument("--file", required=True, help="File path being edited")
    p_lock.add_argument("--operation", help="Operation type (edit, create, delete)")
    p_lock.add_argument("--scope", default="full_file", help="Lock scope")
    p_lock.add_argument("--owner", help="Owning agent/developer")
    
    p_unlock = sub.add_parser("unlock", help="Release lock on a file")
    p_unlock.add_argument("--task-id", required=True)
    p_unlock.add_argument("--file", required=True)
    
    p_release = sub.add_parser("release-all", help="Release all locks for a task")
    p_release.add_argument("--task-id", required=True)
    
    p_check = sub.add_parser("check", help="Check for runtime conflicts")
    p_check.add_argument("--plan-file", required=True)
    p_check.add_argument("--state-dir", required=True)
    p_check.add_argument("--format", choices=["json", "text"], default="text")
    
    p_watch = sub.add_parser("watch", help="Continuously monitor for conflicts")
    p_watch.add_argument("--plan-file", required=True)
    p_watch.add_argument("--state-dir", required=True)
    p_watch.add_argument("--interval", type=int, default=30, help="Poll interval in seconds")
    p_watch.add_argument("--max-cycles", type=int, default=20, help="Max monitoring cycles")
    
    p_status = sub.add_parser("status", help="Show current runtime status")
    p_status.add_argument("--plan-file", required=True)
    p_status.add_argument("--state-dir", required=True)
    p_status.add_argument("--format", choices=["json", "text"], default="text")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    commands = {
        "lock": cmd_lock,
        "unlock": cmd_unlock,
        "release-all": cmd_release_all,
        "check": cmd_check,
        "watch": cmd_watch,
        "status": cmd_status,
    }
    
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
