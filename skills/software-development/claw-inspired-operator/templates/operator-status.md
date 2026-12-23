# Operator Status Template

Default compact recoverable state follows `workflow-shared-references/references/shared-status-templates.md`.
Keep operator status to gate truth, lineage truth, and the next lawful step.
Do not use status output to restate or elaborate full-route design content outside `design-spec`.

Use:
- `Compact status block` for ordinary recoverable progress
- `Resume conflict compact block` when resume truth depends on lineage, stale approval, revision mismatch, superseded packets, or conflicted evidence but a structured compact block is still enough
- `Stress block` only when the resume-conflict block still cannot preserve lawful gate truth or safe resume truth

## Resume conflict skeleton

```text
route: <exploratory | lean | full>
phase: <routing | planning | execution | review | verification>
active: <current repair point>
resume_state: <ready_to_resume | gate_repair_required | lineage_conflict | evidence_conflict>
canonical_artifact: <current canonical artifact>
canonical_revision: <current canonical revision>
approval_state: <current | stale | reapproval_required | not_applicable>
superseded_artifact: <prior artifact or none>
superseded_revision: <prior revision or none>
reviewed_revision: <reviewed revision or none>
current_revision: <current working revision>
packet_readiness: <ready | needs_repair | unknown>
evidence_status: <sufficient | mixed | missing | conflicted | not_applicable>
blocked_by: <shared blocker label or none>
next: <explicit repair or re-entry step>
```
