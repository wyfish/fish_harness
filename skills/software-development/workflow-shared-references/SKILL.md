---
name: workflow-shared-references
description: "Canonical field canon, status templates, guardrails for the pack."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, shared-canon, references, guardrails]
    related_skills: [claw-inspired-operator, workflow-pack-acceptance-suite]
---

# Workflow Shared References

## Role

Shared lazy index for the software-development workflow pack. This is a lazy index, not a runtime preload or an execution skill; it indexes field definitions, status templates, packet minimums, fault taxonomy, and workflow guardrails. Resolve a reference only when the selected route/stage needs its content.

## Enter When

- Auditing or editing shared workflow canon
- Checking which reference files exist and what each one defines
- Updating a pack skill's Canon Source dependencies
- Repairing stale or missing shared-reference links

## Reference Files

| File | Purpose |
|------|---------|
| `pack-field-canon.md` | Authoritative field/block definitions (artifact, revision, route, phase, lineage, etc.) |
| `shared-status-templates.md` | Compact, resume-conflict, stress, and route-local status blocks |
| `shared-outcome-schema.md` | Base outcome schema shared by all gates and lanes |
| `shared-dispatch-readiness.md` | Minimum dispatch-readiness checks for execution, review, and verification |
| `shared-fault-taxonomy.md` | Narrowest lawful blocker labels for readiness/artifact repair |
| `shared-workflow-guardrails.md` | Cross-pack guardrails (artifact persistence, route contracts, etc.) |
| `shared-packet-minimums.md` | Minimum fields for task, review, TDD, and debugging packets |
| `shared-lane-event-schema.md` | Type-safe lane event definitions: 16 typed events, lane identity, provenance, failure classification |
| `shared-recovery-recipes.md` | Explicitly invoked recovery recipes for 7 failure scenarios with a recovery ledger; not an automatic recovery service |
| `shared-fast-ultra-small-block.md` | Ultra-small completion block for fast-path shortcuts |
| `scripts/check_references.py` | Reference integrity checker — verifies all declared Canon Source references exist on disk |
| `scripts/check_templates.py` | Template consistency checker — verifies skill output fields are covered by their templates. Supports `--skill`, `--json`, `--quick` modes |
| `scripts/lane_event.py` | Lane event emitter: emit, validate, and query structured lane events |
| `scripts/archive_ledger.py` | Archive ledger — records completed change context (specs, plans, reviews, evidence) to timestamped archive. Supports record/list/show with --json output. |
| `shared-do-not-rules.md` | Cross-cutting "Do Not" rules — shared by multiple skills to reduce inline duplication (skip-gates, commit-secrets, no-rollback, completion-evidence, static-vs-runtime) |
| `ultra-small-boundary-misclassification-cases.md` | Edge cases for ultra-small boundary classification |
| `complexity-upgrade-triggers.md` | Concrete triggers for route upgrades |
| `route-boundary-casebook.md` | Ambiguous fast/lean/exploratory/full classification examples for router boundary judgment |
| `runtime-load-policy.md` | Runtime policy for skill loading order and dependency resolution |
| `compact-output-policy.md` | Output compaction levels L0/L1/L2 with anti-compression and resume-safety rules |
| `anti-fabrication-enforcement.md` | Enforcement architecture and limits: project instructions → memory → tool guard → gate enforcer → watchdog. Availability, installation, activation, and enforcement are distinct; local checks do not authenticate platform identities. |
| `commit-gate-slim.md` | Opt-in five-check commit gate (tests fresh, build passed, production probed, authorization/scope, change notes) driven by the pack's `precommit-slim` helper; state-file shapes, enable/disable, known trade-offs |
| `review-effectiveness-metrics.md` | Measures review substance per change (blocking vs non-blocking finding share, review rounds, restaged events, gate span) via `scripts/review_metrics.py`; tuning signals, never gates |
| `compact-lane-context.md` | Selected-route context projection with resume-safety and evidence constraints. Load only the next required contract/reference; no fixed token budget or cost guarantee. |
| `route-contracts.json` | Canonical machine-readable route, artifact, independent-review, dual-review, and Green Contract requirements used by all route tools. |
| `skill-vs-reference-boundary.md` | Governance rule: when to split an independent skill vs add an on-demand reference under an existing skill. |
| `skill-index.md` | Complete index of all 67 pack skills with tier, description, and quick lookup by task type. |

## Canon Source Template (for Consumer Skills)

Every skill MUST declare its Canon Source in a standard format. Use this template:

```text
## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files` above).
Additional dependencies: <list reference files the skill depends on, or "none">
```

**Rules:**
- Global canon declarations identify this lazy index; they do not activate or implicitly load its reference bundle.
- Load only the selected route contract and the next required reference. `runtime-load-policy.md` owns loading order.
- List additional reference files ONLY when the skill actually depends on their content.
- Prefer `none` over `No extra dependencies` for consistency.
- Lane skills that load the compact lane context: add `compact-lane-context.md` explicitly.
- Skills that consume shared packet minimums: add `shared-packet-minimums.md` explicitly.
- Skills that use compact output: add `compact-output-policy.md` explicitly.
- Do not list references the skill does not actually use — stale declarations waste tokens and mislead auditors.

## Pack-Level Scripts

These scripts live at the pack root (`software-development/scripts/`), not under `workflow-shared-references/scripts/`, but serve pack-wide maintenance:

| Script | Purpose |
|--------|---------|
| `../scripts/sync-external-docs.py` | Auto-sync external training docs (`ai_tools/*.md`) with current pack metrics (skill count, template count, script count, version). Run `--apply` to write. |
| `../scripts/run-pack-audit.sh` | Single pack-local audit runner — structural/hardening, internal integrity, reference self-test/full check, template consistency, and pytest, each once. |

## How Skills Use These References

Skills load the references they need directly. A skill's "Canon Source" section names only the files it actually depends on. The controller (`claw-inspired-operator`) resolves only the next needed dependency; availability on disk is not activation or a runtime preload. A Canon Source declaration is an on-demand index, not a command to load every listed reference.

## Pitfalls

1. **Shared-reference SPOF (single point of failure).** 18+ skills in the pack depend on files in `references/`. If any reference file is missing, stale, renamed without updating consumers, or has malformed YAML, all dependent skills silently degrade — they won't fail loudly, they'll just produce weaker or wrong output. After any structural pack change (merging, deleting, or renaming reference files), run the structural audit from `workflow-pack-acceptance-suite` to find stale cross-references before they cause silent failures.

2. **Adding a reference file without updating consumer skills.** Every new reference file must be declared in the "Canon Source" section of every skill that depends on it. A consumer that loads but doesn't know about the new file will miss its content.

3. **Consumer skills declaring references they no longer use.** After removing a dependency from a skill, update its "Canon Source" declaration. Stale declarations waste tokens on every load and mislead future auditors about actual dependencies.

4. **Checker integrity at the diagnostic boundary.** Structural/reference self-tests belong to the pack audit or changed-canon diagnosis, not every ordinary dispatch; they do not require a runtime preload of this index or its reference bundle. For a full pack audit, run `./scripts/run-pack-audit.sh` once; it owns the reference self-test/full check. For an intentionally focused diagnosis, run `python3.11 workflow-shared-references/scripts/check_references.py --self-test` from the pack root. If the checker is missing, corrupted, or crashes, record `checker_integrity_fault`, preserve the actual failure, and inspect current `SKILL.md` and reference inventory read-only instead of trusting prose totals. Keep that diagnostic result fail-closed: inventory inspection does not turn a failed checker into PASS. This diagnostic boundary is not a blanket dispatch gate or a mandatory per-dispatch preload; do not recommend `--quick` checks for ordinary dispatch.

5. **Template drift after skill changes.** When a skill adds new output fields (e.g. task-planning adds e2e type, final-verification adds blocker labels), templates can lag behind. For a full pack change, run the canonical `./scripts/run-pack-audit.sh` once; it owns template consistency together with the other pack-local controls. Use `check_templates.py` directly only for an intentionally focused diagnosis.

## Do Not

- use this as an execution lane or task-specific workflow
- duplicate shared field definitions inside consumer skills when a reference file should hold the canon
- add reference files without indexing them here and updating actual consumer dependencies
- rename or remove shared references without running the pack structural audit afterward
