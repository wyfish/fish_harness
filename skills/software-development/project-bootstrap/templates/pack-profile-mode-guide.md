# Pack Profile Mode Guide

Choose one operating mode per project or team. This is a policy guide, not a separate workflow controller; all modes still enter through `claw-inspired-operator`.

## Mode Summary

| Mode | Use When | Default Bias | Evidence Level |
|---|---|---|---|
| solo-fast | Solo developer, prototype, low blast radius | Prefer fast/lean compact when truthful | L0/L1 unless release/security risk appears |
| team-standard | Team project, PR review, CI expected | Lean for bounded features, full for architecture | L1 default, L2 for release/security/migration |
| regulated | Customer/enterprise/regulated systems | Prefer explicit authority, review, evidence retention | L2 for customer-facing, data, release, and compliance work |

## solo-fast Policy

- Use fast only when the fast rubric clearly holds.
- Use lean compact mode for bounded non-trivial changes.
- Final verification may be compact, but it must still be truthful.
- Escalate to team-standard rules for release, security, data, production, or external-user impact.

## team-standard Policy

- Use CI evidence for every reviewed code change.
- Use dual-review for lean/full tasks and lawful review batches.
- Require final verification before merge or completion claim.
- Use E2E evidence for integrated UI/API user journeys.
- Preserve review and verification artifacts in the project state path.

## regulated Policy

- Use explicit `authority_source` and `approval_source` for design, release, data, compliance, and production-impact work.
- Use evidence matrices for final verification.
- Require security-review for merge-boundary work and compliance-audit when customer or regulatory controls are implicated.
- Preserve release gate records, rollback notes, incident contacts, and evidence-retention paths.
- Document exceptions with owner, approver, due date, and residual risk.

## Switching Modes

Switch to a stricter mode when:
- production/customer/security/compliance risk appears
- multiple people or agents need handoff
- evidence must be auditable later
- a prior compact output would hide gate truth

Do not switch to a lighter mode to avoid review, approval, or evidence obligations already created by a stricter route.
