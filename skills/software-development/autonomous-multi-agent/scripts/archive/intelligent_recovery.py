#!/usr/bin/env python3
"""Intelligent Recovery Engine — predictive failure detection, auto-rollback, and
structured escalation for multi-agent execution.

Three subsystems:
  1. Predictive Failure Detection: analyzes progress patterns to detect tasks
     that are LIKELY to fail BEFORE they actually do.
  2. Auto-Rollback: uses git to automatically revert partial changes from
     failed subagents, preserving clean project state.
  3. Structured Escalation: builds a comprehensive context package for human
     review when automatic recovery is exhausted.

Predictive signals (heuristic-based):
  - Velocity collapse: progress rate drops below threshold
  - Error storm: rapid succession of warning/error events
  - Scope creep: files_touched grows beyond initial plan scope
  - Silent death: heartbeat stops but no task.complete/failed event
  - Pattern match: similar tasks with same failure pattern in history DB

Usage:
  # Predict if a task is likely to fail
  python3 intelligent_recovery.py predict --task-id T1 --state-dir .hermes/state
  
  # Auto-rollback a failed task's changes
  python3 intelligent_recovery.py rollback --task-id T1 --project-root /path/to/project
  
  # Build escalation context package
  python3 intelligent_recovery.py escalate --task-id T1 --state-dir .hermes/state --project-root /path/to/project
  
  # Learn from failure — record strategy effectiveness
  python3 intelligent_recovery.py learn --task-id T1 --strategy SPLIT --outcome success
  
  # Check strategy history for similar past failures
  python3 intelligent_recovery.py history --failure-class timeout --limit 5
"""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional


DEFAULT_HISTORY_DB = Path.home() / ".hermes" / "state" / "recovery_history.jsonl"
DEFAULT_STATE_DIR = Path.home() / ".hermes" / "state"
# Path to seed strategies for cold-start (relative to this script)
_SEED_FILE = Path(__file__).resolve().parent.parent / "references" / "recovery-strategy-seeds.json"


# ── Predictive Failure Detection ──────────────────────────────

def analyze_progress_pattern(state_dir: Path, task_id: str) -> dict:
    """Analyze subagent progress for failure-predictive signals."""
    signals = []
    risk_score = 0.0  # 0.0 = healthy, 1.0 = certain failure
    
    # Read bus events
    bus_path = state_dir / "bus" / f"{task_id}.jsonl"
    events = []
    if bus_path.exists():
        try:
            for line in bus_path.read_text().splitlines():
                if line.strip():
                    events.append(json.loads(line))
        except (json.JSONDecodeError, OSError):
            pass
    
    if not events:
        return {"risk_score": 0.0, "signals": [], "diagnosis": "no_data", "events_analyzed": 0, "progress_current": None, "silence_sec": None, "recommendation": "No data to analyze"}
    
    # Extract timestamps
    timestamps = []
    for e in events:
        try:
            timestamps.append(datetime.fromisoformat(e["ts"]))
        except (ValueError, KeyError):
            continue
    
    if len(timestamps) < 2:
        return {"risk_score": 0.1, "signals": [], "diagnosis": "too_early"}
    
    # Check 1: Velocity collapse — progress rate declining
    progress_events = [e for e in events if e.get("event") == "task.progress"]
    if len(progress_events) >= 3:
        pcts = [e.get("data", {}).get("pct", 0) for e in progress_events]
        times = []
        for e in progress_events:
            try:
                times.append(datetime.fromisoformat(e["ts"]))
            except (ValueError, KeyError):
                continue
        
        if len(times) >= 3 and len(pcts) >= 3:
            # Calculate velocity between consecutive progress updates
            velocities = []
            for i in range(1, len(pcts)):
                dt = (times[i] - times[i-1]).total_seconds()
                dp = pcts[i] - pcts[i-1]
                if dt > 0:
                    velocities.append(dp / max(dt, 30))
            
            if velocities:
                recent_v = velocities[-1] if velocities else 0
                early_v = velocities[0] if len(velocities) > 1 else recent_v
                
                if early_v > 0 and recent_v / early_v < 0.3:
                    signals.append({
                        "signal": "velocity_collapse",
                        "severity": "HIGH",
                        "detail": f"Progress velocity dropped from {early_v:.3f} to {recent_v:.3f} pct/s",
                    })
                    risk_score += 0.30
    
    # Check 2: Error storm — rapid warning/blocker events
    error_events = [e for e in events if e.get("event") in ("task.blocker", "task.warning", "task.failed")]
    if len(error_events) >= 3:
        error_times = []
        for e in error_events:
            try:
                error_times.append(datetime.fromisoformat(e["ts"]))
            except (ValueError, KeyError):
                continue
        
        if len(error_times) >= 3:
            # Check if errors are clustering
            gaps = [(error_times[i] - error_times[i-1]).total_seconds() for i in range(1, len(error_times))]
            recent_gaps = gaps[-3:] if len(gaps) >= 3 else gaps
            
            if recent_gaps and max(recent_gaps) < 120:  # All errors within 2 minutes
                signals.append({
                    "signal": "error_storm",
                    "severity": "HIGH",
                    "detail": f"{len(error_events)} errors/warnings in rapid succession",
                })
                risk_score += 0.25
    
    # Check 3: Scope creep — touching more files than planned
    file_touch_events = [e for e in events if e.get("event") == "task.file_touch"]
    if len(file_touch_events) > 6:
        signals.append({
            "signal": "scope_creep",
            "severity": "MEDIUM",
            "detail": f"Touched {len(file_touch_events)} files — may indicate scope explosion",
        })
        risk_score += 0.15
    
    # Check 4: Silent death — no progress for suspiciously long
    last_event = events[-1]
    last_ts = timestamps[-1] if timestamps else None
    if last_ts:
        silence_sec = (datetime.now(timezone.utc) - last_ts).total_seconds()
        last_type = last_event.get("event", "")
        
        if silence_sec > 300 and last_type not in ("task.complete", "task.failed"):
            signals.append({
                "signal": "silent_death",
                "severity": "CRITICAL",
                "detail": f"No events for {silence_sec:.0f}s — likely stalled or crashed",
            })
            risk_score += 0.35
    
    # Check 5: Check retry patterns
    retry_path = state_dir / "tasks" / f"{task_id}_retry.json"
    if retry_path.exists():
        try:
            retry_data = json.loads(retry_path.read_text())
            failures = retry_data.get("failures", [])
            if len(failures) >= 2:
                signals.append({
                    "signal": "persistent_failure",
                    "severity": "CRITICAL",
                    "detail": f"Already failed {len(failures)} times — pattern indicates systematic issue",
                })
                risk_score += 0.30
        except (json.JSONDecodeError, OSError):
            pass
    
    risk_score = min(risk_score, 1.0)
    
    # Classify risk level
    if risk_score >= 0.7:
        diagnosis = "critical_risk"
    elif risk_score >= 0.4:
        diagnosis = "elevated_risk"
    elif risk_score >= 0.2:
        diagnosis = "moderate_risk"
    else:
        diagnosis = "healthy"
    
    avg_velocity = None
    if 'velocities' in dir() and velocities:
        avg_velocity = sum(velocities) / len(velocities)
    
    return {
        "risk_score": round(risk_score, 3),
        "diagnosis": diagnosis,
        "signals": signals,
        "task_id": task_id,
        "events_analyzed": len(events),
        "progress_current": progress_events[-1].get("data", {}).get("pct") if progress_events else None,
        "avg_velocity_pct_per_s": round(avg_velocity, 5) if avg_velocity else None,
        "silence_sec": (datetime.now(timezone.utc) - timestamps[-1]).total_seconds() if timestamps else None,
        "recommendation": (
            "Preemptively restart with reduced scope"
            if diagnosis == "critical_risk"
            else "Monitor closely, prepare rollback"
            if diagnosis == "elevated_risk"
            else "Continue monitoring"
        ),
    }


# ── Auto-Rollback ─────────────────────────────────────────────

def auto_rollback(task_id: str, project_root: Path, state_dir: Path) -> dict:
    """Automatically revert a failed task's changes using git."""
    result_path = state_dir / "tasks" / f"{task_id}.json"
    
    changed_files = []
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text())
            changed_files = result.get("evidence", {}).get("changed_files", [])
        except (json.JSONDecodeError, OSError):
            pass
    
    if not changed_files:
        return {"rolled_back": False, "error": "No changed files found for this task"}
    
    # Check if files are tracked by git
    tracked = []
    untracked = []
    for f in changed_files:
        full_path = project_root / f
        if not full_path.exists():
            continue
        
        try:
            r = subprocess.run(
                ["git", "ls-files", "--error-unmatch", str(f)],
                cwd=project_root, capture_output=True, text=True
            )
            if r.returncode == 0:
                tracked.append(f)
            else:
                untracked.append(f)
        except (subprocess.SubprocessError, FileNotFoundError):
            untracked.append(f)
    
    actions = []
    
    # Revert tracked files via git checkout
    if tracked:
        try:
            r = subprocess.run(
                ["git", "checkout", "--"] + tracked,
                cwd=project_root, capture_output=True, text=True, timeout=30
            )
            if r.returncode == 0:
                actions.append({"action": "git_checkout", "files": tracked, "status": "success"})
            else:
                actions.append({"action": "git_checkout", "files": tracked, "status": "failed", "error": r.stderr[:200]})
        except (subprocess.SubprocessError, FileNotFoundError) as e:
            actions.append({"action": "git_checkout", "files": tracked, "status": "failed", "error": str(e)})
    
    # Remove untracked files
    if untracked:
        removed = []
        for f in untracked:
            full_path = project_root / f
            if full_path.exists():
                try:
                    full_path.unlink()
                    removed.append(f)
                except OSError:
                    pass
        if removed:
            actions.append({"action": "remove_untracked", "files": removed, "status": "success"})
    
    # Also remove test files created by this task (heuristic: match task ID pattern)
    test_pattern_files = list(project_root.glob(f"**/*{task_id.lower()}*test*"))
    test_pattern_files.extend(project_root.glob(f"**/test_*{task_id.lower()}*"))
    if test_pattern_files:
        removed = []
        for f in test_pattern_files:
            rel = str(f.relative_to(project_root))
            if rel not in changed_files:
                try:
                    f.unlink()
                    removed.append(rel)
                except OSError:
                    pass
        if removed:
            actions.append({"action": "remove_test_artifacts", "files": removed, "status": "success"})
    
    success = all(a["status"] == "success" for a in actions)
    
    return {
        "rolled_back": success,
        "task_id": task_id,
        "changed_files": changed_files,
        "actions": actions,
        "total_files_reverted": len(tracked) + len(untracked),
        "git_status": "clean" if success else "partial",
    }


# ── Structured Escalation ────────────────────────────────────

def build_escalation_context(task_id: str, state_dir: Path, project_root: Path) -> dict:
    """Build a comprehensive context package for human review."""
    context = {
        "task_id": task_id,
        "escalated_at": datetime.now(timezone.utc).isoformat(),
        "evidence": {},
    }
    
    # 1. Task result
    result_path = state_dir / "tasks" / f"{task_id}.json"
    if result_path.exists():
        try:
            context["evidence"]["task_result"] = json.loads(result_path.read_text())
        except (json.JSONDecodeError, OSError):
            context["evidence"]["task_result"] = {"error": "unreadable"}
    
    # 2. Retry history
    retry_path = state_dir / "tasks" / f"{task_id}_retry.json"
    if retry_path.exists():
        try:
            context["evidence"]["retry_history"] = json.loads(retry_path.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    
    # 3. Message bus events (last 20)
    bus_path = state_dir / "bus" / f"{task_id}.jsonl"
    if bus_path.exists():
        try:
            events = []
            for line in bus_path.read_text().splitlines():
                if line.strip():
                    events.append(json.loads(line))
            context["evidence"]["bus_events"] = events[-20:]
            context["evidence"]["total_events"] = len(events)
        except (json.JSONDecodeError, OSError):
            pass
    
    # 4. Prediction analysis
    prediction = analyze_progress_pattern(state_dir, task_id)
    context["evidence"]["failure_prediction"] = prediction
    
    # 5. Changed files with git diff
    result = context["evidence"].get("task_result", {})
    changed_files = result.get("evidence", {}).get("changed_files", [])
    if changed_files and project_root.exists():
        diffs = {}
        for f in changed_files[:5]:  # Limit to 5 files for readability
            full_path = project_root / f
            if full_path.exists():
                try:
                    r = subprocess.run(
                        ["git", "diff", "--", str(f)],
                        cwd=project_root, capture_output=True, text=True, timeout=10
                    )
                    if r.stdout:
                        diffs[f] = r.stdout[:500]  # First 500 chars of diff
                except (subprocess.SubprocessError, FileNotFoundError):
                    pass
        context["evidence"]["partial_diffs"] = diffs
    
    # 6. Similar past failures from history
    history = get_strategy_history(state_dir / ".." / ".." / ".." / "..")
    failure_class = "timeout"
    for failure in context["evidence"].get("retry_history", {}).get("failures", []):
        if failure.get("failure_class"):
            failure_class = failure["failure_class"]
    
    similar = []
    for entry in history:
        if entry.get("failure_class") == failure_class:
            similar.append(entry)
    context["evidence"]["similar_past_failures"] = similar[-5:]
    
    # 7. Recommendations
    recommended_strategy = "ESCALATE"
    if prediction["risk_score"] < 0.5:
        recommended_strategy = "RETRY_REDUCED"
    elif len(context["evidence"].get("retry_history", {}).get("failures", [])) < 2:
        recommended_strategy = "SPLIT"
    
    context["recommended_strategy"] = recommended_strategy
    context["manual_actions"] = [
        f"Review partial diffs in {list(context['evidence'].get('partial_diffs', {}).keys())}",
        f"Check if similar failures ({failure_class}) were resolved: {'yes' if similar else 'no past data'}",
        f"Consider running: git checkout -- {' '.join(changed_files[:3])} to revert",
    ]
    
    return context


# ── Strategy History (learning) ───────────────────────────────

def get_strategy_history(state_dir: Path = DEFAULT_STATE_DIR) -> list[dict]:
    """Read strategy effectiveness history. Loads seed data on cold start."""
    history_path = state_dir / "recovery_history.jsonl"
    entries = []

    # Load real history
    if history_path.exists():
        try:
            for line in history_path.read_text().splitlines():
                if line.strip():
                    entries.append(json.loads(line))
        except (json.JSONDecodeError, OSError):
            pass

    # Cold-start: load seed strategies when history is empty
    if not entries and _SEED_FILE.exists():
        try:
            seed_data = json.loads(_SEED_FILE.read_text())
            for s in seed_data.get("seeds", []):
                entries.append({
                    "ts": "seed",
                    "task_id": "seed",
                    "failure_class": s["failure_class"],
                    "strategy": s["strategy"],
                    "outcome": "success" if s.get("success_rate", 0) > 0.5 else "failure",
                    "note": f"seed: {s.get('reason', '')} (n={s.get('sample_size', 0)})",
                })
        except (json.JSONDecodeError, OSError):
            pass

    return entries


def record_strategy(task_id: str, strategy: str, outcome: str, failure_class: str = "",
                    state_dir: Path = DEFAULT_STATE_DIR, note: str = "") -> dict:
    """Record a strategy application for future learning."""
    history_path = state_dir / "recovery_history.jsonl"
    history_path.parent.mkdir(parents=True, exist_ok=True)
    
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "failure_class": failure_class,
        "strategy": strategy,
        "outcome": outcome,
        "note": note,
    }
    
    with open(history_path, "a") as f:
        f.write(json.dumps(entry) + "\n")
    
    return entry


def analyze_strategy_effectiveness(history: list[dict]) -> dict:
    """Analyze which strategies work best for which failure classes."""
    stats = defaultdict(lambda: {"success": 0, "failure": 0, "total": 0})
    
    for entry in history:
        key = f"{entry.get('failure_class', 'unknown')}:{entry.get('strategy', 'unknown')}"
        stats[key]["total"] += 1
        if entry.get("outcome") == "success":
            stats[key]["success"] += 1
        else:
            stats[key]["failure"] += 1
    
    # Compute effectiveness rates
    effectiveness = {}
    for key, s in stats.items():
        fc, strategy = key.split(":", 1)
        rate = s["success"] / s["total"] if s["total"] > 0 else 0
        effectiveness[key] = {
            "failure_class": fc,
            "strategy": strategy,
            "success_rate": round(rate, 2),
            "total_attempts": s["total"],
        }
    
    # Best strategy for each failure class
    best_by_fc = {}
    for key, e in effectiveness.items():
        fc = e["failure_class"]
        if fc not in best_by_fc or e["success_rate"] > best_by_fc[fc]["success_rate"]:
            best_by_fc[fc] = e
    
    return {
        "effectiveness": effectiveness,
        "best_strategies": best_by_fc,
        "total_entries": len(history),
    }


# ── CLI Commands ──────────────────────────────────────────────

def cmd_predict(args):
    result = analyze_progress_pattern(Path(args.state_dir), args.task_id)
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        risk_bar = "█" * int(result["risk_score"] * 20) + "░" * (20 - int(result["risk_score"] * 20))
        print(f"\n[{args.task_id}] Failure Risk: {result['risk_score']:.0%} [{risk_bar}]")
        print(f"  Diagnosis: {result['diagnosis']}")
        print(f"  Events analyzed: {result['events_analyzed']}")
        print(f"  Current progress: {result.get('progress_current', '?')}%")
        if result.get("silence_sec"):
            print(f"  Silence: {result['silence_sec']:.0f}s")
        
        if result["signals"]:
            print(f"\n  Signals:")
            for s in result["signals"]:
                icon = {"CRITICAL": "🔴", "HIGH": "🟠", "MEDIUM": "🟡"}.get(s["severity"], "⚪")
                print(f"    {icon} [{s['signal']}] {s['detail']}")
        
        print(f"\n  → {result['recommendation']}")
    
    return 0


def cmd_rollback(args):
    result = auto_rollback(args.task_id, Path(args.project_root), Path(args.state_dir))
    
    if args.format == "json":
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"\n[{args.task_id}] Auto-Rollback: {'✓' if result['rolled_back'] else '✗'}")
        for action in result["actions"]:
            icon = "✓" if action["status"] == "success" else "✗"
            print(f"  {icon} {action['action']}: {len(action.get('files', []))} files")
            if action.get("error"):
                print(f"    Error: {action['error'][:100]}")
        print(f"  Total reverted: {result['total_files_reverted']} files")
    
    return 0


def cmd_escalate(args):
    context = build_escalation_context(args.task_id, Path(args.state_dir), Path(args.project_root))
    
    # Save to file for human review
    escalate_path = Path(args.state_dir) / "escalations" / f"{args.task_id}.json"
    escalate_path.parent.mkdir(parents=True, exist_ok=True)
    escalate_path.write_text(json.dumps(context, indent=2, default=str))
    
    if args.format == "json":
        print(json.dumps({"escalation_file": str(escalate_path), "summary": {
            "task_id": args.task_id,
            "recommended_strategy": context["recommended_strategy"],
            "manual_actions": context["manual_actions"],
            "similar_past_failures": len(context["evidence"].get("similar_past_failures", [])),
        }}, indent=2))
    else:
        print(f"\n🛑 ESCALATION: {args.task_id}")
        print(f"  Context saved to: {escalate_path}")
        print(f"  Recommended: {context['recommended_strategy']}")
        print(f"\n  Manual actions:")
        for action in context["manual_actions"]:
            print(f"    - {action}")
        
        similar = context["evidence"].get("similar_past_failures", [])
        if similar:
            print(f"\n  Similar past failures ({len(similar)}):")
            for s in similar:
                print(f"    {s.get('ts','')[:10]} — {s.get('strategy')} → {s.get('outcome')}")
    
    return 0


def cmd_learn(args):
    entry = record_strategy(
        args.task_id, args.strategy, args.outcome,
        failure_class=args.failure_class,
        state_dir=Path(args.state_dir),
        note=args.note or ""
    )
    
    print(f"Recorded: {args.task_id} — {args.strategy} → {args.outcome}")
    return 0


def cmd_history(args):
    history = get_strategy_history(Path(args.state_dir))
    
    if args.failure_class:
        history = [h for h in history if h.get("failure_class") == args.failure_class]
    
    if args.limit:
        history = history[-args.limit:]
    
    if args.format == "json":
        print(json.dumps(history, indent=2, default=str))
    else:
        if not history:
            print("No recovery history recorded yet.")
            return 0
        
        effectiveness = analyze_strategy_effectiveness(history)
        
        print(f"\nRecovery History ({len(history)} entries)")
        print(f"=================================")
        for entry in history[-10:]:
            outcome_icon = "✓" if entry.get("outcome") == "success" else "✗"
            print(f"  {outcome_icon} {entry.get('ts','')[:19]} {entry.get('failure_class','?'):<15} {entry.get('strategy','?'):<18} → {entry.get('outcome','?')}")
        
        if effectiveness["best_strategies"]:
            print(f"\nBest strategies by failure class:")
            for fc, best in sorted(effectiveness["best_strategies"].items()):
                print(f"  {fc:<15} → {best['strategy']:<18} ({best['success_rate']:.0%} success, {best['total_attempts']} attempts)")
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="Intelligent Recovery Engine")
    parser.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR), help="State directory")
    
    sub = parser.add_subparsers(dest="command")
    
    p_pred = sub.add_parser("predict", help="Predict failure risk")
    p_pred.add_argument("--task-id", required=True)
    p_pred.add_argument("--format", choices=["json", "text"], default="text")
    
    p_rb = sub.add_parser("rollback", help="Auto-rollback task changes")
    p_rb.add_argument("--task-id", required=True)
    p_rb.add_argument("--project-root", required=True)
    p_rb.add_argument("--format", choices=["json", "text"], default="text")
    
    p_esc = sub.add_parser("escalate", help="Build escalation context")
    p_esc.add_argument("--task-id", required=True)
    p_esc.add_argument("--project-root", required=True)
    p_esc.add_argument("--format", choices=["json", "text"], default="text")
    
    p_learn = sub.add_parser("learn", help="Record strategy effectiveness")
    p_learn.add_argument("--task-id", required=True)
    p_learn.add_argument("--strategy", required=True)
    p_learn.add_argument("--outcome", required=True, choices=["success", "failure"])
    p_learn.add_argument("--failure-class", default="")
    p_learn.add_argument("--note", default="")
    
    p_hist = sub.add_parser("history", help="View recovery history")
    p_hist.add_argument("--failure-class")
    p_hist.add_argument("--limit", type=int)
    p_hist.add_argument("--format", choices=["json", "text"], default="text")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    return {
        "predict": cmd_predict,
        "rollback": cmd_rollback,
        "escalate": cmd_escalate,
        "learn": cmd_learn,
        "history": cmd_history,
    }[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
