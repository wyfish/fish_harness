# Software Development Skills Pack — Full Consistency Audit

- Date: 2026-07-14
- Scope: `~/.hermes/skills/software-development/`
- External consistency scope: `~/ai_tools/portable-dev-pack/`, the workflow/training docs, and `create-hermes-project.sh`
- Pack version: 3.2.0
- Verdict: COMPLETE — all repaired checks pass

## Inventory

- 41 skills total: 40 sub-skills + root entry skill
- Version distribution: 35 skills at 3.1.0; 6 content-changed skills at 3.2.0
- 31 functional Python scripts + 1 shell audit launcher
- 16 shared references
- 44 templates
- 6 lanes
- 5 mandatory lean/full gates

## Confirmed Findings and Repairs

| Severity | Finding | Repair |
|---|---|---|
| High | `sync-external-docs.py` omitted the root entry skill, chose the majority version (3.1.0) as canonical, and counted the shell launcher as a functional script. It proposed corrupting correct external metrics. | Root skill included; canonical version comes from root frontmatter; public script metric counts the 31 Python tools. |
| High | Portable script version test accepted any output containing “portable”, allowing 23 scripts that reported v3.0.0 to pass under pack v3.2.0. | All active portable script version constants aligned to 3.2.0; test now requires exact current version. |
| Medium | Internal gate audit failed because the operator hotfix route said only “L4 verify” while the entry explicitly named `final-verification`. | Operator route now explicitly says `final-verification` (L4). |
| Medium | `check_references.py` could not parse the operator's compact `Depends on:` syntax; self-test always failed and full totals omitted the root entry. | Parser accepts both dependency phrases; root entry included; self-test and 41-skill full check pass. |
| Medium | `check_templates.py` omitted the root entry skill from totals. | Root entry included; total is 41. |
| Medium | Root README files told users to start directly at the operator, bypassing the mandatory entry skill, and showed five changed skills at stale 3.1.0 versions. | EN/ZH entry guidance and inventory versions synchronized. |
| Medium | Portable README headers reported 26 scripts although manifest/filesystem reported 27. | Both headers corrected to 27; count checker coverage expanded. |
| Medium | Active adapter/scoring references still defined four gates. | Four active references updated to five gates. |
| Low | Hardening audit produced three avoidable support/path false positives. | Reworded cross-pack examples and replaced hardcoded user paths; hardening now passes 8/8. |
| Low | `profile-skill-sync` described 40 sub-skill files as the full pack total. | Clarified 40 sub-skills + root entry = 41. |
| Low | CHANGELOG and last-known acceptance status did not describe v3.2.0 or the current checker state. | Added v3.2.0 audit entry and refreshed acceptance evidence. |

## Runtime Evidence

| Check | Result |
|---|---|
| Commercial hardening audit | PASS: structural 9/9; hardening 8/8 |
| Internal integrity audit | PASS: 5/5 |
| Reference checker self-test | PASS |
| Reference full check | PASS: 41 total; 36 resolved; 5 standalone; 0 broken |
| Template consistency | PASS: 41 total; 0 mismatches; 0 errors |
| External sync dry-run | PASS: v3.2.0; 41 skills; 31 scripts; 16 refs; both docs already synchronized |
| Portable script checks | PASS: 135/135 |
| Portable E2E | PASS: 14/14 |
| Portable aggregate | PASS: 149/149 |
| Portable prose/manifest count check | PASS: no drift |
| Syntax | PASS: 61 Python files + 4 shell files; 0 failures |
| README inventory vs frontmatter | PASS: 40/40 rows in both EN and ZH; 0 mismatches |
| `create-hermes-project.sh` | PASS: v3.2.0; Typical flow includes independent reviewer with grep+compile+logic+runtime |

## Semantics Verified

- Unified entry: `software-development` delegates to the sole controller.
- Lanes: fast, exploratory, lean, full, hotfix, AI release.
- Lean/full gates: spec, plan, independent review, dual review, final verification.
- Independent review requires all four evidence classes: grep/AC traceability, compile/build, logic analysis, and runtime behavior.
- Enforcement chain is consistent: L0 AGENTS.md, L1 memory mandate, L2 gate enforcer, L3 watchdog.
- Hotfix retains dual review and final verification L4.
- Lean/full final verification remains delegated and evidence-backed.

## Historical References Retained

Old version/count strings inside changelog history, release notes, examples, audit lessons, and “stale-pattern” documentation were retained where they are explicitly historical or illustrative. They are not current-state claims.
