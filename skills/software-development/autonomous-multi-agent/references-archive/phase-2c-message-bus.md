<!-- TRIAGED 2026-08-20: describes message_bus.py, which were deleted in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 2c: Real-Time Message Bus (v2.9)

Subagents communicate with the Coordinator via an append-only JSONL event bus instead of file-overwrite polling. This gives the Coordinator near-real-time visibility into subagent state without re-reading entire files.

### Coordinator Queries Events

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

Query output is JSON for programmatic consumption:
```json
{"events": [{"task_id": "T1", "event": "task.blocker", "data": {...}, "ts": "..."}], "count": 3}
```

## Subagent Emits Events

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Coordinator Reads Events (offset-based, incremental)

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Event Types

| Event | Emitted when | Contains |
|-------|-------------|----------|
| `task.started` | Subagent begins work | phase, plan context |
| `task.progress` | Milestone reached | step, pct, current_step |
| `task.file_touch` | File created/modified | file path, operation |
| `task.blocker` | Subagent needs help | reason, detail |
| `task.warning` | Non-fatal issue | warning text |
| `task.heartbeat` | Every 30s (liveness) | (timestamp only) |
| `task.complete` | Task finished | evidence summary |
| `task.failed` | Task failed | error, diagnosis |

## Pitfalls
1. **Event ordering.** JSONL is append-only — events are ordered per-file but not across task files. Use timestamps for cross-task ordering.
2. **Disk growth.** Append-only JSONL grows unbounded. Rotate events after pipeline completion or >1000 entries per task.
3. **Missing heartbeat =/= dead.** Network partition may delay heartbeat delivery. Wait for 3x heartbeat_interval before treating as dead.
