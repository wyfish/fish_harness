# Subagent Partial Progress Specification

When a subagent runs for more than a few minutes, it SHOULD write intermediate progress artifacts so the Coordinator can diagnose stalls and a backup Coordinator can resume partial work.

## Format

Write to `.hermes/state/tasks/<task_id>_progress.json`:

```json
{
  "task_id": "T1",
  "agent_id": "Agent-1",
  "status": "in_progress",
  "phase": "implementation",
  "current_step": "Writing CSV streaming endpoint",
  "steps_completed": ["Red phase: wrote 3 failing tests", "Green phase: endpoint returns 200"],
  "steps_remaining": ["Refactor phase: extract CSV builder", "Lint and final test run"],
  "progress_pct": 60,
  "output_summary": "Endpoint skeleton working. Test coverage at 85%. Currently refactoring CSV builder into separate module.",
  "files_touched_so_far": ["src/export/csv.py", "tests/test_csv.py"],
  "stalled_at": null,
  "last_activity": "2026-06-03T15:12:00Z",
  "warnings": []
}
```

## Field Definitions

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `task_id` | string | ✓ | Matches plan task ID |
| `agent_id` | string | ✓ | Subagent identifier |
| `status` | enum | ✓ | One of: `in_progress`, `completing`, `stalled` |
| `phase` | string | ✓ | Current execution phase (e.g., `red`, `green`, `refactor`, `implementation`, `testing`) |
| `current_step` | string | ✓ | Human-readable description of what the subagent is doing right now |
| `steps_completed` | array | ✓ | List of completed logical steps |
| `steps_remaining` | array | — | Expected remaining steps (best-effort estimate) |
| `progress_pct` | int | — | 0-100 estimate. Optional; omit if not meaningful. |
| `output_summary` | string | ✓ | 1-2 sentence summary of work done so far. Compact, actionable. |
| `files_touched_so_far` | array | ✓ | Files modified up to this point. Used for early conflict detection. |
| `stalled_at` | string | — | ISO timestamp if subagent detects it's stuck. Null otherwise. |
| `last_activity` | string | ✓ | ISO timestamp of last meaningful action. Coordinator uses this for stall detection. |
| `warnings` | array | — | Any issues the subagent has encountered but hasn't blocked on (e.g., "deprecation warning on csv module") |

## When to Write

The subagent MUST write progress at these checkpoints:

| Trigger | Minimum interval |
|---------|-----------------|
| After completing a TDD phase (RED→GREEN→REFACTOR) | Every phase transition |
| After writing a significant chunk of code (>50 lines) | ~2 minutes |
| When switching between files | ~2 minutes |
| When detecting a potential stall | Immediately |
| Before starting the final cleanup/test run | Once |

Do NOT write progress more frequently than every 60 seconds — file I/O overhead should not dominate the task.

## Coordinator Consumption

### During normal execution (Phase 2-3)

The Coordinator reads `_progress.json` to:
- Track `last_activity` for stall detection (5-minute silence rule)
- Read `files_touched_so_far` for early conflict detection (before subagent completes)
- Get `output_summary` for user-facing progress reporting

### During stall/timeout diagnosis (Phase 2a)

When a subagent times out or stalls:
1. Read `_progress.json` for `current_step` and `steps_completed`
2. Check `files_touched_so_far` against other in-flight tasks for emerging conflicts
3. Use `output_summary` to determine failure class:
   - No progress in 5 minutes + `stalled_at` set → `stall`
   - Progress moving but exceeded deadline → `timeout`
   - `warnings` contains environment errors → `env_error`
4. Preserve `_progress.json` alongside retry budget tracking for the backup Coordinator

### During Coordinator handoff

When a backup Coordinator takes over (see `coordinator-handoff-protocol.md`):
1. Read `_progress.json` to understand partial work state
2. `steps_completed` helps the backup avoid re-doing work
3. `files_touched_so_far` feeds into the pre-dispatch validator for remaining tasks
4. If `status: completing`, the subagent may be near completion — give it extra time before killing

## Example Timeline

```
T=0:00   Subagent dispatched. No progress file yet.
T=1:30   RED phase complete. Writes _progress.json:
           phase=red, steps_completed=["RED: 3 failing tests"],
           steps_remaining=["GREEN: implement", "REFACTOR: cleanup"],
           progress_pct=25, files_touched_so_far=["tests/test_csv.py"]

T=3:00   GREEN phase complete. Updates _progress.json:
           phase=green, steps_completed=["RED done", "GREEN: all 3 pass"],
           progress_pct=65, files_touched_so_far=["src/export/csv.py", "tests/test_csv.py"]

T=5:30   REFACTOR in progress. Updates _progress.json:
           phase=refactor, current_step="Extracting CSV builder",
           progress_pct=85

T=7:00   Coordinator reads _progress.json: last_activity=5:30 → 90s ago, no stall.
T=9:00   Coordinator reads: last_activity=5:30 → 210s ago, approaching 5min threshold.
           Sends diagnostic ping.

T=12:00  Subagent completes. Writes <task_id>.json (completion artifact).
           _progress.json remains on disk for audit trail.
```

## When NOT to Write

- Tasks expected to complete in under 60 seconds
- Purely mechanical tasks (file rename, single-line fix) — completion artifact is sufficient
- If the subagent environment cannot write to `.hermes/state/` — report as `env_error` immediately

## Relationship to Completion Artifact

`_progress.json` is an intermediate artifact. `<task_id>.json` is the authoritative completion record. Upon task completion, the subagent writes `<task_id>.json` and leaves `_progress.json` unchanged for audit purposes.

If `<task_id>.json` says `status: complete` but `_progress.json` says `progress_pct: 65`, trust `<task_id>.json` — the subagent may have stopped updating progress near completion.
