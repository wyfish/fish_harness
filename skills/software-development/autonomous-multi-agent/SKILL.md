---
name: autonomous-multi-agent
description: "Multi-agent orchestration: plan, dispatch, collect, review, verify."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, multi-agent, orchestration, parallel, persistence]
    related_skills: [claw-inspired-operator, task-planning, subagent-driven-development, team-coordination]
    allowed-tools: []  # optional — restrict subagent toolset; empty = full toolset. Example: [write_file, patch, terminal, read_file]
---

# Multi-Agent Orchestration Control-Plane

## Role

Orchestration control-plane for parallel subagent development. The coordinator decomposes a requirement into a plan, dispatches implementer subagents via `delegate_task`, and drives them through plan → spawn → collect → review → verify. The scripts in this skill are the *deterministic control-plane* around that loop (validation, dependency DAG, conflict detection, liveness, degradation, recovery); they do NOT spawn agents themselves.

**Honest scope:** the test harness validates control-plane behavior only (`control-plane only; no agent spawning`). Live spawning uses actual Hermes `delegate_task` runtime limits. Nested dispatch is allowed while depth remains; explicit leaf/max-depth children cannot redelegate. Joined/background result behavior is determined by runtime/session, not a user-supplied background flag. Parent cancellation can stop the tree. This is a local parent-coordinated control-plane, not a durable distributed async runtime.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

User says "自动使用多代理协作开发这个功能", "用多代理模式做 XXX", "coordinator 模式", or any requirement prefixed with "使用多代理协作". Or: the task involves 2+ clearly independent subtasks that benefit from parallel execution.

## Prerequisites

- Project initialized with `create-hermes-project.sh` (v3.1.0+)
- `delegate_task` tool available; `delegation.max_concurrent_children` ≥ 1 (≥ 2 for actual parallelism)

## Autonomous Pipeline

```
User requirement
  → Phase 1: Plan (spec stub + task decomposition)
  → Phase 2: Spawn (parallel implementers via delegate_task)
    → sub-stages: timeout/retry, conflict detection, message bus,
      graceful degradation, predictive recovery (see references/)
  → Phase 3: Collect (read task JSONs, cross-check file surfaces)
  → Phase 4: Review (independent-review + dual-review)
  → Phase 5: Dependency tasks
  → Phase 6: Verify (final-verification L2/L3)
```

## Task State Machine

Every task follows an explicit state machine (NOT_STARTED → IN_PROGRESS → COMPLETE / STALLED / FAILED) with atomic, validated transitions. Full diagram, transition table, and invalid-transition blocks: `references/context-compaction-and-caching.md#task-state-machine`.

## Mandatory Gates (5-Gate Model)

Every autonomous pipeline runs 5 mandatory gates; a FAIL at any gate blocks all downstream phases.

| Gate | Phase | Verdict | On FAIL |
|------|-------|---------|---------|
| **G1: Plan Validity** | 1 | Guardrail checks (cycles, overlap, AC completeness) | Re-plan / adjust scope |
| **G2: Dispatch Safety** | 2 | Pre-dispatch validator passes | Re-decompose tasks |
| **G3: Implementation Evidence** | 3 | Completion JSON with valid evidence | Re-dispatch failed tasks |
| **G4: Review Quality** | 4 | independent-review + dual-review PASS | Fix, re-review |
| **G5: Goal Satisfaction** | 6 | Final-verification maps AC→evidence | Continue loop / escalate |

**Goal-driven continuation (G5 is the only looping gate):** if `.hermes/state/goal.json` exists and the goal is not satisfied, resume via `engineering-workflow-router` Resume Mode at the earliest unresolved gate. Safety caps: max 8 continuations, repeated non-progress stops at 2, `needs_user_input` always stops. (goal_evaluator.py was deleted in the 2026-08-20 triage; continuation decisions are made by the operator.) Full verdict mapping and loop flow: `references/phase-6-goal-continuation.md`.

## Execution

### Phase 1: Plan

1. Load `claw-inspired-operator` → route (typically lean) → lean spec stub → `task-planning` → multi-agent plan.
2. Each task: `id`, `objective`, `type`, `owner_id`, `parallel_eligible`, `depends_on`, `files`, `acceptance`, `tdd_status`, `done_definition` + optional `role`.
3. Persist `.hermes/state/plan.json` with `coordinator_session_id`, `backup_coordinator`, `cost_budget`, `plan_revision`.
4. Typed edges, plan guardrail, handoff validation, revision rules, decomposition rules: `references/typed-edges-and-guardrail.md`.
5. Dependency resolution (DAG topological sort, cycle detection, dynamic orchestration): `references/phase-1-dependency-and-orchestration.md`.

### Daily Work Log

Two-tier memory between ephemeral session_search and permanent memory. `daily_log.py record|auto|load|summary|query|cleanup`; the planner auto-loads today's log on resume for same-day context.

Keep units separate: `auto` records `token_usage.total` as `usage_tokens`, never money. `record --usage-tokens 100` records usage; monetary input uses `--cost 1.25 --cost-unit currency --cost-currency USD --cost-basis 'provider invoice'`. `auto` accepts those same explicit `cost*` fields in task JSON. These are caller-reported amounts/provenance (`cost_status: REPORTED`), not authenticated provider billing. Existing `--cost` and scalar fields remain readable; missing currency/unit/basis is `UNVERIFIED`, not billed money. No price is inferred and historical logs are not converted. Summary groups reported amounts by currency/unit/basis; missing or mixed amounts leave `total_cost: null`, not zero.

### Phase 2: Spawn

0. **Tier-1 plan onboarding (if plan is markdown):** convert `plan.md` → `plan.json` and run the pre-dispatch safety chain before any subagent spawn:
   ```
   python3 plan-md-to-json.py .hermes/state/plan.md -o .hermes/state/plan.json
   bash dispatch-check.sh .hermes/state/plan.json        # guardrail + conflict check
   ```
   `plan-md-to-json.py` parses the conventional `### T<n>` task-plan markdown (objective/files/checks/tdd/done/next + `## 依赖与并行` section) into the plan.json schema consumed by the control-plane scripts. `dispatch-check.sh` chains `plan_guardrail.py check` + `pre_dispatch_validator.py` and fails closed (exit 1) on any BLOCKER — e.g. parallel_eligible tasks sharing a file surface. Optional `--log "TASK VERDICT [p1,p2]"` records a daily_log entry. Fix plan issues before spawning, then re-run.

1. **Context compaction check (MANDATORY):** `context_compactor.py check` before dispatch uses static/fallback estimates, not verified provider limits. Before message replacement persist full raw/restored history and canonical authority/candidate/FAIL/blockers/next via the archive API/CLI; unsafe persistence or disabled note returns lossless input. Read hash-checked history before gate decisions. This pack file utility does not replace Hermes native compression. Details: `references/context-compaction-and-caching.md`.
2. **One pre-dispatch safety chain per unchanged plan:** Markdown conversion + `dispatch-check.sh` above already runs guardrail/validator; do not call the same validator again. JSON plans use `dispatch-check.sh <plan.json>` once. Fail closed on BLOCKERs; rerun only after changed inputs/repair.
3. Dispatch via `delegate_task(tasks=[...])` (parallel). Dispatch rules, allowed-tools policy, and the canonical completion JSON: `references/subagent-protocol.md`.
   - **Delivery follows actual runtime policy:** no explicit background parameter is provided by `delegate_task`. If it returns a background handoff, results arrive between parent turns; finish independent work then end the turn for delivery. Joined sessions return results in the call. While children run, do useful non-conflicting work in the parent: plan the NEXT wave, run its canonical `dispatch-check.sh` chain once, or prepare review packets. When a result arrives, run the normal Phase 3 collect + cross-check (`changed_files` disjointness) — background dispatch changes WHEN you collect, not HOW. Never let a background task's file surface overlap work you do in the parent while it runs.
4. **Wave dispatch (when task count > `delegation.max_concurrent_children`):** compute the phase/batch schedule with `dependency_resolver.py schedule --max-concurrent <N>` (set `<N>` to the runtime's `delegation.max_concurrent_children`), then dispatch ONE wave at a time — `delegate_task(tasks=[...])` → collect + cross-check `changed_files` → next wave. Never submit a single batch larger than the runtime cap. (Cycle detection lives in `plan_guardrail.py`; `dependency_resolver.py validate` is the schedule input — run guardrail first, then schedule.)

Sub-stages (load on demand; timeout/retry is handled by the parent via `delegate_task` re-dispatch):

| Sub-stage | Reference |
|-----------|-----------|
| Timeout/Retry/Circuit Breaker | parent-side re-dispatch; archived script: `scripts/archive/` |
| Runtime Conflict Detection | `pre_dispatch_validator.py` is the spawn-time BLOCKER authority (files/db/api/fixtures, all pairs) + parent `changed_files` cross-check; `plan_guardrail.py` overlap is a plan-time WARNING only (2026-08-22 dedup: single BLOCKER authority per fault class) |
| Real-Time Message Bus | **archived** (no pack-owned async message bus; runtime delivery is session-dependent) |
| Graceful Degradation | **archived** (parent decides re-dispatch/scope-cut) |
| Predictive Recovery | **archived** |

**Phase depth guidance:** for 2-task features, skip dependency resolution and batch review. Match depth to complexity.

Task COMPLETE is an implementation checkpoint only; it cannot project PASS onto review/verification gates. Validate returned refs and replay claims before accepting evidence. Route stages/gates/minimums come from `workflow-shared-references/references/route-contracts.json`; the orchestration safety gates do not replace them.

### Phase 3: Collect

Read `.hermes/state/tasks/<task_id>.json` → cross-check `changed_files` (NO overlap). Aggregate token usage separately from monetary cost. Compare a `cost_budget` only with matching explicit unit/currency/basis; unknown amounts/prices remain UNKNOWN and require coordinator escalation, not token-to-currency conversion. This budget/circuit-breaker is a coordination protocol, not a provider-enforced hard cap. (Runtime-conflict and cross-task validation scripts were archived in the 2026-08-20 triage; overlap checking is covered by the pre-dispatch validator + parent-side `changed_files` cross-check.)

### Phase 4: Review

Standard: `independent-review` (a)(b)(c)(d) → `dual-review` → verdicts to `.hermes/state/reviews/`. Batch mode (2+ disjoint implementation-COMPLETE tasks; savings estimates are not measured real token reductions):
```
python3 review_batcher.py check --tasks-dir .hermes/state/tasks   # eligibility
python3 review_batcher.py estimate --tasks-dir .hermes/state/tasks  # savings estimate
python3 review_batcher.py batch --tasks-dir .hermes/state/tasks --output-dir .hermes/state/reviews
```
See `references/phase-4-batch-review.md`.

### Phase 5: Dependency Tasks

Execute `depends_on` tasks after all dependencies complete AND are reviewed.

### Phase 6: Final Verification

`final-verification` → map AC→evidence → green contract → COMPLETE / NOT YET COMPLETE. (Goal-continuation scripting was archived in the 2026-08-20 triage; continuation decisions are made by the operator via `engineering-workflow-router` Resume Mode.)

## Cross-Session Persistence

Pipelines can span sessions; `.hermes/state/` is the persistence layer. Checkpoint protocol, resume, and lease-lock Coordinator death-detection (detect + recovery plan; resume is human- or cron-triggered, NOT automatic): `references/cross-session-persistence.md`.

Archive rationale and historical script inventory are on-demand detail:
`references/context-compaction-and-caching.md#historical-script-triage`.
Archived scripts are reference-only, not exercised by the pack audit.

## Result Caching

Cache is advisory, not accepted task/review truth. Reuse only after current canonical whole-tree candidate fingerprint (not HEAD), plan/packet/acceptance, command/output content, workspace/environment and required gate coverage are revalidated. No automatic general cache service is promised. Green schema-2 cache keys bind content/candidate/command/workspace/environment, but all on-disk caches are advisory hints only: they never authorize skipping replay. Every workspace report is reread and actually replayed on every invocation, including when matching schema-2 keys exist. Only already-executed results within one invocation may be reused; legacy entries cannot grant acceptance. This is not a new secret/signing-key or identity-authentication mechanism. TTL expiry, restart or candidate/binding drift requires fresh validation, not timestamp renewal. Resume via `engineering-workflow-router` at the earliest unresolved gate; missing/stale independent review returns to its corresponding independent-review prerequisite, never directly dual-review. Preserve exact authority/approval revision, candidate, FAIL history, blockers and next; task COMPLETE is no release/acceptance proof. `references/context-compaction-and-caching.md` documents these same rules and the lossless archive/recovery API.

## Pitfalls

1. **Over-decomposition.** 2-3 substantial tasks, not 7 microtasks.
2. **Subagent context amnesia.** Put everything in `goal` + `context` — absolute paths only.
3. **File surface overlap.** Pre-dispatch validator catches static overlaps. Verify disjointness.
4. **Phase inflation.** 2-task features: skip dependency resolution and batch review — match depth to complexity.
5. **Coordinator interrupted.** Ensure plan.json captures the plan; resume via `engineering-workflow-router` Resume Mode.
6. **Inconsistent completion JSON.** Subagents write `"completed"` instead of `"complete"`. Paste the canonical format into every subagent's `context`; validate fields post-collection.
7. **Session boundary data loss.** Always persist to `.hermes/state/` — never trust in-memory state across sessions.

## Do Not

- Dispatch more parallel tasks than max_concurrent_children
- Let subagents sharing file surfaces run in parallel
- Skip independent-review or dual-review
- Spawn subagents before a complete plan exists
- Ignore timeout/stall signals or circuit breaker trips
- Use all pipeline phases for simple tasks

## References

### Scripts (7)
`plan_guardrail.py` (plan checks), `pre_dispatch_validator.py` (conflict types), `dependency_resolver.py` (DAG / wave schedule), `review_batcher.py` (batch review), `context_compactor.py` (compaction), `daily_log.py` (work log), `plan-md-to-json.py` (plan.md → plan.json). Retained after the 2026-08-20 triage; archived/deleted scripts live in `scripts/archive/` (see triage note above).

### Protocol & Guardrail
- `references/subagent-protocol.md` — dispatch rules, allowed-tools, completion JSON
- `references/typed-edges-and-guardrail.md` — typed edges, plan guardrail, revisions
- `references/context-compaction-and-caching.md` — compaction, caching, task state machine

### Phase Reference Docs
- `references/phase-1-dependency-and-orchestration.md`
- `references/phase-4-batch-review.md`
- `references/live-e2e-acceptance.md` — repeatable live fan-out acceptance recipe
- `references/cross-session-persistence.md` · `heterogeneous-toolsets.md`

### External
- `team-coordination/references/coordinator-handoff-protocol.md`
- `team-coordination/references/async-task-pattern.md`
