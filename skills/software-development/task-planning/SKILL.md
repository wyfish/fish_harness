---
name: task-planning
description: "Convert approved spec to small executable tasks, next-step clarity."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, planning, tasks]
    related_skills: [design-spec, dual-review, test-driven-development, subagent-driven-development]
---

# Task Planning

## Role

Convert an approved spec into a compact executable plan.
The plan must be recoverable enough for direct execution or resume.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `shared-packet-minimums.md`
## Enter When

- an approved spec or lean spec stub exists
- lean or full route requires bounded task decomposition or a lawful task stub
- a lightweight plan is needed before execution (supersedes old `writing-plans` skill)

## Process

Before decomposing into task packets:

1. Understand requirements and acceptance intent
2. First test whether user-provided authority is already sufficient
3. Inspect the codebase enough to identify the right files, patterns, and tests
4. Choose an approach that is DRY and YAGNI-compatible
5. Decompose into bounded tasks only where this adds execution truth beyond the user's existing tasking
6. Add exact file paths and concrete checks only where they are missing or need minimal normalization
7. Review whether another controller could derive task packets directly from the saved plan

If the user already supplied a sufficiently explicit plan (acceptance criteria, scope boundaries, exact files, change intent, optionally a task list), adopt their wording as canonical input instead of regenerating a parallel restated plan.

## Must Produce

Each executable task must satisfy the shared packet minimums.
Planning-specific additions per task:
- task type (`code` | `data` | `config` | `runbook` | `release` | `verification` | `e2e`)
- definition of done
- TDD status (`required` | `waived` | `not applicable`)
- TDD reason when waived or not applicable
- review packet split when the planned review would exceed 6 material acceptance criteria, 15 changed files in one component, or a 240-second delegated-review budget

For multi-agent dispatch (when tasks are assigned to different agents), also include:
- owner: `<agent_id>` — the agent responsible for implementation
- parallel_eligible: `true` | `false` — whether this task can execute concurrently with others
- depends_on: `[<task_id>, ...]` — tasks that must complete before this one starts
- reviewer: `<agent_id>` — the agent responsible for dual-review (MUST differ from owner)

For lean spec-lite direct execution, a single task stub is allowed when all are true:
- acceptance basis is already explicit and stable
- one bounded execution unit is enough
- additional task decomposition would mostly restate known facts
- review and final verification can still map the work to clear acceptance and evidence

User-provided authority is already sufficient when the user's input already gives enough truth for lawful dispatch, review, and resume, typically including:
- explicit acceptance criteria or a stable acceptance basis
- explicit scope boundaries or exact files/surfaces
- clear in-scope and out-of-scope statements when that distinction matters
- a concrete change objective
- an existing task list or bounded execution order when decomposition is needed

When this sufficiency holds, planning should adopt that input as the canonical plan basis instead of regenerating a parallel restated plan.
The planner may add only the minimal missing control fields such as task ids, review boundary, TDD status, packet basis reference, or next.

A task stub must still preserve enough truth for dispatch:
- task identity or local target
- acceptance basis reference
- definition of done
- TDD status and reason when needed
- next

When lineage matters, the plan or task packet should also expose enough truth to show:
- current plan revision
- what prior plan or task boundary was superseded
- which spec or plan revision the current execution packet is based on

## Accepted Acceptance and Verification Basis

Preserve the accepted plan's `plan_revision`, `approved_by` (distinct from `implementer_id`) and any explicit `approval_state: approved`. Keep the complete `acceptance_criteria` array of `{id, text, source_ref}` recoverable from original request/issue/confirmation; list assumptions separately. Do not let reviewer-declared IDs or an optional review registry narrow the root accepted set.

Use existing `verification_scope` in this plan, not a new scope service: `packages[]` has unique `id`, full runner `command`, absolute candidate-contained `cwd` and cwd-relative directory `test_root`; `workspace` has full root-discovery `command`/candidate-root `cwd`; `cross_package_checks[]` has unique `id`, accepted `ac_ids`, real supported runner `command` and optional safe `cwd`. Empty cross checks need a genuinely local boundary, not evidence-driven omission. For the pack's current Python adapters, whole scope means pytest directory discovery or unittest `discover` with default `test*.py`, not nodeids, selected modules, or filters. Reports must match the accepted command/cwd and cover independently collected passing IDs; a differently configured cross command needs its own actual report.

Capture an independent real historical baseline before current execution, retaining identity/timestamps, candidate/dependency context, native command/cwd, machine IDs/outcomes and output bytes/digest. History may have different dependencies; do not re-sign it as current, compare current to itself, or silently discard required historical passing IDs. Preserve failed historical results and disclose their scope/environment. Current GREEN dependencies must match the current candidate.

For a split critical journey, retain an overall journey AC and one accountable owner plus terminal-state readback. Select one counterexample by affected state/permission/persistence/retry invariant, or cite an applicable executed test. Include a few user-task observations (starting state, success recognition, error recovery) only when user-facing acceptance needs them.

## Quality Rules

When producing task plans:
- Prefer bounded tasks over broad buckets
- Prefer exact file paths over vague surface names
- Prefer concrete commands/checks over "test it"
- Prefer short complete examples only when they remove ambiguity
- Keep the plan concise unless real design complexity requires expansion
- Preserve only the parts of upstream design that change task boundaries, ordering, checks, rollback shape, or verification
- Do not mirror a long design artifact into a long plan unless that extra detail changes execution truth
- Default to TDD-required for feature, bugfix, and behavior-change tasks unless there is a stated waiver or clear not-applicable reason

## Planning Rules

- confirm the shared dispatch-readiness minimum before publishing a task, task stub, or review batch boundary for execution
- if dispatch readiness is missing, stale, conflicted, or too broad, repair the narrowest readiness fault before issuing the packet
- treat the user's accepted task list, acceptance criteria, scope boundaries, and explicit in/out-of-scope statements as canonical input when they already satisfy the shared packet minimums
- only repair what is actually missing, stale, conflicting, non-canonical, or not dispatchable
- let the approved design drive decomposition only through implementation-relevant axes: module boundaries, sequencing constraints, migration boundaries, rollback boundaries, and verification surfaces
- decompose into bounded tasks only when decomposition adds execution truth rather than ceremonial restatement
- make review expectations explicit; mirror active execution into `todo` when execution will follow
- treat packet readiness as completeness, freshness, and lineage-valid dispatch readiness
- do not decompose so finely that review cost becomes structurally misleading, nor leave review units so broad that one subagent must inspect multiple components or rerun expensive full suites
- when several microtasks belong to one bounded change set with one stable acceptance basis, prefer one batched review boundary over many artificial task-level review stops
- if a parent spec or plan revision changes materially, revalidate previously issued execution packets before dispatch
- default to TDD-required for feature, bugfix, and behavior-change tasks unless there is a stated waiver or clear not-applicable reason

## Review Batching Rule

A `review batch` is allowed for multiple microtasks inside one bounded change set when all are true:
- all microtasks serve the same approved objective or the same narrow acceptance slice
- the work lands on one coherent reviewed surface or one tightly coupled local change set
- acceptance can still be judged truthfully at the batch boundary
- quality can still be judged truthfully at the batch boundary
- splitting into more review gates would mostly add ceremony rather than independent risk reduction

When a review batch is used, planning must preserve:
- batch id or batch boundary
- included microtasks or substeps
- shared acceptance basis
- reviewed scope for the batch verdict
- definition of done at the batch boundary

Do not use batching when:
- one microtask could be accepted while another should be rejected independently
- evidence types differ enough that one combined review would blur truth
- the work crosses materially different risk surfaces
- one subtask may need to ship, rollback, or resume independently
- batching would hide stale review lineage after later edits

Task-type truth rules:
- `code`: TDD is usually required for feature, bugfix, or behavior-change work unless explicitly waived
- `data`: test migration/backfill/reconciliation logic when code exists; pure operational steps may be not applicable
- `config`: test behavior when config resolution or guards are implemented in code; pure env value changes may be waived with reason
- `runbook`: TDD is normally not applicable; require checklist, rehearsal, or review evidence instead
- `release`: TDD is normally not applicable for the operational step itself; require gates, metrics, and rollback criteria instead
- `verification`: TDD is not applicable; require explicit evidence sources instead
- `e2e`: TDD may be required when the E2E test drives a new user journey; otherwise require explicit environment, data-control, and artifact evidence

## Persistence Rule

The plan is the canonical planning artifact.
It must remain recoverable enough to expose task ids, task boundaries, checks, TDD expectation, and next.
If planning truth cannot be recovered, or if the current plan has been superseded, stale, non-canonical, or its review lineage is unclear, repair the plan before more implementation dispatch.
Do not continue from a packet whose basis revision no longer matches the canonical plan/spec without explicit revalidation.
When packet basis, plan basis, or review lineage no longer matches canonical authority, prefer the shared `Resume conflict compact block` before explanatory prose and surface the minimal lineage delta needed for safe redispatch, typically:
- `canonical_artifact`
- `canonical_revision`
- `superseded_artifact`
- `superseded_revision`
- `blocked_by`
- `next`

## Output

Use the smallest truthful status from the shared canon.

Minimum useful task shape for lightweight planning:

```
Task Plan
- task: <id>
- objective: <what this task changes>
- scope: <boundary>
- files: <exact paths>
- checks: <required checks>
- tdd: <required | waived | not applicable>
- done: <definition of done>
- next: <explicit next step>
```

Follow the shared status escalation rules; use the shared `Resume conflict compact block` first when compact output would otherwise lose planning authority, packet lineage, review-lineage truth, or other resume-critical gate truth. Escalate to the shared stress block only when the resume-conflict block still cannot preserve lawful gate truth or safe resume truth.
Expose only the minimal planning delta needed for dispatch: `active`, `blocked_by`, and `next`.

## Plan-Only Mode (absorbed from `plan` skill)

Use when the user explicitly wants planning without execution ("plan only", "just plan", "don't execute"). Activation phrases, runtime contract, plan content, and persistence path rules: `references/plan-only-mode.md`.

## Pitfalls

1. **Decomposing into tasks that are too large to review truthfully.** If a task touches 5 files across 3 modules, the review can't cover it honestly. Split at natural seams: one module, one behavior change, one review surface per task.

2. **Decomposing so finely that review cost exceeds implementation cost.** Seven microtasks that each take 10 minutes to implement but 15 minutes to review is a broken plan. Batch microtasks that share one acceptance basis into a single review boundary.

3. **Omitting TDD status for feature or bugfix tasks.** Every behavior-changing task must declare whether TDD is required, waived, or not applicable. A missing TDD status means the task plan is incomplete.

4. **Writing task descriptions as implementation instructions instead of behavior descriptions.** "Add a column to the users table" is implementation. "Users can set their timezone in settings" is behavior. The planner describes what must be true; the implementer decides how.

5. **Forgetting to validate the plan against the approved spec before publishing.** If the spec was materially edited after the plan was drafted, the plan may target stale acceptance criteria. Always confirm the plan's basis revision matches the canonical spec revision.

## Do Not

- start implementation before a bounded plan exists when planning is required
- produce vague tasks like `implement backend`
- omit TDD expectation for feature, bugfix, or behavior-change tasks
- hide non-code tasks inside generic code-shaped wording
