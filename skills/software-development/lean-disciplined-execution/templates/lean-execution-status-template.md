# Lean Execution Status

Use this before implementation and when resuming lean-mode execution.

Default to the shared `Compact status block` in `workflow-shared-references/references/shared-status-templates.md`.
Use the shared `Resume conflict compact block` when stale approval, packet-basis mismatch, reviewed-revision mismatch, superseded packets, or conflicted evidence must be shown but a structured compact state is still enough.
Use the shared `Stress block` only when the resume-conflict block still cannot preserve lawful gate truth or safe resume truth.

## Resume conflict skeleton

```text
route: lean
phase: <planning | execution | review | verification>
active: <current lean repair point>
resume_state: <gate_repair_required | lineage_conflict | evidence_conflict | conflicted>
canonical_artifact: <lean spec | lean spec stub | task plan | review artifact>
canonical_revision: <current canonical revision>
canonical_outcome: <aligned | needs_reconciliation | verification_pending | authority_repair_required | none>
approval_state: <current | stale | reapproval_required | not_applicable>
superseded_artifact: <prior packet/review/plan or none>
superseded_revision: <prior revision or none>
reviewed_revision: <reviewed revision or none>
current_revision: <current working revision>
packet_readiness: <ready | needs_repair | unknown>
evidence_status: <sufficient | mixed | missing | conflicted | insufficient>
blocked_by: <shared blocker label>
next: <lean authority repair | task-planning | dual-review | final-verification>
```

Expand with spec/review/evidence details only when a gate decision, resume repair, or upgrade decision depends on them.
