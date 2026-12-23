# Task Plan Template

> Execute one bounded task at a time. Review each task or lawful review batch before it counts as complete. Run final verification before completion claims.
> Name the task type truthfully, record why TDD is waived or not applicable whenever that happens, and do not split tasks so finely that review cost becomes structurally misleading.

## Status
Use the shared `Compact status block` from `workflow-shared-references/references/shared-status-templates.md`.
Set:
- `route: <lean | full>`
- `phase: planning`
- `active: <first task id | first review batch id | planning_gate | none>`
- `blocked_by`: use the shared canonical enum; common planning values include `missing_decision`, `superseded_packet`, `review_remap_required`, and `env_issue`
- `next: <explicit next step>`

When packet basis, plan basis, or review lineage is conflicted, prefer the shared `Resume conflict compact block` first.
Resume-conflict planning skeleton:
```text
route: <lean | full>
phase: planning
active: <planning_repair | packet_repair>
resume_state: <gate_repair_required | lineage_conflict>
canonical_artifact: <approved spec | task plan>
canonical_revision: <current canonical revision>
approval_state: <current | stale | reapproval_required | not_applicable>
superseded_artifact: <prior plan or packet>
superseded_revision: <prior revision or none>
reviewed_revision: <reviewed revision or none>
current_revision: <current working revision>
packet_readiness: <ready | needs_repair | unknown>
evidence_status: <not_applicable | mixed | missing>
blocked_by: <superseded_packet | review_remap_required | missing_decision | env_issue>
next: <explicit planning repair step>
```

## Source
- approved spec: <path or summary | user-provided canonical input>
- approved_revision: <revision or summary pointer when relevant>
- in-scope objective: <brief summary or direct user wording>
- canonical_input_mode: <adopted | normalized | synthesized>
- canonical_input_notes: <what was accepted directly vs minimally added>

## Accepted Basis (plan-level, not reviewer self-report)
- approved_by / implementer_id: <accepted authority and distinct implementation identity; preserve revision/approval on resume>
- acceptance_criteria: <complete array of {id, text, source_ref}; original request/issue/confirmation references>
- assumptions: <derived interpretation and unconfirmed premises, separate from accepted requirements>
- verification_scope: <packages[{id, command, cwd, test_root}], workspace{command, cwd}, cross_package_checks[{id, ac_ids, command, optional cwd}]>

Use full directory discovery for each affected package and root workspace; selected modules/nodeids/filters cannot certify whole scope. Cwd is safe and candidate-contained (workspace stays at root), and test_root is cwd-relative. Match actual command/cwd and independently collected passing IDs; differently configured cross checks need their own executed reports. Derive this scope from accepted requirements/tasks, not from whichever reports happened to pass.

Retain a distinct real historical baseline before current/workspace captures, with execution ID/timestamps, candidate/dependencies, native argv/cwd, machine IDs/outcomes and raw output/digest. Compare prior passing IDs, disclose historical failures, and never copy current as baseline or rewrite history/dependencies.

## Lineage
- plan_revision: <current revision when relevant>
- supersedes: <prior plan/task packet or none>
- packet_basis_revision: <spec/plan revision authorizing current dispatch>

## Review Strategy
- review_mode: <per_task | batched>
- batching_reason: <required when batched>
- shared_acceptance_basis: <required when batched>
- review_boundary_rule: <what is reviewed together and why>

For a critical journey split across tasks, name its overall AC and one accountable owner, its business terminal-state readback and applicable strongest invariant counterexample (or existing execution reference). User-facing acceptance records starting state, success recognition and error recovery; artifacts support the observations, not substitute for them.

## Task List

### T1
```text
Task
- id: T1
- type: <code | data | config | runbook | release | verification | e2e>
- objective: <brief objective>
- scope: <files/modules/areas>
- checks: <required checks>
- packet_readiness: <ready | needs repair | not applicable when only planning>
- tdd: <required | waived | not applicable>
- tdd_reason: <required when waived or not applicable>
- review_boundary: <task | RB1>
- next: <explicit next step>
```

### T2
```text
Task
- id: T2
- type: <code | data | config | runbook | release | verification | e2e>
- objective: <brief objective>
- scope: <files/modules/areas>
- checks: <required checks>
- packet_readiness: <ready | needs repair | not applicable when only planning>
- tdd: <required | waived | not applicable>
- tdd_reason: <required when waived or not applicable>
- review_boundary: <task | RB1>
- next: <explicit next step>
```

## Optional Review Batches

### RB1
```text
Review batch
- id: RB1
- included_tasks: <T1, T2, ...>
- shared_objective: <brief objective>
- shared_acceptance_basis: <acceptance slice>
- reviewed_scope: <coherent change set summary>
- definition_of_done: <batch boundary done condition>
- checks: <batch-level checks if any>
- next: <explicit next step>
```

Rule:
- keep tasks small enough to review cleanly
- keep task granularity large enough that review cost does not become structurally distorted
- if a task packet survives replanning, revalidate its `packet_basis_revision` before dispatch
- use a review batch only when it preserves truthful acceptance, quality, rollback, and resume boundaries
