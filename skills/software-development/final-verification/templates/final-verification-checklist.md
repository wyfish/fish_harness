# Final Verification Checklist

Use the shared base outcome fields from `workflow-shared-references/references/shared-outcome-schema.md` and the shared status canon.
Only keep artifact-local verification detail here; do not restate shared outcome rules.

## Status
Use the shared status canon with phase set to verification.
If approval truth is stale, review coverage is missing/stale/conflicted/remap-required, lineage is conflicted, or evidence is mixed/insufficient/missing/conflicted in a way that affects verdict truth, emit the smallest shared stress/resume or verification-local expansion that restores truthful completion state.
Otherwise, when completion is blocked by lineage conflict, stale review coverage, mixed evidence, or missing non-code evidence, prefer the shared `Resume conflict compact block` first.

Resume-conflict verification skeleton:
```text
route: <fast | lean | full>
phase: verification
active: final_verification
resume_state: <gate_repair_required | evidence_conflict | lineage_conflict | conflicted>
canonical_artifact: <verified scope authority>
canonical_revision: <current canonical revision>
canonical_outcome: <aligned | needs_reconciliation | verification_pending | authority_repair_required | none>
approval_state: <current | stale | reapproval_required | not_applicable>
superseded_artifact: <prior review/plan/packet or none>
superseded_revision: <prior revision or none>
reviewed_revision: <reviewed revision or none>
current_revision: <current working revision>
packet_readiness: <ready | needs_repair | unknown>
evidence_status: <sufficient | mixed | missing | conflicted | insufficient>
blocked_by: <none | evidence_type_missing | non_code_evidence_missing | review_remap_required | superseded_packet>
review_remap_basis: <prior boundary -> current boundary | none>
next: <narrowest evidence or review repair action>
```

## Scope
- verified scope: <brief scope>
- out of scope: <brief scope>

Naming rule:
- `verified_scope` names the exact boundary this verification verdict covers
- keep `acceptance_slice_ref` in acceptance-to-evidence mapping when a stable slice exists instead of renaming that lineage into scope prose

## Checks
| Check | Status (RUN / SKIPPED / UNAVAILABLE) | Evidence |
|---|---|---|
| <check> | <status> | <result> |
| <check> | <status> | <result> |

Rule:
- if a check is SKIPPED or UNAVAILABLE, record why

## Acceptance To Evidence
| Acceptance criterion | Status (SATISFIED / NOT SATISFIED / UNKNOWN) | Evidence |
|---|---|---|
| <acceptance_slice_ref or criterion> | <status> | <evidence> |
| <criterion> | <status> | <evidence> |
| <criterion> | <status> | <evidence> |

## Review Coverage
- review coverage mode: <per_task | batched | mixed>
- every completed task or reviewed batch has required dual-review evidence: <yes | no>
- independent evidence refs resolve to the same candidate and are current: <yes | no>
- acceptance matrix and quality findings are consumed without rebuilding independent evidence: <yes | no>
- required reviewer identities and primary scopes are distinct: <yes | no>
- non-code tasks use review/rehearsal/checklist evidence when code-review-style evidence does not apply: <yes | no>
- fault_class: <none | review | evidence | plan_packet | authority>

Use the smallest truthful mapping that preserves lineage.
Per-task coverage example:
| Completed task or merged scope | Review evidence | Coverage status |
|---|---|---|
| <task or scope> | <review artifact> | <covered | missing | superseded-needs-remap> |

Batched coverage example:
| Reviewed batch or covered scope | Included tasks | Review evidence | Coverage status |
|---|---|---|---|
| <RB1 or scope> | <T1, T2, T3> | <RB1 acceptance + RB1 quality> | <covered | missing | superseded-needs-remap> |

Mixed coverage example:
| Covered boundary | Boundary type | Review evidence | Coverage status |
|---|---|---|---|
| <T1> | <task> | <task review artifacts> | <covered | missing | superseded-needs-remap> |
| <RB1> | <review_batch> | <batch review artifacts> | <covered | missing | superseded-needs-remap> |

Rule:
- if batched review coverage is used, cite the reviewed batch boundary instead of replaying every microtask separately when that stays truthful
- if task ids changed, tasks were merged/split, or review lineage is not obvious, include only the smallest mapping that makes current coverage truthful and resumable
- do not borrow stale task review coverage for a batch, or stale batch coverage for changed task boundaries, without explicit remap or re-review

## Residual Risk
- <none or brief note>

## Verdict Rule
- any unmapped acceptance criterion -> `NOT YET COMPLETE`
- any acceptance criterion marked `NOT SATISFIED` -> `NOT YET COMPLETE`
- any acceptance criterion marked `UNKNOWN` -> default to `NOT YET COMPLETE` unless an explicit approved limitation or scope exclusion justifies otherwise
- `COMPLETE WITH KNOWN LIMITATIONS` only when the limitation is explicitly accepted, outside approved scope, or does not invalidate any accepted criterion

## Verdict
- `COMPLETE`
- `COMPLETE WITH KNOWN LIMITATIONS`
- `NOT YET COMPLETE`

## Next
- <handoff | fixes required | follow-up verification>

## verification.json schema (gate_enforcer-consumed)

The L2 gate (`gate_enforcer.py`) reads `state_dir/verification.json`. Fields:

```json
{
  "status": "COMPLETE",
  "verdict": "SATISFIED",
  "observed_level": "L2",
  "required_level": "L2",
  "verifier_id": "<distinct from plan implementer_id>",
  "candidate_fingerprint": "<must equal actual candidate fingerprint>",
  "required_checks": {"scope": true, "evidence": true, "residual_risk": true}
}
```

Rules (fail-closed):
- `verdict` must be exactly `SATISFIED` (not PASS/done)
- `observed_level` must satisfy the route's required level (L0-L4 ordering)
- `candidate_fingerprint` must match `gate_enforcer.py --fingerprint` output and
  all review packets' fingerprints
- `verifier_id` required and distinct when plan.json declares `implementer_id`
- `status` COMPLETE-WITH-CONDITIONS requires an unexpired L4 waiver object
