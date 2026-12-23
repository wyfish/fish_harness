---
name: fast-path-execution
description: "Bounded, low-risk work on the fast route, minimal ceremony."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, fast-path, execution]
    related_skills: [final-verification]
    allowed-tools: [write_file, patch, terminal]  # tight toolset for bounded, low-risk edits
---

# Fast Path Execution

## Role

Selected bounded low-risk fast lane; not a controller/entry. JSON contract: `workflow-shared-references/references/route-contracts.json`. Fast uses inline self-verification; do NOT load `final-verification`, independent-review or dual-review skills.

## Canon Source

Read only fast route/mode and current evidence/packet rules. On ambiguity consult shared route-boundary/ultra-small cases; dependencies are on-demand, not bundle preload.

## Enter When

Operator/router selected fast; semantic scope/risk/acceptance remain local, bounded and cheaply verifiable. Canon limits ≤50 diff lines/≤3 files, no auth/payment/billing/PII/database migration. Paths/counts alone cannot establish acceptance/coupling.

## Permission Enforcer

Execute `python3.11 fast-path-execution/scripts/permission_enforcer.py --help` when composing a new assessment; run it with explicit controller-assessed facts and `--mode normal|ultra`. Require actual ALLOWED JSON. `--auto` does not infer low risk, clear acceptance or hidden coupling from paths: semantic unknowns deny. No manual override of DENIED; preserve output and reassess/reroute.

Normal fast permits a bounded default/ops change only if remaining low-risk/local/acceptance checks and relevant safety evidence hold. Ultra forbids them. See enforcer output/current help for exact supported flags rather than an obsolete universal 12-check list.

## Ultra Shortcut

Only one goal/behavior unit, obvious outcome, cheap local correction and one conclusive validation. No auth/permissions, retry/idempotency/fallback/reconciliation, default/flag/config behavior change, ops signals, pricing/billing/policy, migration/rollout, interpretive acceptance, assertion changes redefining behavior or hidden coupling. One file is not one behavior unit. Blocked ultra → assess normal fast or escalate.

Floor (not an alternate entry): controller/router classification → permission assessment → actual engage/record → smallest edit → narrow local execution → inline verified outcome. No spec/plan/review packets merely for ceremony. Config-value behavior change is **not** an ultra example.

## Execute and Inline Verification

1. Confirm route/mode/acceptance and rollback for user/config-visible changes; authorize through the controller.
2. Make the smallest scoped edit; recheck eligibility on any new surface/risk.
3. Execute the relevant local command against the actual candidate; preserve raw output and canonical fingerprint (`gate_enforcer.py --fingerprint --candidate-root <root> --state-dir <state>`).
4. Save a state-relative runner JSON with nonempty argv `command`, integer `exit_code: 0`, actual `candidate_fingerprint`, `output_ref`, and `output_sha256` bound to actual output bytes. This is verifiable local evidence, not authenticated platform provenance.
5. Save **fast-verification.json** — `mode: normal|ultra`, `verdict: SATISFIED`, `observed_level` ≥L1 normal/≥L0 ultra, exact fingerprint, `execution_ref` to that JSON. Map acceptance to observed evidence; no fabricated fields/output.
6. Exit checker/compliance consumes that artifact. Normal requires targeted behavior tests; ultra one sufficient local validation. If Green evaluation is needed, invoke its **script** with explicit `--required L1|L0 --fast-lane --test-output <structured-json> --candidate-root <root> --state-dir <state>`; XML alone is not provenance. Do not load final-verification skill or add dual-review.
7. Verdict COMPLETE only for verified scope; otherwise NOT YET COMPLETE with gap/next. Ultra L0 skips archive. Normal archive, if required by the enclosing delivery, needs full actual archive inputs; do not invent final artifacts to satisfy it.

## Escalation and Resume

Hidden coupling, ambiguous acceptance, forbidden surface, inconclusive validation or scope/risk growth → router reassesses lean/full. Preserve fast change/evidence, unresolved scope, rollback, upgrade trigger; supersede old authority explicitly. A paired test+implementation is not automatically a second behavior surface. Resume fast through router readiness/eligibility and candidate freshness, not just previous mode/current HEAD.

## Output

Local scope/mode, actual command/evidence, verdict/residual risk and next. Use only needed compact output rules; no implied savings estimate.

## Pitfalls

1. Fast as default for small-looking but risky/ambiguous work.
2. Ultra config/default/ops examples contradicting the negative eligibility list.
3. Self-verification being mistaken for a separate dual/final gate.
4. Local unit output proving a user journey; exercise that journey when acceptance requires it.
5. Reusing a stale fingerprint or auto permission score inferred from paths.

## Do Not

- bypass controller/router/engagement or override DENIED
- skip actual validation, redefine expected behavior or fabricate execution records
- remain fast after risk/scope authority breaks
- preload all canon or claim local hashes authenticate platform identity

## References

`references/permission-enforcer.md` and shared boundary cases are legacy/detail indexes: current JSON/enforcer help wins when old prose disagrees. `/skill-name` activation is a loading aid, not gate authorization.
