# Phase 2a: Timeout, Retry & Circuit Breaker

The Coordinator MUST enforce the following resilience policies for every dispatched subagent. These apply per-task — each task has its own independent retry counter and circuit state.

## Timeout Policy

## Pitfalls

1. **Timeout too short for complex tasks.** 15-minute default may not suffice for multi-file changes. Bump to 30m for tasks touching >3 files.
2. **Retry on deterministic failures.** Don't retry on syntax errors or type errors — those won't fix themselves. Only retry on transient: network, lock contention, timeout.
3. **Circuit breaker reset blindness.** HALF_OPEN state allows one probe. If the probe fails, the circuit re-opens. Don't manually reset without root cause fix.
4. **Stall detection false positives.** Long-running legitimate operations (DB migration, npm install) may trigger 5min silence detection. Whitelist known-long operations.
| Parameter | Value | Notes |
| Per-task deadline | 15 minutes | Wall-clock time from dispatch. Default; adjust per task complexity. |
| Stall detection | 5 minutes of silence | If no output or progress indicator for 5 minutes, treat as stalled. |
| Deadline action | Diagnose → mark `timed_out` → apply retry policy |

When a task exceeds its deadline:
1. Record `status: timed_out` with `deadline_exceeded_at` timestamp
2. Check if the subagent wrote partial output — preserve it for diagnosis
3. Apply the retry policy below (timeout counts as a failure for retry purposes)

When a task stalls (5 min silence):
1. Read `.hermes/state/tasks/<task_id>_progress.json` for `current_step`, `steps_completed`, `files_touched_so_far`
2. If `stalled_at` is set, use the subagent's own stall diagnosis
3. If `last_activity` is >5 minutes ago with no output, mark `status: stalled`
4. Check `files_touched_so_far` against other in-flight tasks — may reveal emerging conflicts
5. Apply the retry policy (stall counts as a failure). Use `steps_completed` to avoid re-doing work on retry.

## Exponential Backoff Retry Policy

```
Retry budget per task: 3 attempts (1 initial + 2 retries)
Backoff: attempt_1 → wait 0s, attempt_2 → wait 30s, attempt_3 → wait 120s
```

| Attempt | Wait before retry | Notes |
|---------|-------------------|-------|
| 1 (initial) | 0s | First dispatch |
| 2 | 30s | After first failure (timeout/stall/error) |
| 3 | 120s | After second failure. If this fails, open circuit breaker. |

**Retry diagnosis:** Before each retry, determine the failure class:
- `timeout` — task took too long → increase timeout by 2× for retry, simplify goal scope
- `stall` — task stopped producing output → check if environment issue, restart with same scope
- `env_error` — missing dep, broken tool → repair environment before retry, do NOT change scope
- `logic_error` — wrong approach → narrow scope to minimal viable slice, escalate remainder
- `ambiguous_acceptance` — subagent couldn't interpret criteria → clarify goal text, do NOT penalize retry count

## Circuit Breaker

The circuit breaker operates at the PLAN level (not per-task). It protects the Coordinator from burning resources on a systematically broken plan.

```
Circuit states:
  CLOSED     — normal operation, tasks dispatch normally
  HALF_OPEN  — 2 consecutive tasks in the same phase exceeded their retry budget
  OPEN       — 3 consecutive tasks in the same phase exceeded their retry budget
```

| State | Behavior |
|-------|----------|
| CLOSED | All tasks dispatch. Retries follow per-task backoff. |
| HALF_OPEN | Block remaining tasks in current phase. Report: "Circuit HALF_OPEN — tasks T3,T4 blocked. Root cause: <summary>. Next: human reviews blocked tasks before proceeding." |
| OPEN | Block ALL remaining tasks in entire plan. Report: "Circuit OPEN — plan execution suspended. Failed tasks: <T1,T2,T3>. Recommendation: review plan decomposition, narrow scope, or split into smaller batches." |

**Circuit breaker scope:** Per-phase. Independent phases have independent circuits. If Phase 1 circuit opens, Phase 2 can still execute after Phase 1 issues are resolved.

## Retry Budget Tracking

Write to `.hermes/state/tasks/<task_id>_retry.json`:

```json
{
  "task_id": "T1",
  "attempts": 2,
  "attempts_remaining": 1,
  "failures": [
    {"attempt": 1, "failure_class": "timeout", "deadline": "2026-06-03T15:15:00Z", "diagnosis": "..."},
    {"attempt": 2, "failure_class": null, "status": "in_progress", "dispatched_at": "..."}
  ],
  "circuit_state": "CLOSED",
  "phase_circuit_state": "CLOSED",
  "next_retry_available_at": null
}
```
