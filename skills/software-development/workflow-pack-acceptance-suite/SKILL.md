---
name: workflow-pack-acceptance-suite
description: Audit the pack or claim production readiness.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, acceptance, testing, audit, validation, quality]
    related_skills: [claw-inspired-operator, engineering-workflow-router, dual-review, final-verification, task-planning]
---

# Workflow Pack Acceptance Suite

## Role

Pack-level acceptance test harness. Verifies the workflow pack behaves correctly under stress — not just happy-path routing but complex multi-stage scenarios, resume conflicts, stale artifact recovery, and mixed evidence. Tests the pack's own methodology, not a specific project.

## Canon Source

All shared canon in `workflow-shared-references/SKILL.md`. Depends on: `references/pack-field-canon.md`, `references/shared-outcome-schema.md`, `references/shared-fault-taxonomy.md`, `references/shared-workflow-guardrails.md`.

## Enter When

- Pack has undergone structural changes (skills merged, deleted, renamed)
- New gate or lane skills added (e.g., independent review gate in v3.2.0)
- Enforcement architecture changed (e.g., 3→4 layer upgrade)
- Evaluating production or commercial readiness
- Regression: previously-passing scenarios now fail

## Audit Depth Is Tiered

Match the audit to the decision, not to the calendar:

| Tier | When | Run |
|---|---|---|
| routine | after any pack edit, before commit | `bash $PACK/scripts/run-pack-audit.sh --tier routine` once (default tier) + root-doc installation/teaching semantic checklist. |
| release | cutting a version, before tag/publish | `--tier release` (routine controls + exact-candidate durable Live bundle) + executed Track B cases + separately authorized external `--check` |
| periodic | quarterly, or when a maturity claim changes | + Track C commercial readiness, Track D live validation, Track G borrowing review |

Routine still executes the pack's behavioral/control-plane regression tests. It does not automatically run Live Track B/D or commercial Track C. Changed claimed behavior requires its affected executed scenario or an explicit gap under the accepted task scope; ordinary prose drift does not demand a release Live bundle.

## Audit Tracks

### Track A: Structural Audit (quick)

Follow `references/pack-audit-methodology.md` or `references/full-audit-script.md`. Covers inventory, duplicates, stale references, version consistency, canon source, shared ref integrity, island analysis, template coverage. Run after any pack edit.

Full end-to-end audit sequence (A→A-2→A-3→A-4→B→C): `references/full-audit-execution-flow.md`.
Track C Gate Discipline verification: `references/gate-discipline-verification-pattern.md`.
Version bump procedure: `references/version-bump-runbook.md`.
Metric/version consistency for root entries, mixed content versions, wrapper-script counts, and strict `--version` tests: `references/metric-and-version-consistency-pattern.md`.

Run `./scripts/run-pack-audit.sh --tier routine` once for all applicable pack-local controls: structural/hardening, gate/enforcement integrity, reference self-test/full check, template field coverage, and pytest. Do not repeat its constituent commands in the same audit. Then run the root-doc audit manually: `references/root-doc-audit-checklist.md`. External reference/training docs remain a separate controlled surface: `python3 scripts/sync-external-docs.py --check` (or `--apply` when intentionally syncing).

**Integrity boundaries:** The runner includes `internal-integrity-audit.py --ci`: missing files, broken YAML and dangling references remain structural failures. Gate-chain, (a)(b)(c)(d) and enforcement wording/regex existence are documentation lint (advisory), not executed safety/behavioral gates. `check-inventory-counts.py` alone owns canonical versions and inventory across manifests/support/matrix/index/source_pack/README. Capability validation retains machine schema/status checks, not duplicate version comparison. Real guard/gate adversarial tests remain mandatory; semantic safety/business defects can still block acceptance after analysis.

Static methodology coverage is not behavioral execution; report **NOT RUN** for unexecuted cases. A TODO HTTP/CRUD smoke proves only its observed scope, and internal scores never imply commercial/production readiness.
### Track B: Behavioral Acceptance (deep)

Follow the maintained Track B catalogs and evaluator checklist. Coverage spans TC1-TC8: routing, resume, gate discipline, lane upgrades, edge cases, complex multi-stage, AI/LLM, v2.6-specific, and multi-agent scenarios. Report executable totals from the current collector or catalog inventory; do not preserve an unsupported fixed sub-test total.

Multi-agent capability assessment: `references/multi-agent-capability-audit-framework.md` (7-dimension rubric).

### Track C: Commercial Readiness

Follow `references/commercial-readiness-evaluation.md`. 9-dimension framework with P0/P1/P2 gap analysis. After scoring, use `references/dimension-gap-remediation.md` (Track F) to fix ≤90 dimensions. For final reconciliation across tiered scores, mirrors, exact commits, annotated tags, archives, and checksums, use `references/p0-closeout-and-tiered-scoring.md`.

Multi-agent deep-dive: `references/multi-agent-capability-audit.md`.

When a high internal score is being used to support a product-readiness or multi-agent production claim, also apply `references/productization-and-multi-agent-reality-check.md`. It separates internal enterprise use, controlled customer delivery, and public self-service commercialization; requires real installer/migration/legal/release evidence; and distinguishes documented Agent protocols from executable or platform-native enforcement.

### Track D: Live Validation

Build minimal end-to-end TODO app. Recipe: `references/track-d-live-validation-recipe.md`.

When auditing a project generator or profile bootstrapper, use `references/generated-project-enforcement-audit.md`. It distinguishes installed/discoverable/executable/enabled/enforced controls and requires fresh-project negative tests for L0/L1, hooks, watchdog, context parsing, independent review, final verification, archive ordering, and lane scripts.

**Runtime gate truth probes:** Run `references/runtime-gate-enforcement-probes.md` whenever a pack claims fail-closed review, final-verification, hook, or watchdog enforcement. It supplies temporary-fixture probes for exact status enums, non-empty typed review provenance, JSON crash safety, interpreter/shebang compatibility, and actual hook/watchdog activation. Structural audits and artifact existence alone do not prove a hard gate.

### Track E: Pack Restructuring

Compact restructuring sequence. Playbook: `references/pack-restructuring-playbook.md`.

### Track F: Dimension Gap Remediation

Systematic playbook for ≤90 dimensions. `references/dimension-gap-remediation.md`.
Priority-tier optimization methodology (93.3→97.2): `references/score-improvement-methodology.md`.

### Track G: External Borrowing

Methodology for analyzing external tools/repos and extracting minimal, non-bloating
improvements. `references/external-borrowing-methodology.md` — the analyze→filter→
implement→verify pattern with cost-benefit decision framework.

**Assessment synchronization rule:** `last-known-acceptance-status.md` and maintained external documents must distinguish internal method quality, controlled delivery, public commercial product maturity, and Multi-Agent runtime capability. Never synchronize or advertise one composite score; bind every assessment snapshot to its scope, date, and evidence.

**External doc consistency audit (6-dimension):** After any structural pack change, run the full audit across the explicitly declared maintained external documents: version, 5 gates, (a)(b)(c)(d) evidence, L0-L3 enforcement chain, create-hermes-project.sh Typical flow, and sync-counts drift. Do not infer historical copies or unrelated ai_tools trees into scope. Full checklist: `references/external-doc-consistency-audit-checklist.md`.

> **Pitfalls 5-15:** `references/audit-pitfalls.md` — drift, root-doc mismatch, template drift, external entry version drift, ai_tools sync, sync script false negatives, multi-agent score inflation, cross-doc score drift, cross-task validator crash.
> **Comprehensive final audit protocol:** `references/comprehensive-final-audit-protocol.md` — 6-phase sequence (structural→tests→stale scan→gate chain→cross-audit→final verify) with 4-item minimum evidence, METHODOLOGY.md hidden stale version pitfall, create-hermes-project.sh Typical flow lag pitfall, post-change quick-verify commands.

> **Stale reference detection:** `references/stale-reference-detection.md` — scan methodology, classification rules (KEEP vs FIX decision tree), common fixes, version bump procedure.

> **Version unification (orphaned skills):** `references/version-unification-checklist.md` — 10-step sequence for bringing skills at old versions up to the current pack version. Covers version bump, section repair, dispatch table updates, README sync, CHANGELOG, count fixes, and re-audit. Use when audit finds `versions: {'1.0.0': N}` in the output.

Record using `templates/acceptance-run-report.md`. Update `references/last-known-acceptance-status.md` after every material change. Full reference catalog: `references/acceptance-references-index.md`.

### Canonical-only acceptance & timeout recovery

For read-only final acceptance against one release-authorized canonical source (freeze, fingerprint, exclude historical copies, fail-closed gate probes) and for timed-out-reviewer recovery (no verdict, parent-side verification, focused re-dispatch requiring (a) grep with line numbers, (b) compile/syntax, (c) logic analysis, (d) runtime behavior, exact-tag sign-off), follow `references/p0-closeout-and-tiered-scoring.md` and `references/independent-review-timeout-and-exact-tag.md`. Run only canonical-root checks; a review of uncommitted or pre-tag trees is content feedback, not release sign-off. Preflight: verify every linked local `references/`, `templates/`, `scripts/`, `assets/` path exists and run the structural/hardening audit in addition to closeout — a closeout PASS does not override a hardening failure caused by a dangling support-file reference.


## Pitfalls

1. **Track B without Track A.** Structural issues cause misleading behavioral failures. Always run structural first.
2. **Testing against outdated pack state.** Confirm profile skills match global skills.
3. **Confusing suite failures with project bugs.** This tests pack methodology, not projects.
4. **Skipping Track C for production packs.** Structural + behavioral pass ≠ commercial readiness.
5. **Enforcement tests that stop at the schema helper.** When the gate gains a rule, drive
   `check_gates` end-to-end — a test that only calls the internal validator passes while the real
   gate still enforces the old behaviour. 3.13.0 shipped a docs-only exemption that a reviewer
   bypassed this way: `_review_valid` said yes, `_check_review_packet` still demanded compile.

Pitfalls 6-34 (extended catalog, moved 2026-07-28): `references/audit-pitfalls.md` — README EN/ZH version drift, CHANGELOG completeness, hardcoded counts in shared references, template false positives, context.yaml drift, audit-script blind spots (trust but verify), orphaned skill versions, cross-doc prose drift sweeps, cross-pack reference false positives, hardcoded example paths, enforcement architecture upgrades, behavioral vs artifact gates, subagent false positives, external script gate chains, portable AGENTS.md version gap, checker grammar parity, structural vs integrity audit scope, METHODOLOGY Gate Reference blind spot, CHANGELOG (d) scope, 6-dimension external audit, internal score ≠ commercial readiness, installer smoke side effects, design evidence ≠ runtime enforcement, manual install ≠ enforced gate, unwired pack-local test harnesses (green "ALL CONTROLS PASS" hiding real failures), orphaned-vs-untested script classification, inventory-count prose drift, module-level asserts invisible to pytest.

## Do Not

- Use this skill for testing a specific application — it tests the pack itself
- Claim pack production readiness from Track A alone
- Skip Track C for commercial team contexts
- Treat stale acceptance results as current after material changes
- Trust `sync-external-docs.py --apply` PASS without manually verifying conclusion lines
