# AGENTS.md — Canonical Template

This is the template used to generate AGENTS.md for any project. Keep this
file updated when the methodology changes, then regenerate AGENTS.md.

## Structure (8 sections, target <5KB)

```
1. Core Principles (4 rules, one-liners)
2. Execution Lanes (table: lane | when | key rule, 6 rows)
3. Mandatory Gates (numbered with checkboxes, lean/full)
4. TDD Contract (table: task type | TDD | notes)
5. Delta Specs (ADDED/MODIFIED/REMOVED template with short example)
6. Output Discipline (compact format example)
7. Recovery (earliest unresolved gate rule)
8. Quick Start (example user requests → lane)
```

## Writing Rules

- **Tables over prose** for lane/gate/TDD info — scannable by agents
- **Checkboxes `[ ]`** for gate steps — completion tracking
- **Imperative**: "Route before code" not "You should route before code"
- **Compact output block**: `route: ... | phase: ... | active: ...`
- **End with Quick Start**: gives the agent concrete pattern recognition
- **Under 5KB**: put full detail in METHODOLOGY.md, keep AGENTS.md terse

## Lane Table Format

| Lane | When | Key Rule |
|------|------|-----------|
| Fast | Typo, config, trivial bug | One narrow test |
| Exploratory | "How does X?", prototype | Time-box, never claim done |
| Lean | Bounded feature | Spec → tasks → review → verify |
| Full | Architecture, multi-component | Design approval first |
| Hotfix | SEV0/SEV1 incident | Mitigation first, NEVER skip review |
| AI Release | AI behavior change | 5-phase composite |

## Quick Start Examples

Must include all 8 lanes with realistic examples:

```
"Fix typo in config.yaml"               → fast
"How does the auth middleware work?"      → exploratory
"Add CSV export with column selection"   → lean
"Redesign billing for multi-tenant"      → full
"Payment API returning 500 in prod"       → hotfix
"Switch from GPT-4 to Claude summaries"  → ai_release
```
