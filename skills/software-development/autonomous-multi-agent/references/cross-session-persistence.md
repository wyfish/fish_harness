<!-- TRIAGED 2026-08-20: sections of this document reference orchestration scripts
(dynamic_orchestrator / coordinator_heartbeat / message_bus / state_store / etc.) that were
archived or deleted in the orchestration-script triage. Historical reference only; the active
control-plane scripts are plan_guardrail, pre_dispatch_validator, dependency_resolver,
review_batcher, context_compactor, daily_log, plan-md-to-json. See SKILL.md. -->

# Cross-Session Persistence & Durable Coordinator

On-demand reference. Loaded when a pipeline spans multiple sessions or the
interactive Coordinator may die mid-run. The plan and task artifacts in
`.hermes/state/` serve as the persistence layer.

## Checkpoint Protocol

1. **Plan checkpoint:** `plan.json` includes `coordinator_session_id`,
   `backup_coordinator`, and `last_checkpoint_phase`. On resume,
   `engineering-workflow-router` reads plan.json to determine where to re-enter.

2. **Task checkpoints:** Subagents write periodic progress to
   `.hermes/state/tasks/<task_id>_checkpoint.json`:
   ```json
   {
     "task_id": "T1",
     "phase": "implementing",
     "last_heartbeat": "2026-07-31T10:30:00Z",
     "files_touched": ["src/export/csv.py:42"],
     "tests_passing_so_far": 5
   }
   ```

3. **Orphan detection:** On coordinator resume, scan `.hermes/state/tasks/` for
   tasks with `status != "complete"` and `last_heartbeat` older than 15 minutes.
   Re-dispatch orphaned tasks.

4. **Review evidence persistence:** Independent review findings in
   `.hermes/state/reviews/<task_id>.json` survive session interruption. On
   resume, check candidate fingerprint against current HEAD — if match, reuse
   evidence. If mismatch, re-dispatch.

## Resume Procedure

```text
1. Load engineering-workflow-router (Resume Mode)
2. Check .hermes/state/plan.json for coordinator_session_id
3. If plan.json exists but coordinator session is dead:
   a. Scan tasks/ for incomplete tasks (checkpoint age > 15min)
   b. Re-dispatch orphaned tasks
   c. Resume from earliest unresolved phase
4. If plan.json with current coordinator_session_id:
   a. Collect completed task JSONs
   b. Resume from next incomplete phase
```

## Durable Coordinator (v3.4.2+)

The interactive Coordinator runs in a Hermes session. If that session dies
(crash, disconnect, /new), all in-flight delegate_task subagents are cancelled.
The durable Coordinator system solves this with lease-lock based automatic
failover.

**Three-tier architecture:**

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

**Setup (one-time per project):**
> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

**Recovery after Coordinator death:**
> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

**Key constraint:** The watchdog only DETECTS death and writes a recovery plan.
It does NOT auto-resume the pipeline — that requires a new Coordinator session.
This prevents cascading failures from false-positive death detection. For true
automatic resume, use Hermes Kanban (its dispatcher reclaims stale claims and
re-spawns workers) or a resume cron job — see the `hermes-agent` skill's Kanban
section.

Full protocol: `team-coordination/references/coordinator-handoff-protocol.md` —
"Durable Coordinator Failover" section.
