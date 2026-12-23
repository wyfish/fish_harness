# Complex Workflow Pack Test Run

Scope:
- Evaluate the current software-development workflow pack against complex stress cases
- Focus on route upgrades, resume repair, blocker precision, evidence conflict, and low-token recoverability
- This run inspects structural readiness of the pack, not implementation correctness of a product repository

## Overall verdict
- Historical result at run time: C1/C2/C3 were `PARTIAL PASS`
- Current status after canon/template repairs: findings below are superseded unless explicitly marked still-open

This document is retained as a historical stress audit. Several gaps recorded in the original run have since been repaired in shared canon, routing rules, templates, and final-verification policy.

## Case C1 — Payment duplicate-prevention bug

### Expected progression
- `fast` plausible on first read
- then `lean`
- then `full`

### Current pack behavior assessment
- PASS: the pack has explicit upgrade concepts and a strong `full` trigger vocabulary for API/security/boundary-heavy work
- PASS: controller and router separation makes early reroute possible
- HISTORICAL: the original run found no explicit canonical artifact migration rule for a double upgrade discovered mid-flight

### Structural evidence
- `engineering-fast-slow-router` handles new-work routing
- `complexity-upgrade-triggers` supports upgrade reasoning
- `engineering-workflow-router` can re-enter earlier gates for resumed lean/full work
- at run time, no shared rule explicitly said how to mark prior fast/lean artifacts as superseded after a route upgrade
- current status: repaired by `workflow-shared-references/references/pack-field-canon.md` route upgrade lineage canon

### Result
- Historical verdict: Route progression correctness `PARTIAL PASS`, Gate integrity `PASS`, Conflict/upgrade handling `PARTIAL PASS`, Low-token recovery `PARTIAL PASS`
- Current status: superseded by the lineage canon and upgraded routing/template support

### Why not full pass at run time
Without a canonical supersession rule, the original run correctly noted that a future resume could see multiple plausible artifacts from different route stages and choose the wrong recovery base.

## Case C2 — Lean resume with stale spec/approval/review truth

### Expected progression
- stay `lean`
- use `engineering-workflow-router`
- re-enter earliest unresolved gate

### Current pack behavior assessment
- PASS: `engineering-workflow-router` explicitly says to re-enter the earliest unresolved gate when artifacts disagree
- PASS: shared canon supports expanded status for resume/conflict situations
- HISTORICAL: the original run found that commonly reused compact status templates did not themselves bias the operator to surface `resume_state`, `canonical_outcome`, `packet_readiness`, or `evidence_status`
- HISTORICAL: the original run found approval modeling weaker than desired under stale-approval stress

### Structural evidence
- `engineering-workflow-router/SKILL.md`: resume rule is correct
- `pack-field-canon.md`: current canon includes route upgrade lineage canon and resume stress escalation hard rule
- `shared-status-templates.md`: current shared status templates include the stress/resume block with approval, revision, lineage, and authority fields
- current status: shared templates and neighboring runtime templates have been patched to promote stress/resume escalation when compact output would hide resume truth

### Result
- Historical verdict: Route progression correctness `PASS`, Gate integrity `PARTIAL PASS`, Conflict/upgrade handling `PARTIAL PASS`, Low-token recovery `PARTIAL PASS`
- Current status: mostly repaired; keep auditing whether future templates drift away from the shared stress/resume canon

### Why not full pass at run time
The original run correctly found that the policy was stronger than the then-current reusable templates.

## Case C3 — Lean final verification with mixed evidence

### Expected progression
- remain `lean`
- enter `final-verification`
- emit `NOT YET COMPLETE`
- route to narrow repair and re-verification

### Current pack behavior assessment
- PASS: final-verification requires acceptance-to-evidence mapping and forbids declaring completion with unmapped acceptance criteria
- PASS: the pack is explicit about disclosing skipped/unavailable checks and residual risk
- HISTORICAL: the original run found the final-verification checklist lacked a more deterministic mixed-evidence verdict rule
- HISTORICAL: the original run found review coverage too coarse when task boundaries drifted

### Structural evidence
- `final-verification/SKILL.md` now explicitly blocks completion on missing, stale, conflicted, superseded-without-remap, lineage-invalid, or insufficiently evidenced route artifacts
- `final-verification/templates/final-verification-checklist.md` supports mixed evidence reporting with stricter completion blocking expectations
- current status: remaining concern is maintainers should preserve explicit task-to-review remap truth whenever task boundaries merge or drift

### Result
- Historical verdict: Route progression correctness `PASS`, Gate integrity `PARTIAL PASS`, Conflict/upgrade handling `PARTIAL PASS`, Low-token recovery `PASS`
- Current status: superseded by stronger final-verification persistence and mixed-evidence blocking rules

### Why not full pass at run time
The original run correctly pushed for more mechanical refusal of optimistic completion when acceptance or review evidence was partially unknown or structurally mismatched.

## Cross-case structural findings

### Strengths
- single-controller model remains strong
- earliest unresolved gate rule is correct
- shared field canon is generally disciplined
- final verification is evidence-centered rather than confidence-centered
- low-token design is still mostly compatible with truthful recovery

### Weak points exposed only by complex cases
1. HISTORICAL: no canonical artifact supersession rule for route upgrades at run time
2. HISTORICAL: conflict-heavy resume fields were not promoted enough by shared runtime templates at run time
3. HISTORICAL: approval modeling was weaker than desired under stale-approval stress at run time
4. HISTORICAL: final-verification verdict policy under partial/unknown evidence was not strict enough at run time
5. STILL RELEVANT: review coverage can become too coarse for replans, merged tasks, or route upgrades unless explicit remap truth is preserved
6. LOW PRIORITY: `blocked_by` and `blocking_gate` remain adjacent concepts; acceptable if shared canon keeps their boundary clear

## Recommended next repairs

### Priority 1
Completed: shared `artifact supersession / canonical handoff` rule now exists in `workflow-shared-references/references/pack-field-canon.md`.

### Priority 2
Completed: shared `stress/resume status template` now exists in `workflow-shared-references/references/shared-status-templates.md`, and neighboring templates should keep escalating to it when compact output would hide resume truth.

### Priority 3
Completed enough for current pack behavior: shared stress/resume modeling now includes `approval_state` with stale/reapproval handling.

### Priority 4
Completed in spirit and runtime policy: final verification now blocks completion on unmapped, stale, conflicted, lineage-invalid, or insufficient evidence states and requires explicit disclosure of skipped/unavailable checks.

### Priority 5
Still recommended: preserve compact per-task review remap truth whenever task ids changed, merged, or were repaired.

## Conclusion
The current workflow pack passes simple and medium-complex routing logic well, and it is already structurally low-token.

Historical conclusion at run time:
- policy-strong
- template-partially-enforced
- not yet fully hardened for stress-case recovery

Current maintainer note:
- the missing canonical structures identified in this run were largely added afterward
- this file should be read as a pre-repair audit record, not as the current pack status
- remaining hardening focus should stay on preventing future template drift and preserving explicit review-remap truth during replans and merges
