# Spec: <short title>

Use the smallest truthful full-route spec.
Keep only content that affects design choice, approval, task planning, implementation boundaries, rollout, or verification.
Delete any section that would contain only filler or obvious restatement, except Acceptance Criteria and Proposed Approach.
If Proposed Approach + Decision Record + Acceptance Criteria already make approval and planning truthful, you may omit all optional sections.

## Core Fields
- goal: <what will change>
- proposed_approach: <recommended design in compact form>
- acceptance_criteria:
  - <observable outcome 1>
  - <observable outcome 2>
  - <observable outcome 3>
- decision_record:
  - chosen_option: <selected approach>
  - decisive_tradeoff: <main tradeoff that determined the decision>
  - downstream_planning_impact: <how task planning should reflect this choice>
  - downstream_verification_impact: <what later review/final verification must pay extra attention to>

## Optional Fields

Add only if they materially affect approval or later execution.
If none do, omit this entire block.

### Optional Fields
- non_goals: <only when scope boundaries need protection>
- current_context: <only the facts that change the design choice>
- constraints: <only constraints that eliminate or shape options>
- options_considered:
  - <2-3 short options max unless genuine architectural complexity requires more>
- risks_tradeoffs:
  - <only risks that could alter implementation, rollout, or verification behavior>
- open_questions:
  - <only unresolved questions that still matter for approval or planning>
- verification_notes:
  - <only when verification shape is non-obvious or architecture-sensitive>
- identity_revision: <only when lineage, supersession, or approval freshness would otherwise be unclear>

## Approval
Approval state: proposed
Approved by: <user | none>
Approval basis: <current spec revision | none>
Notes: <edits or none>

Rule:
- if the spec changes materially after approval, set `Approval state: stale` or `reapproval required` until approval truth is restored
