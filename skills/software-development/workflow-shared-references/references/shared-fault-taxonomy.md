# Shared Fault Taxonomy

Use this reference when a workflow block, packet, review, or verification step must explain why work cannot lawfully continue.
Keep only the smallest truthful fault label.

Canonical source for `active` and `blocked_by` values: `shared-lane-event-schema.md`.
Recovery recipes for recognized fault classes: `shared-recovery-recipes.md`.

## Fault classes

- `authority_gap` — missing, stale, or conflicted route/spec/design authority
- `approval_stale` — approval no longer covers current revision
- `packet_stale` — task packet basis no longer matches canonical plan revision
- `review_stale` — post-review edits invalidated review verdict
- `evidence_missing` — required evidence type unavailable
- `evidence_mismatch` — evidence type doesn't match acceptance criterion
- `environment` — workspace, tooling, or target environment not ready
- `branch_divergence` — branch behind upstream; merge-forward needed
- `compile_red` — build/compilation failure
- `test_red` — test/validation failure
- `provider_failure` — model provider / API failure
- `tool_runtime` — tool execution runtime error

## Repair direction

- `authority_gap` → repair route/spec/design authority first
- `approval_stale` → restore approval truth before downstream continuation
- `packet_stale` → rebuild packet from current plan, or escalate if plan itself is stale
- `review_stale` → re-run dual-review on changed surface, or remap with waiver
- `evidence_missing` → collect evidence via narrowest available method, or mark criterion unsatisfied
- `evidence_mismatch` → re-map acceptance criterion to correct evidence type
- `environment` → re-run readiness check, attempt tool install, or clean checkout
- `branch_divergence` → rebase/merge-forward; escalate on conflict
- `compile_red` → narrowest code fix, rebuild
- `test_red` → reproduce, diagnose, fix, re-run
- `provider_failure` → retry after cooldown; fallback if available; escalate otherwise
- `tool_runtime` → check tool availability, permissions, input validity

## Recovery eligibility

When `lane.blocked` fires with a recognized fault class, consult `shared-recovery-recipes.md` for the matching recovery recipe. Run at most one automatic recovery attempt before escalation. Unknown fault classes escalate immediately.
