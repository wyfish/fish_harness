# Acceptance References Index

Full catalog of reference files, scripts, and templates for the workflow-pack-acceptance-suite.
Loaded from `workflow-pack-acceptance-suite/SKILL.md` — kept separate to keep the skill compact.

## Reference Files

| File | Purpose |
|------|---------|
| `references/pack-audit-methodology.md` | Structural audit dimensions and fix patterns |
| `references/commercial-readiness-evaluation.md` | 9-dimension evaluation framework with P0/P1/P2 gap classification and phased roadmap |
| `references/gate-discipline-verification-pattern.md` | Semantic gate skill checks for Track C Gate Discipline scoring — regex patterns, false-negative avoidance, scoring guidelines |
| `references/qualitative-pack-evaluation-rubric.md` | Executive rubric for pack completeness, efficiency, redundancy, clarity, consistency, and commerciality |
| `references/structural-audit-script.md` | Quick structural audit script (version, pitfalls, reference checks) |
| `references/full-audit-script.md` | **Full audit script** — all 7 checks in one pass: versions, duplicates, staleness, sizes, canon source, shared ref integrity, full island analysis |
| `references/structural-hardening-checks.md` | Supplemental hardening checks: empty mandatory sections, title drift, malformed tables, missing support files, poisoned stubs, semantic drift |
| `references/commercial-hardening-to-95.md` | Playbook for moving a structurally sound pack from low-90s to ~95 |
| `references/commercial-release-acceptance-workflow.md` | Final commercial-release gap procedure: Track B rerun, methodology repair, version bump, changelog, release notes |
| `references/track-d-live-validation-recipe.md` | Track D live validation recipe with minimal TODO app, TDD evidence, real HTTP separation |
| `references/external-readiness-and-ai-acceptance-upgrade.md` | Repeatable pattern for upgrading packs with blind-test protocol, TC7 AI acceptance, eval fixtures |
| `references/last-known-acceptance-status.md` | Current compact acceptance snapshot and pointers to detailed maintainer records |
| `references/pack-health-checklist.md` | 6-phase audit checklist for pre-commit or quarterly health scans |
| `references/hardcoded-path-audit-pattern.md` | Pattern for detecting user-specific hardcoded paths in general-purpose skills |
| `references/usage-feedback-telemetry-model.md` | Privacy-preserving usage feedback schema and metrics |
| `references/pilot-blind-test-protocol.md` | Real-participant blind-test protocol for replacing simulated evidence with pilot data |
| `references/live-model-eval-protocol.md` | Cross-model live evaluation protocol for route, gate, compact-output, and evidence behavior |
| `./docs/ci-audit-workflow.md` | Repository-local CI audit workflow |
| `scripts/commercial-hardening-audit.py` | Combined structural + hardening audit script |

> **Note:** The 11 files referenced above (qualitative-pack-evaluation-rubric,
> structural-audit-script, structural-hardening-checks, commercial-hardening-to-95,
> commercial-release-acceptance-workflow, external-readiness-and-ai-acceptance-upgrade,
> pack-health-checklist, hardcoded-path-audit-pattern, usage-feedback-telemetry-model,
> pilot-blind-test-protocol, live-model-eval-protocol) were archived to
> `docs/maintainers/audit-archive/` (2026-08-21). Their index entries above are
> kept for reference; load them from `../../docs/maintainers/audit-archive/`.

## Templates

| File | Purpose |
|------|---------|
| `templates/complex-acceptance-cases.md` | C1-C11 detailed scenario specifications |
| `templates/ai-llm-acceptance-cases.md` | TC7 AI/LLM product acceptance cases |
| `templates/ai-llm-acceptance-run-report.md` | TC7 results recording template |
| `templates/acceptance-evaluator-checklist.md` | Evaluator's step-by-step checklist |
| `templates/acceptance-run-report.md` | Results recording template |

## Cross-Skill References

| File | Purpose |
|------|---------|
| `project-bootstrap/references/30-minute-adoption-guide.md` | Team onboarding session guide for pilot rollout |
| `project-bootstrap/templates/pack-profile-mode-guide.md` | Operating-mode policy guide for solo-fast, team-standard, and regulated teams |