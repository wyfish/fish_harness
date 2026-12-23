# Operator Outcome Template

Use this only when expanded state is actually needed.

Start from the `Compact status block` in `workflow-shared-references/references/shared-status-templates.md`.
Use the shared `Resume conflict compact block` when recovery truth depends on lineage, stale approval, revision mismatch, superseded packets, or conflicted evidence but a structured compact state is still enough.
Use the shared `Stress block` only when the resume-conflict block still cannot preserve lawful gate truth or safe resume truth.

Add only if still needed:
- evidence: <minimal evidence or blocker>
- residual_risk: <none | brief note>
