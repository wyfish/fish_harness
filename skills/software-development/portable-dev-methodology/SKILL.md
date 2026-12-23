---
name: portable-dev-methodology
description: "Tool-agnostic methodology packs (AGENTS.md) for AI assistants."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [portable, multi-tool, methodology, export, cross-platform]
    related_skills: [software-development, project-bootstrap]
    source_pack: software-development v3.13.4
---

# Portable Dev Methodology

## Canon Source

Shared lazy index: `workflow-shared-references/SKILL.md`. Route truth: `workflow-shared-references/references/route-contracts.json`. Resolve only the selected route/stage's needed reference, not the whole bundle. Additional on-demand dependencies: `references/pack-field-canon.md`, `references/shared-outcome-schema.md`, `references/shared-fault-taxonomy.md`, `references/shared-workflow-guardrails.md`.

Skill-local detail (load on demand): `references/infrastructure-patterns.md`, `references/platform-layers.md`, `references/file-architecture.md`, `references/pitfalls-casebook.md`.

## Tool Adapter Strengthening Pattern

When a tool adapter is too thin, use the 9-step strengthening template (model/lane table, gate×tool mapping, tool-specific rules, pitfalls) — full pattern: `references/tool-adapter-strengthening-pattern.md`.

### Hardening Audit References

- `templates/state-gitignore.txt` is the local state-exclusion template; verify the actual target before installation rather than assuming a dated audit gap still exists.
- Hardcoded user paths in grep examples are documentation-only, not runtime defaults.
- Cross-pack template references in backticks can trigger audit false positives (see Pitfall 31).
The portable pack it creates and maintains lives independently at
`~/ai_tools/portable-dev-pack/`.

Pack audit methodology: `references/pack-scoring-framework.md`.
Testing protocol: `references/portable-pack-testing-protocol.md`.
Version bump & release: `references/version-bump-and-release-runbook.md` (scattered version-string checklist + git-archive-from-tag release + test-cache untrack).
Install script pattern: `references/install-sh-pattern.md`.
AGENTS.md template: `references/agents-md-template.md`.
Tool adapter pattern: `references/tool-adapter-pattern.md`.
Tool adapter enrichment: `references/tool-adapter-enrichment.md` (Codex case study).
Tool adapter scoring: `references/tool-adapter-scoring.md` (dual-rubric: 8-dim weighted for AI tools, 6-dim weighted for platform adapters).
Latest model research: `references/latest-model-research.md` (dated snapshot, research protocol).
Pitfalls template: `references/tool-adapter-pitfalls-template.md` (6-category template, anti-patterns).
Score history: `references/tool-adapter-scores-2026-06-12.md` (dated snapshot, score trajectory, 9-adapter coverage).
Enterprise compliance: `references/enterprise-compliance-patterns.md` (audit chain, SBOM, SoD, approval workflow).
Extension layer pattern: `references/extension-layer-pattern.md` (8-step guide for adding new platform support).
Recovery enrichment: `references/recovery-enrichment-pattern.md` (5-scenario template, before/after comparison).

## Role

Create and maintain tool-agnostic methodology packs derived from the Hermes
software-development pack. The portable distribution lives independently at
`~/ai_tools/portable-dev-pack/`; its `manifest.yaml` owns current version and
inventory, and the external portable runner
`~/ai_tools/portable-dev-pack/scripts/test_suite.py` owns executable test
registration (not a skill-local support file). This
skill is an on-demand methodology index, not a duplicate release/count ledger.
Read the live manifest and route contracts only when the current task needs them;
do not preload the portable pack or copy dated counts into active guidance.

## Enter When

- User wants to use the Hermes methodology with non-Hermes tools
- Creating a portable, standalone version of the development discipline
- Setting up a project that needs AGENTS.md / CLAUDE.md / .cursorrules
- Onboarding a team that uses multiple AI tools but wants consistent methodology
- Syncing the portable pack after Hermes pack changes
- Updating tool adapter model tables and feature references when tools release new versions
- Adding a new platform/ecosystem layer (mobile, mini program, game engine, desktop, IoT)
- Adding compliance/audit capabilities (SOC2, ISO 27001, GDPR, HIPAA)
- Strengthening tool adapters (gate mapping, pitfalls, model tables)
- Running a quality audit or version unification pass on the portable pack

## Core Concepts

### What Gets Extracted

From the full Hermes pack, extract:

| Layer | What | Format |
|-------|------|--------|
| **Philosophy** | Route-first, design-before-code, review-gate, evidence-verify | Prose |
| **Lanes** | Registered routes and entry/exit rules from the route-contract JSON; no independent lane list here | Table + rules |
| **Gates** | Selected-route gate order, review cardinality, evidence and exit requirements from route-contract JSON; preserve explicit PASS/FAIL | Checklist |
| **TDD contract** | RED→GREEN→REFACTOR, waiver rules, per-task-type status | Table |
| **Delta specs** | ADDED/MODIFIED/REMOVED format for brownfield | Template |
| **DB migration gate** | Joint gate checklist for code+schema changes | Checklist |
| **Brownfield patterns** | Characterization tests, Strangler Fig, risk escalation | Rules |

### What Stays Hermes-Specific

Port methodology enforcement scripts (lane contract, gate check, review freshness,
etc.) — these are pure Python and read from `.state/`. Do NOT port: Hermes runtime
features (`skill_view()` loading, `delegate_task`, profile management, cronjob
integration), semantic cross-task validators, intelligent recovery predictors,
or full autonomous multi-agent orchestration. The portable pack provides the
patterns for these (ENTERPRISE.md Section 3) without the runtime automation.

### Parity Upgrade Pattern (v1.2.0)

When the Hermes pack adds methodology-enforcement scripts that read from
`.state/` and have no Hermes-specific dependencies, create simplified portable
versions:

| Hermes Script | Portable Version | What It Does |
|---------------|-----------------|--------------|
| lane_contract_validator.py | lane-contract.py | Registered-route entry validation |
| gate_enforcer.py | gate-enforce.py | Gate enforcement (CI / explicit invocation) |
| pre_dispatch_validator.py | preflight.py | Parallel task conflict checker |
| distributed_lock.py | file-lock.py | TTL advisory file lock |
| team_dashboard.py | team-status.py | Real-time team dashboard |
| review_notifier.py | review-alert.py | Pending review alerts |
| sla_tracker.py | sla-check.py | SLA/SLO compliance tracker |

Porting rules: Pure Python stdlib, read from `.state/`, support `--json`, strip Hermes-specific features.

### Infrastructure & platform detail (moved to references)

- Infrastructure patterns (shared defs, unified CLI, plugin manifest, CI workflow, modular split, anti-fabrication, watchdog, prose count sync, install migration): `references/infrastructure-patterns.md`
- Platform layers (WeChat mini program, enterprise compliance, mobile): `references/platform-layers.md`
- Portable pack file architecture tree: `references/file-architecture.md`

## Keep in Sync

When the Hermes pack changes, sync the portable pack. Full 20-row sync matrix (per change-type → exact files to update) and version-bump rules: `references/keep-in-sync-table.md`.

**Full maintenance checklist:** `references/sync-maintenance-checklist.md` — run after every batch of changes. Covers count consistency across all docs, test suite registration, Hermes cross-references, and create-hermes-project.sh check.

## Testing Protocol

For portable-pack changes, run the commands below from the **external portable
pack root** `~/ai_tools/portable-dev-pack/`; the test_suite.py runner in these
commands is external, not a support file supplied by this skill. Test totals
come from actual runner output and the manifest, not this index:

1. Syntax — compile-check all .py files
2. Self-test (quick) — `python3 scripts/test_suite.py --quick`
3. Self-test (full) — `python3 scripts/test_suite.py`
4. E2E (standalone) — `python3 scripts/test_suite.py --e2e`
5. Install — dry-run, fresh install, `--update` on existing
6. Boundary — empty .state/, missing plan.json, unknown route, double-release, .state/ exclusion from git diff

## Pitfalls

Top operational traps. Full 39-item casebook with root causes and fixes: `references/pitfalls-casebook.md`.

1. **Over-porting.** Port methodology and .state/-based scripts only; never Hermes runtime features.
2. **AGENTS.md too long.** Keep under 5KB (8KB max); full detail lives in METHODOLOGY.md.
3. **Forgetting AGENTS.md ↔ METHODOLOGY.md dual update.** AI reads one, humans the other.
4. **Version/prose count drift.** From the external portable root, inspect `python3 scripts/sync-counts.py --help` and read-only `--json` first. Actual write commands are `python3 scripts/sync-counts.py --update-manifest` (manifest) and `python3 scripts/sync-counts.py --fix` (multiple docs, including external docs); CLI has no dry-run flag. Preview exact affected files before writes, restrict to authorized scope, and preserve dated history. Derive test counts from live ALL_SCRIPTS/E2E_TESTS registration and actual runner results, never stale manifest totals or subagent summaries (casebook #30).
5. **Adapter model tables go stale in 2 months or less.** Re-audit MONTHLY — the 2026-06 → 2026-08 window saw a MAJOR generation jump across every tool (Claude 4→5, Gemini 2.5→3.x, Kimi K2→K3, Codex 5.5→5.6). Date-stamp each audit snapshot (casebook #22-23).
6. **Pitfalls section is the highest-ROI adapter addition.** Use the 6-category template in `references/tool-adapter-pitfalls-template.md`; concrete numbers only (casebook #24).
7. **Cross-pack template references trigger audit false positives.** No backtick-quoted paths for files outside this skill directory (casebook #31).
8. **Independent review gate sync touches 14+ files.** Always carry the full (a)(b)(c)(d) scope; gate-chain drift is not caught by sync-counts.py (casebook #39).
9. **test_suite.py registration is manual.** Add new scripts to ALL_SCRIPTS; place the E2E_TESTS dict after test function definitions (casebook #26, #36).
10. **Scoring files move together.** The rubric (`references/tool-adapter-scoring.md`) is authoritative — derive CHANGELOG claims from it (casebook #29).
11. **Ultra definition is not portable exit support.** Ultra is model-independent methodology; the current portable generic conclusive L0 replay cannot prove behavioral sufficiency and conservatively rejects UNKNOWN, even with actual assertions and fresh bindings. Preserve the main Hermes canon capability; this portable limitation does not declare it prohibited there. Recover with fresh normal-fast eligibility, implementation-generated candidate/mode/eligibility binding and actual inline L1 verification, not a mode-label edit or forged binding.
12. **Keep this index count-free.** Version, inventory, and test totals belong to the live portable manifest and executed runner output; do not duplicate mutable totals in Role or Testing Protocol (casebook #38).
12. **External ai_tools docs need three-point sync.** Section heading version, scale table, and ASCII comparison diagram (casebook #35).

## Do Not

- Include Hermes-specific commands in portable docs
- Create tool adapters requiring Hermes features
- Make AGENTS.md >8KB (5KB ideal)
- Overwrite existing project files during install (use --update for intentional overwrites)
- Store portable pack inside Hermes skills directory
- Let test_suite skip cwd-restore on smoke tests
- Use loop-based argparse with mixed types
