# Shared Status Templates

Use the smallest truthful block that preserves lawful routing, execution, review, verification, and resume.
Prefer fields over prose.
Escalate only when a smaller block would hide gate truth, lineage truth, revision truth, evidence truth, or safe-resume truth.

## Compact status block

Use for ordinary in-flight execution when no special resume or conflict context is needed.

Fields:
- `route`
- `phase`
- `active`
- `blocked_by`
- `next`

## Compact resume block

Use when a workflow can be resumed safely from a known point and compact status is enough.

Fields:
- `route`
- `phase`
- `active`
- `blocked_by`
- `next`

## Exploratory reroute-ready hold block

Use when exploratory work is still the active route only as a temporary hold, but the current exploration result already recommends implementation and the user has not yet authorized reroute.

Fields:
- `route`
- `phase`
- `active`
- `canonical_outcome`
- `blocked_by`
- `next`

Rules:
- keep this block compact; it exists to avoid pretending the primary exploratory question is still unresolved
- prefer `route: exploratory`, `phase: exploration`, and `active: reroute`
- prefer `canonical_outcome: implementation_recommended`
- prefer `blocked_by: user_decision_hold` when reroute is delayed by user choice rather than missing evidence
- `next` should point to reroute approval or a newly scoped follow-up exploratory question

## Resume conflict compact block

Use when ordinary compact resume status would hide canonical-lineage truth, revision mismatch, packet supersession, stale review coverage, or evidence-readiness conflict, but a full prose incident summary would still be unnecessary.

Fields:
- `route`
- `phase`
- `active`
- `resume_state`
- `approval_state`
- `canonical_artifact`
- `canonical_revision`
- `canonical_outcome`
- `superseded_artifact`
- `superseded_revision`
- `reviewed_revision`
- `current_revision`
- `packet_readiness`
- `evidence_status`
- `blocked_by`
- `next`

Rules:
- omit fields that are not materially relevant to the current conflict
- prefer this block before adding explanatory prose
- `blocked_by` should use the narrowest lawful blocker label available
- `next` should point to the narrowest repair or re-entry step
- add prose only when this block still cannot preserve lawful gate truth or safe resume truth

## Stress block

Use when conflict or repair truth exceeds what the compact blocks can safely preserve.

Fields:
- `route`
- `phase`
- `active`
- `blocked_by`
- `next`
- minimal additional gate, lineage, revision, or evidence fields required for truthful recovery

Rule:
- even in stress mode, prefer structured fields and the narrowest lawful blocker labels over narrative recap
