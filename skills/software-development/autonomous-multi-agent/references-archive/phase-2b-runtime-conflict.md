<!-- TRIAGED 2026-08-20: describes runtime_conflict_detector.py, which were archived in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 2b: Runtime Conflict Detection (v2.8)

The pre-flight `pre_dispatch_validator.py` catches static conflicts before dispatch. But subagents can dynamically touch files not listed in the plan. The runtime conflict detector monitors active subagents in real-time to catch emerging conflicts.

## Advisory File Locking

Subagents MUST acquire locks before editing files. The Coordinator can enforce this by checking locks before and during execution:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Runtime Conflict Check

Coordinator polls during Phase 2:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Detection Layers

| Layer | When | What it catches |
|-------|------|-----------------|
| Static (pre_dispatch_validator.py) | Before dispatch | File surface overlap in plan.json |
| Lock-based (runtime_conflict_detector lock) | Before file edit | Another task holds lock on same file |
| Progress-based (runtime_conflict_detector check) | During execution | Progress artifacts show both tasks touched same file |
| Post-hoc (Phase 3 Collect) | After completion | Completed tasks' changed_files overlap |

## Coordinator Integration

> *(runtime_conflict_detector.py archived 2026-08-20 — runtime conflict detection is covered by the pre-dispatch validator and parent-side `changed_files` cross-check)*
1. Pause the conflicting subagent (mark `status: conflict_paused`)
2. Determine which subagent's changes take priority (based on dependency order)
3. Let the priority subagent complete, then let the other subagent rebase
4. If irreconcilable, escalate to human with both subagents' partial output

## Pitfalls
1. **Lock timeout cascading.** If Task A holds a lock for 30s and Task B waits, Task C waiting on B also blocks. Use lock hierarchy ordering.
2. **False conflict detection.** File watcher may trigger on .git/index changes or editor temp files. Filter to tracked source files only.
3. **Lock file left behind.** If subagent crashes mid-write, stale lock files block forever. TTL-based lock cleanup essential.
