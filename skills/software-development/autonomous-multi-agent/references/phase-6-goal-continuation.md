<!-- TRIAGED 2026-08-20: describes goal_evaluator.py, which were deleted in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 6 — Goal-Driven Continuation Loop (v3.7.0+)

On-demand reference. Loaded when a session goal exists (`.hermes/state/goal.json`)
and final-verification does not confirm satisfaction.

After final-verification, if a session goal exists, evaluate it against collected
evidence and enter the auto-continuation loop:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Verdict-to-action mapping

| Verdict | Action | Auto-Continue? |
|---------|--------|----------------|
| `satisfied` | Pipeline complete — STOP | No |
| `needs_user_input` | Pause, ask user, resume or stop | No |
| `goal_not_met_yet` | Spawn fix subagent with unmet criteria | Yes (if within caps) |
| `run_failed` | Spawn fix subagent to retry failed work | Yes (if within caps) |
| `missing_evidence` | Spawn fix subagent to re-collect or re-run | Yes (if within caps) |

## Safety caps (enforced by the operator / Resume Mode)

- **Hard cap:** maximum 8 total continuations (`max_continuations` in goal.json)
- **Repeated non-progress:** same non-progress verdict (`goal_not_met_yet` or
  `run_failed`) 2× consecutively → stop, escalate to user
- `needs_user_input` always stops — no auto-continuation through human-blockers

## Loop flow

```
final-verification
  → evaluate_goal(goal, evidence)
    → satisfied → COMPLETE ✓
    → needs_user_input → pause, ask user → resume or stop
    → goal_not_met_yet / missing_evidence / run_failed
      → operator decides via Resume Mode (within caps)
        → yes → resume → re-collect → re-evaluate
        → no (cap reached or repeated) → escalate to user
```

## State update on continuation

After each fix subagent cycle, the coordinator MUST:

1. Increment `continuation_count` in goal.json
2. Update `consecutive_non_progress` (increment for non-progress verdicts, reset
   on fresh progress)
3. Set `last_blocker` to the current verdict
4. Re-read task evidence from `.hermes/state/tasks/` before re-evaluating
