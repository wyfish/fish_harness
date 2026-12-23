# Coordinator Handoff Protocol

When a multi-agent Coordinator session is interrupted (disconnection, timeout, crash), a backup Coordinator can resume without losing work. This protocol defines the exact recovery steps.

## When Handoff Triggers

- Coordinator session terminated unexpectedly (not a planned pause)
- User switches to a backup session and says "resume coordination"
- The plan's `backup_coordinator` metadata field names a replacement
- `plan.json` exists at `.hermes/state/plan.json` but no active Coordinator is known

## Pre-Handoff: Coordinator Preparation (before any dispatch)

Every Coordinator MUST include in `plan.json`:

```json
{
  "route": "lean",
  "backup_coordinator": "Agent-0-backup",
  "coordinator_session_id": "sess_abc123",
  "created_at": "2026-06-03T10:00:00Z",
  "tasks": [...]
}
```

Fields:
- `backup_coordinator`: identifier for the backup agent (or "human" if none designated)
- `coordinator_session_id`: unique ID for the originating Coordinator session
- `created_at`: ISO timestamp for staleness detection

## Handoff Step-by-Step

### Step 1: Load and Validate Plan State

```
cd <project-root>
cat .hermes/state/plan.json
```

Verify:
- `plan.json` is valid JSON
- `coordinator_session_id` differs from the current session (confirms it's a handoff, not a duplicate)
- `created_at` is within 24 hours (stale plans >24h should be re-planned)

### Step 2: Inventory Task States

For every task in the plan, check the state directory:

```
.hermes/state/tasks/<task_id>.json          # completion artifact
.hermes/state/tasks/<task_id>_retry.json    # retry budget tracking
```

Classify each task:

| State File Found | Status | Action |
|-----------------|--------|--------|
| `<task_id>.json` with `status: complete` | COMPLETE | No action needed. Preserve artifact. |
| `<task_id>_retry.json` with `attempts_remaining > 0` | IN_FLIGHT_RETRY | Read last failure class. Apply retry policy (wait for backoff timer, then redispatch). |
| `<task_id>_retry.json` with `attempts_remaining == 0` | RETRY_EXHAUSTED | Escalate to human. Do NOT retry unless root cause is identified and fixed. |
| Neither file exists | NOT_STARTED | Dispatch normally. |
| `<task_id>.json` with `status: timed_out` or `status: stalled` | FAILED_NO_RETRY | Check retry budget. If budget remains, redispatch with same scope. |

### Step 3: Check Circuit State

Read any `<task_id>_retry.json` for `phase_circuit_state`:

- If `phase_circuit_state: CLOSED` → proceed to Step 4
- If `phase_circuit_state: HALF_OPEN` → block remaining tasks in this phase. Report. Get human review.
- If `phase_circuit_state: OPEN` → block ALL remaining tasks. Report. Re-plan.

If circuit is HALF_OPEN or OPEN, the backup Coordinator MUST NOT dispatch any task in the affected phase until the root cause is understood and fixed.

### Step 4: Reconcile Concurrency

Determine which tasks were in-flight when the original Coordinator was interrupted:

1. Tasks with `_retry.json` but NO `<task_id>.json` were dispatched but didn't complete
2. Tasks with `<task_id>.json` `status: complete` are done
3. Tasks with neither file were never dispatched

For in-flight tasks:
- If `_retry.json` `attempts_remaining > 0`: redispatch using original goal + context from `plan.json`
- If no `_retry.json` exists but task was marked in-flight: treat as NOT_STARTED (worst case safe)

### Step 5: Re-Dispatch or Merge

After reconciliation:

1. **Completed tasks**: merge their evidence into the backup Coordinator's state. Load `<task_id>.json` artifacts.
2. **In-flight retry tasks**: apply retry policy. If backoff timer has elapsed, re-dispatch with original packet.
3. **Not-started tasks**: pre-dispatch validation (`pre_dispatch_validator.py`), then dispatch.
4. **Depends_on tasks**: only dispatch when all dependencies are COMPLETE.

### Step 6: Update Plan Metadata

After handoff, update `plan.json`:

```json
{
  "backup_coordinator": "Agent-0-backup",
  "coordinator_session_id": "sess_def456",
  "handoff_from": "sess_abc123",
  "handoff_at": "2026-06-03T11:30:00Z",
  "handoff_reason": "original coordinator disconnected"
}
```

This preserves the handoff lineage so a third Coordinator can resume from the second if needed.

## Conflict Detection During Handoff

If file surfaces or state artifacts conflict after handoff:

| Conflict | Resolution |
|----------|------------|
| Two completed tasks wrote to the same file | Re-run `pre_dispatch_validator.py` on completed tasks. If overlap found, review both artifacts manually before merge. |
| Retry budget tracking disagrees with completion status | Trust completion status. If `<task_id>.json` says complete but retry says exhausted, the task completed on the last attempt. |
| Circuit state is HALF_OPEN but only 1 task failed | Recalculate: circuit HALF_OPEN requires 2 consecutive exhausted retries in the SAME phase. If only 1, downgrade to CLOSED. |
| Plan version mismatch (plan.json was updated mid-handoff) | If plan `version` field exists and is higher than what backup expected, re-read plan.json and restart handoff from Step 1. |

## Emergency: No Backup Coordinator Designated

If `backup_coordinator: null` and the Coordinator is interrupted:

1. Any available agent can claim the plan by running Step 1-2
2. Report: "No backup Coordinator designated. Agent <id> assuming coordination."
3. Update `plan.json` with new `coordinator_session_id`
4. Proceed with Step 3-6 normally

## Pitfalls

1. **Re-dispatching already-completed tasks.** Always check `<task_id>.json` status before re-dispatching. "Complete" is authoritative over "in-flight" assumptions.

2. **Ignoring circuit state during handoff.** If the original Coordinator's circuit was HALF_OPEN, the backup inherits that state. Don't reset the circuit just because the Coordinator changed.

3. **Stale plan after long interruption.** If `plan.json` `created_at` is >24 hours old, the codebase may have changed. Re-validate the plan against current repo state before dispatching.

4. **Two backups racing for coordination.** If two agents both run handoff simultaneously, the first one to update `plan.json` `coordinator_session_id` wins. The second should detect the mismatch and yield.

5. **Partial writes to `<task_id>.json`.** If a subagent was writing its completion JSON when the Coordinator was interrupted, the file may be truncated or malformed. Validate JSON with `json.loads()` before trusting it. If invalid, treat as NOT_STARTED.

## Automatic Failover (v3.4.2, ARCHIVED)

> **ARCHIVED (2026-08-20 triage): the scripts this section and "Durable Coordinator
> Failover" below depend on (`coordinator_heartbeat.py`, `durable_coordinator.py`,
> `setup_watchdog.py`) were archived to `autonomous-multi-agent/scripts/archive/`
> because they assumed an async long-running multi-process runtime; Hermes
> `delegate_task` is synchronous and parent-coordinated. The text below is kept as a
> historical design record only — do NOT install these crons or expect these scripts
> on PATH. Coordinator death recovery today = the manual Per-Phase Recovery Playbook
> at the end of this document, applied by a human- or cron-triggered resume session
> via `engineering-workflow-router` Resume Mode. See also
> `cross-session-persistence.md` in `autonomous-multi-agent/references/`.**

Instead of waiting for manual intervention, the coordinator heartbeat system can trigger automatic failover:

### Cronjob Watchdog Setup
```bash
# Run every 2 minutes — detects silent coordinator death
*/2 * * * * cd /path/to/project && python3 autonomous-multi-agent/scripts/coordinator_heartbeat.py check --auto-takeover
```

### Failover Conditions
The `check --auto-takeover` flag triggers handoff when ALL of:
1. `plan.json` exists and `coordinator_session_id` is set
2. Coordinator's last heartbeat > 5 minutes ago (configurable: `--max-silence 300`)
3. `backup_coordinator` is designated in plan.json
4. No other agent has already claimed coordination (checks `coordinator_session_id` hasn't changed)

### Failover Actions
1. Log: "Auto-failover: Coordinator <old_id> unresponsive. Backup <new_id> assuming control."
2. Update `plan.json`: new `coordinator_session_id`, preserve `backup_coordinator`
3. Run orphan detection (scan tasks/ for incomplete tasks with stale heartbeats)
4. Re-dispatch orphaned tasks
5. Resume pipeline from `last_checkpoint_phase`

### Preventing Split-Brain
- File lock (`.hermes/state/coordinator.lock`) with TTL prevents two coordinators running simultaneously
- Lock acquired before updating plan.json; released after phase completion
- If lock acquisition fails, another coordinator is already active — yield and log

## Durable Coordinator Failover (v3.4.2+)

**This section supersedes the basic automatic failover above with lease-lock based durability.**

The durable failover system uses three components working together:

| Component | Script | Role |
|-----------|--------|------|
| Lease Lock | `durable_coordinator.py` | File-based lock with TTL — prevents split-brain |
| Heartbeat + Renewal | `coordinator_heartbeat.py --renew-lease` | Interactive Coordinator renews lease every 30s |
| Watchdog Cron | `coordinator_heartbeat.py check --auto-takeover` | Detects lease expiry → auto-takeover |

### Architecture

```
Interactive Coordinator (Hermes session)
    │
    ├── acquire lock: durable_coordinator.py acquire --session-id X --ttl 600
    │
    ├── every 30s: coordinator_heartbeat.py emit --renew-lease
    │       │
    │       └── updates coordinator.lock lease_until
    │
    └── on exit: durable_coordinator.py release --session-id X

Cron Watchdog (every 2 min)
    │
    └── coordinator_heartbeat.py check --auto-takeover
            │
            ├── lease not expired → silent (Coordinator alive)
            │
            └── lease expired → durable_coordinator.py takeover:
                    ├── Acquires takeover lock (prevents split-brain)
                    ├── Scans orphan tasks (incomplete + planned-but-no-JSON)
                    ├── Writes recovery plan → coordinator_recovery.json
                    └── Reports: "Pipeline needs resumption"
```

### Setup (one-time)

```bash
# 1. Install the watchdog cron (run inside Hermes session, or via system crontab)
python3 autonomous-multi-agent/scripts/setup_watchdog.py install

# 2. At pipeline start, initialize the Coordinator with durable lock:
python3 autonomous-multi-agent/scripts/setup_watchdog.py coordinator-init --session-id sess_abc

# 3. Check status any time:
python3 autonomous-multi-agent/scripts/setup_watchdog.py status
```

### Recovery After Coordinator Death

When the watchdog detects a dead Coordinator:

1. `coordinator_recovery.json` is written to `.hermes/state/`
2. The recovery plan contains:
   - `dead_session_id` / `dead_last_phase` — what died
   - `orphan_tasks` — list of tasks that were in-flight
   - `action` — `recover_and_resume` or `cleanup_only`

3. To resume:
   - Start a new Hermes session
   - Load the recovery plan: `cat .hermes/state/coordinator_recovery.json`
   - Re-dispatch orphan tasks using the original plan from `plan.json`
   - Continue from `dead_last_phase`

### Key Design Decisions

- **Watchdog only TAKES OVER — it does NOT auto-resume.** The takeover writes a recovery plan. A human (or a separate "resume" cron job) must read it and re-dispatch. This is intentional: fully automatic pipeline resumption risks cascading failures from a misdiagnosed death.
- **Lease TTL > watchdog interval.** Default: TTL=600s (10min) watchdog=120s (2min). The lease must outlive 2-3 watchdog cycles to prevent false-positive takeovers during brief network blips.
- **Takeover lock is long-lived.** TTL=1800s (30min) gives ample time for a human to notice and resume. If nobody resumes within 30min, the lock expires and the watchdog can re-trigger.
- **Split-brain prevention is deterministic.** Only one process holds the lock. The atomic file write (tmp → replace) ensures no partial writes. If two processes race, the first to write the lock wins; the second sees `session_id` mismatch and yields.

## Per-Phase Recovery Playbook

When a coordinator session dies mid-pipeline, the backup coordinator resumes at the earliest incomplete phase. Each phase has specific state to check:

| Phase | State to Check | Recovery Action |
|-------|---------------|-----------------|
| **Phase 1 (Plan)** | `plan.json` exists with `tasks` | If missing: re-run task-planning. If exists: validate DAG, skip to Phase 2. |
| **Phase 2 (Spawn)** | `<task_id>.json` per task | For each task: if `NOT_STARTED` or `IN_PROGRESS` with stale heartbeat → re-dispatch. If `COMPLETE` → skip. |
| **Phase 3 (Collect)** | All `<task_id>.json` present | Read each. If any missing → treat as `IN_PROGRESS` → re-dispatch. Cross-check `changed_files` for overlap. |
| **Phase 4 (Review)** | `.hermes/state/reviews/<id>.json` | If missing: re-run independent-review → dual-review. If stale fingerprint → re-freeze candidate → re-review. |
| **Phase 5 (Dependencies)** | `plan.json` dependency tasks, `<dep_id>.json` | If dependency `COMPLETE` → dispatch dependent. If dependency `FAILED` → escalate. |
| **Phase 6 (Verify)** | `.hermes/state/verification.json` | If missing: re-run green_contract_validator + archive_ledger. If present: validate against current HEAD. |

### Recovery Decision Tree
```
Has plan.json? ──No──▶ Re-run Phase 1 (task-planning)
  │
  Yes
  │
  All tasks COMPLETE? ──No──▶ Missing/STALLED tasks → re-dispatch (Phase 2)
  │
  Yes
  │
  Review evidence present? ──No──▶ Re-run Phase 4 (independent-review + dual-review)
  │
  Yes
  │
  Verification present? ──No──▶ Re-run Phase 6 (final-verification)
  │
  Yes
  │
  ▶ Report: "Pipeline complete. All gates passed."
```
