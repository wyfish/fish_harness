<!-- TRIAGED 2026-08-20: describes graceful_degradation.py, which were archived in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 2d: Graceful Degradation (v2.9)

When subagents fail, the Coordinator no longer blocks the entire phase. Instead, it evaluates the failure and applies the best degradation strategy.

## Evaluate a Failure

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Degradation Strategies (ordered by severity)

| Strategy | When | Effect |
|----------|------|--------|
| RETRY_SAME | Transient error, first attempt | Retry with identical scope |
| RETRY_REDUCED | Partial output exists | Narrow scope, defer remainder to new task |
| SPLIT | Task too large / wrong approach | Split into 2-3 micro-tasks, redispatch individually |
| SKIP_NONBLOCKING | No dependent tasks blocked | Remove failed task, continue phase |
| ESCALATE | Exhausted retries + dependents blocked | Stop phase, require human intervention |

## Automatic Strategy Selection by Failure Class

```
env_error + attempts<2    → RETRY_SAME (repair environment)
timeout + attempts=0      → RETRY_SAME (2× deadline)
timeout + attempts=1      → RETRY_REDUCED (if partial output) or SPLIT (if has dependents)
timeout + attempts≥2      → SKIP_NONBLOCKING (if no dependents) or ESCALATE
stall + attempts≤1        → RETRY_SAME (likely transient)
stall + attempts≥2        → RETRY_REDUCED (from checkpoint) or SPLIT
logic_error               → SPLIT (explore-then-implement pattern)
ambiguous_acceptance      → RETRY_SAME (clarify goal text)
```

## Apply a Strategy

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## SPLIT Strategy Details

When a task is too large or used the wrong approach:
- **File-based split**: If task has ≥2 files, split into file-group micro-tasks (both `parallel_eligible: true`)
- **Phase-based split**: Split into explore→implement micro-tasks (explore produces design, implement follows)

Micro-tasks inherit the parent task's depends_on and toolsets, with `from_degraded` tracking lineage.

## Partial Completion Flow

```
Phase 2 complete → Phase 2d check can-proceed
  ├─ All complete → Continue to Phase 3 (Collect)
  ├─ Some failed, non-blocking → Apply SKIP_NONBLOCKING → Continue
  ├─ Some failed, blocking → Apply SPLIT/RETRY_REDUCED → Redispatch → Wait
  └─ All retries exhausted → ESCALATE → Human resolves
```

## Pitfalls
1. **Skip degradation masking systemic issues.** If every task downgrades to SKIP, the pipeline "succeeds" with no output. Threshold: max 30% SKIP before ESCALATE.
2. **REDUCED scope causing inconsistent state.** If Task A is split and Task A.2 completes but A.1 fails, the system state may be partially updated. Use compensating transactions.
3. **Degradation loop.** RETRY_SAME → REDUCED → SPLIT → RETRY_SAME (same error on split). Detection: if same error class appears across 3 strategy levels, jump to SKIP.
