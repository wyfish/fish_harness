---
name: software-development
description: Unified entry point for all software tasks in the workflow pack.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, entry-point, software-engineering, controller]
    related_skills: [claw-inspired-operator, software-migration-auditing]
    pack_score_scope: tiered-see-last-known-acceptance-status
    pack_scripts: 44
    pack_lanes: [fast, exploratory, investigation, lean, full, hotfix, ai_release, audit]
---

# Software Development — Unified Entry

## Role

Single entry for all software work; `claw-inspired-operator` is the sole execution controller. This signpost owns no routing logic. Machine contract: `workflow-shared-references/references/route-contracts.json`.

## Canon Source

Unique machine truth: `workflow-shared-references/references/route-contracts.json`; controller applies it. Reference lists are lazy indexes, not preload instructions.

## Enter When

Code, config, refactors, features, fixes, reviews, releases, audits, planning, documentation, debugging, or tests — including trivial work and resumed tasks.

## Execution

1. Load `claw-inspired-operator`; it dispatches `engineering-workflow-router` for classification or resume.
2. Load only the selected lane and next required gate/reference. Do not preload the shared canon bundle.
3. Before modifying project artifacts, execute the controller's `tool-guard.py engage → record` protocol. A local engagement is not proof of platform skill loading.
4. Grade findings: only blocking findings fail a review; non-blocking ones are follow-ups. Reviews are scoped (`covered_files` + `scope_fingerprint`), so unrelated drift does not force a re-review; the whole-tree fingerprint is checked at final verification.
5. Preserve the selected route, stage, mode, approval/waiver, candidate lineage, evidence, blockers, and next step. Existing sufficient user authority is canonical; do not ask again without a material gap.
6. For three consecutive failures to obtain valid proof for the same evidence item, stop automated collection and mark 待人工验证 / HUMAN VERIFICATION REQUIRED; this is not PASS or completion. Count the initial failure and retain the budget across tools, agents, gates and restarts. Record the gap, failed attempts and concrete human checks in existing outcome/recovery records; follow `workflow-shared-references/references/shared-recovery-recipes.md` for earlier stops, truthful human results and bounded resume. 连续三次无有效证据转人工，不循环自证、不伪造通过。
7. Finish only at that route's lawful exit. Fast uses inline L1 verification (L0 for eligible ultra); lean requires one review packet (independent evidence + acceptance + quality verdicts, blocking findings only) and parent-script final verification; full requires two independent reviewers (the second audits the first's evidence), separate acceptance/quality verdicts and a delegated final verifier.

Lane gate chains: lean → independent review → dual-review → final-verification at L2, where one packet satisfies independent review and dual-review and the parent may run verification in parent-script mode; full → design-spec → task-planning → independent review (two reviewers, the second auditing the first) → dual-review → final-verification at L3; hotfix → incident-response → dual-review → final-verification (fix at L2, deploy at L4). Projects that need a commit-time gate opt into the slim mode (`.hermes/state/precommit-mode.json` = `{"mode":"slim"}`): five checks — tests fresh, build passed, production probed, authorization/scope, change notes — via `scripts/precommit-slim.py`, documented in `workflow-shared-references/references/commit-gate-slim.md`. **Slim is only for fast/exploratory/investigation/audit. It is forbidden for full/lean/hotfix/ai_release**; those routes must use `gate_enforcer` and its required artifacts, TDD, reviewers and final verification even when a slim marker exists. Exploration/investigation close out; audit delivers a report; hotfix/AI release retain production gates.

Full route delegates `design-spec` and `task-planning`; lean/full independent review evidence is (a) grep/AC line mapping, (b) compile/build, (c) logic correctness, (d) runtime behavioral execution. Read route names, gate order, stages, cardinality and levels from JSON, not a duplicated table here. TDD is the behavior-change default; exceptions require explicit applicable waiver, not omitted evidence.

## Pitfalls

1. Bypassing the controller with a root fast-track command. Even ultra-fast passes classification, engagement, eligibility and local verification.
2. Adding dual-review/final-verification to fast, or dropping them from lean/full. Follow the selected JSON contract.
3. Treating command exit 0, checkpoint COMPLETE, or a signed local token as all-gates acceptance. Read actual gate results and bound evidence.
4. Claiming a candidate is released/enforced merely because tooling exists. State what was executed, gaps, and release lineage.
5. Preloading helper skills or repeating validators already owned by the canonical dispatch/audit chain.
6. Treating a self-issued `engage → record` or a `--force`/`--rotate` token as controller proof; only a skill-load attestation plus route gates authorize work. Full/lean/hotfix/ai_release must never be reduced to slim five checks.

## Enforcement Architecture

L0 AGENTS.md project instructions → L1 memory → L1.5 tool guard → L2 gate-enforcer → L3 watchdog. Installation, activation and enforcement are distinct; consult `workflow-shared-references/references/anti-fabrication-enforcement.md` only when that control is relevant. Local evidence does not authenticate platform identities.

## Pack Inventory

67 skills (66 sub-skills plus this root entry), 22 shared reference documents. Inventory and accepted scope: `workflow-pack-acceptance-suite/references/last-known-acceptance-status.md`. Portable distribution: `/Users/yuwang/ai_tools/portable-dev-pack/` (`portable-dev-methodology`).

## Do Not

- execute through a competing entry/controller or self-classify out of gates
- preload the whole pack or implicit shared-canon bundle
- fabricate outputs, refresh stale evidence by touching timestamps, or reuse stale approval/review
- claim complete without the selected route's exit evidence
- bypass engage → record before project modifications

## Reference

`QUICKSTART.md` / `QUICKSTART.zh-CN.md`; `README.md`; `LOW_TOKEN_ARCHITECTURE.md`; `software-migration-auditing` for lifecycle audits.
