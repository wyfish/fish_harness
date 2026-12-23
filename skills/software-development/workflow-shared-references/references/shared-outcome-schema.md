# Shared Outcome Schema

Use this reference for the shared base outcome fields reused across operator, review, and verification reporting.
Default to the smallest outcome shape that preserves truthful recovery.
Add only the delta fields needed by the current gate or helper.
Do not restate stable workflow context already captured elsewhere.

## Base outcome fields

```text
Outcome
- task: <task id | scope id | none>
- implementation_status: <not started | in progress | complete | fixes required | blocked | not applicable>
- required_checks: <passed | failed | partial | not run | not applicable>
- evidence_handoff: <linked | summarized | missing | not applicable>
- next: <next actionable step>
```

Use these as the default shared outcome fields.
If a shorter gate-specific report preserves the same truth, use the shorter report.

## Review delta fields

Add only when reporting review verdicts:
- review_boundary: <task | review_batch>
- reviewed_batch_id: <batch id | none>
- reviewed_scope: <reviewed boundary summary>
- reviewed_revision: <revision or pointer>
- review_staleness: <fresh | stale | remap required>
- packet_fidelity: <within-boundary | exceeded-boundary | unclear>
- acceptance: <pass | fail | not assessed | not applicable>
- quality: <pass | fail | not assessed | not applicable>
- verdict: <pass | fail>
- fix_requirement: <none | required>

Do not repeat objective, acceptance prose, or file lists in the outcome when the review packet already carries them.
Report only the verdict delta needed for truthful handoff.

## Verification delta fields

Add only when reporting final verification:
- verified_scope: <brief scope>
- acceptance_evidence: <satisfied | not satisfied | unknown>
- review_coverage: <covered | partial | missing | remap required>
- residual_risk: <none | brief note>
- verdict: <complete | complete_with_known_limitations | not_yet_complete>

If detailed acceptance-to-evidence or check mapping is required, keep that mapping in the verification artifact and keep the outcome layer to the final delta fields.

## Operator delta fields

Add only when recovery truth requires them:
- route: <fast | exploratory | investigation | lean | full | hotfix | ai_release | audit>
- phase: <routing | spec | planning | implementation | review | verification>
- active: <task id | gate | none>
- blocked_by: <none | design_approval | stale_approval | missing_decision | authority_issue | approval_issue | env_issue | command_runner_issue | plan_packet_issue | review_fail | verification_fail | review_remap_required | verification_remap_required | superseded_packet | evidence_type_missing | resume_clarification>

Prefer the shared status blocks for operator state.
Only merge operator state into outcome reporting when a separate status block would lose truthful recovery.

## Minimization rules

- use base fields alone unless a gate-specific delta is required
- do not duplicate status-block fields inside an outcome without recovery need
- do not narrate checks, review reasoning, or lineage when canonical fields already carry the truth
- do not expand `next` into a multi-step plan
- if a field would be `not applicable` across the whole report and adds no recovery value, omit the outcome block instead of filling noise

## Fault-class hint

When a local template needs one compact fault label beyond `blocked_by`, prefer:
- fault_class: <none | authority | approval | environment | command_runner | plan_packet | review | evidence>

Classification rule:
- `blocked_by` is the operator or recovery label for workflow state
- `fault_class` is the local artifact-level compact diagnosis
- when both appear, `fault_class` must be a coarse projection of `blocked_by`, never a competing classification layer
- do not introduce a second independent blocker story through `fault_class`
