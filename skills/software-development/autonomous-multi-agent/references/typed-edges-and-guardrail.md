<!-- TRIAGED 2026-08-20: sections of this document reference orchestration scripts
(dynamic_orchestrator / coordinator_heartbeat / message_bus / state_store / etc.) that were
archived or deleted in the orchestration-script triage. Historical reference only; the active
control-plane scripts are plan_guardrail, pre_dispatch_validator, dependency_resolver,
review_batcher, context_compactor, daily_log, plan-md-to-json. See SKILL.md. -->

# Typed Edges & Plan Guardrail

## Typed Edges (Graph Engineering P1)

The `edges` array in plan.json defines explicit coordination semantics between tasks:

```json
"edges": [
  {
    "from": "T1", "to": "T2",
    "schema": {"class": "User", "fields": ["id", "email"]},
    "precondition": "T1.tests_passed >= 80%",
    "on_failure": "skip_nonblocking",
    "on_partial": "proceed_with_warning"
  }
]
```

- `on_failure` options: `block` (default), `skip_nonblocking`, `fallback_to_default`, `escalate`, `retry`.
- `skip_nonblocking` is blocked if the downstream task has its own dependents.
- `on_handoff`: runtime hook — `validate_output`, `strip_boilerplate`, `extract_contract`.
- `output_filter`: limit context passed across edge (e.g. `["tests_passed", "changed_files"]`).
- Tasks with `depends_on` but no explicit edge get default `on_failure: block` edges.

## Plan Guardrail (pre-spawn validation)

```bash
python3 autonomous-multi-agent/scripts/plan_guardrail.py check --plan-file .hermes/state/plan.json
```
Checks: plan-structure (cycles, file overlap, orphans, AC completeness, model tiers, handoff hooks) and prompt-injection (injection + injection_semantic).

## Handoff Validation (runtime edge enforcement)

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*
Hooks: `validate_output` (schema + precondition check), `strip_boilerplate`, `extract_contract`.

## Plan Revision Rules

- `plan_revision: 1` on initial creation; increment on every structural plan change (task added/removed, dependency changed, files updated).
- Metadata-only changes (cost_budget adjustment, priority reorder within the same phase) do NOT increment revision.
- All cache entries include `plan_revision` in their `cache_key` — old caches auto-invalidate on revision bump.
- Mid-execution plan change: increment revision, invalidate affected task caches, mark in-flight tasks whose `files` changed as `STALE` → re-dispatch.
- After recovery, compare `plan_revision` in plan.json against the `last_checkpoint_phase` revision. Mismatch = plan changed during outage → re-validate DAG.

## Decomposition Rules

Split at module boundaries; `parallel_eligible=true` only when file surfaces DISJOINT; tasks per phase ≤ `max_concurrent_children`; dependency tasks execute after the parallel phase.
