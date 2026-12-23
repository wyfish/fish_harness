<!-- TRIAGED 2026-08-20: describes intelligent_recovery.py, which were archived in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 2e: Predictive Recovery (v3.0)

Instead of waiting for failure, the Coordinator proactively predicts which tasks are likely to fail based on progress patterns and preemptively intervenes.

## Predict Failure Risk

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Predictive Signals (5 heuristics)

| Signal | Severity | Detection |
|--------|----------|-----------|
| velocity_collapse | HIGH | Progress rate drops below 30% of initial |
| error_storm | HIGH | 3+ blocker/warning events within 2 minutes |
| scope_creep | MEDIUM | Files touched exceeds 6 (scope explosion) |
| silent_death | CRITICAL | No events for 5+ minutes, no completion event |
| persistent_failure | CRITICAL | Already failed 2+ times (retry history) |

## Preemptive Actions by Risk Score

- ≥0.7 (critical): auto-rollback partial changes + SPLIT into micro-tasks
- ≥0.4 (elevated): reduce scope, increase deadline
- ≥0.2 (moderate): monitor closely

## Auto-Rollback on Failure

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

The rollback uses `git checkout` for tracked files and `rm` for untracked files created by the subagent. Also removes test artifacts matching the task ID pattern.

## Structured Escalation Context

When automatic recovery is exhausted, build a comprehensive context package for human review:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

The escalation package includes: task result, retry history, bus events (last 20), failure prediction, partial git diffs, similar past failures from history DB, and recommended manual actions.

## Strategy Learning

Record strategy effectiveness so future failures benefit from past experience:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Pitfall: Cold Start

On first use, `history` returns no data. Strategy selection falls back to rule-based heuristics. After 10+ recovery attempts across multiple tasks, learned strategy effectiveness becomes statistically meaningful. Don't trust learned strategies until the history DB has ≥5 entries per failure class.
