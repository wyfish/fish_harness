---
name: project-bootstrap
description: Start a new project or onboard to the workflow pack.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [bootstrap, onboarding, quickstart, project-setup, glossary, essentials]
    related_skills: [claw-inspired-operator, ci-cd-integration, workflow-pack-acceptance-suite, language-debuggers, profile-skill-sync]
---

# Project Bootstrap

## Role

This is the pack entry point. Load this skill first when you are new to the software-development pack, starting a new project, or onboarding a team. All other pack skills assume you have read this.

## Canon Source

This is the onboarding entry point for the software-development pack. Runtime workflow canon remains in `workflow-shared-references/SKILL.md`; this skill summarizes it for adoption and points execution back to `claw-inspired-operator`.

## Enter When

- Starting a new software project from scratch
- Onboarding to the pack for the first time
- Setting up a team's development environment
- You don't know which skill to load — start here
- A new team member asks "how do I get started?"

## First 5 Minutes

If you have exactly 5 minutes, know this:

1. **The operator handles everything.** Load `claw-inspired-operator` — it's the single execution controller that dispatches to every other skill in the pack. You don't need to memorize the whole pack; just tell the operator what you want to do and it routes you.

2. **Every task gets routed.** The operator uses `engineering-workflow-router` to classify your work into fast, exploratory, investigation, lean, full, hotfix, ai_release, or audit. Then it loads the right execution lane automatically.

3. **The four lanes:**
   - Tiny fix (typo, one-line change) → `fast-path-execution`
   - Experiment / spike / "try something" → `exploratory-spike-execution`
   - Bounded feature with clear scope → `lean-disciplined-execution`
   - Architecture change / complex feature → `design-spec` → `task-planning`

4. **The four gates** (for non-fast work): Design → Plan → Review → Verify. The operator enforces them — you don't need to track them manually.

That's the whole pack in 5 minutes. The operator orchestrates everything; you just describe what you're building.

## Pack Architecture and Glossary

For the full architecture map and glossary, use `references/pack-architecture-overview.md`.
Runtime rule: do not choose skills from the map directly when the next step is unclear; load `claw-inspired-operator` and let it dispatch.

## New Project Setup

### Minimum Directory Structure

```
my-project/
├── .github/
│   └── workflows/
│       └── ci.yml              # CI pipeline (from ci-cd-integration)
├── .pre-commit-config.yaml     # Pre-commit hooks
├── src/                        # Application code
├── tests/                      # Tests
├── docs/
│   ├── adr/                    # Architecture Decision Records
│   └── runbooks/               # Operational runbooks
├── migrations/                 # Database migrations (if applicable)
├── .hermes/
│   └── state/                  # Pack state artifacts (specs, plans, reviews)
│       └── context.yaml        # Project context (auto-injected into AI prompts)
├── pyproject.toml              # Or package.json, Cargo.toml, go.mod
├── CHANGELOG.md
├── README.md
└── .gitignore
```

### Project Context Configuration

Generate `.hermes/state/context.yaml` from `templates/project-context-template.yaml`.
This file is injected by the operator at dispatch time — no need to manually
declare tech stack, conventions, or constraints in every prompt.

```bash
cp ~/.hermes/skills/software-development/project-bootstrap/templates/project-context-template.yaml \\
   .hermes/state/context.yaml
# Edit to match your project
```

**What context does:**
- **tech_stack** — injected at the start of every lane dispatch
- **conventions** — injected before implementation and review
- **constraints** — injected before design and verification
- **context_rules** — per-artifact rules (proposal/specs/design/tasks)

Update context.yaml whenever your tech stack or conventions change.
The operator reads it fresh on every dispatch — changes take effect immediately.

### Initialize the Project with Hermes Profile

```bash
# 1. Create the Hermes project profile
~/ai_tools/create-hermes-project/create-hermes-project.sh .

# 2. Run Hermes in this project
./run-hermes.sh

# 3. Inside Hermes: load the bootstrap
# (the controller will load project-bootstrap automatically on first run)
```

### Commercial Adoption Bundle

For team or customer-facing rollout, use the bundled templates before the first pilot. For a practical first-week rollout, use `references/first-week-adoption-demo.md`; when users are unsure how to route work, use `references/one-page-routing-decision-tree.md`.

| Template | Purpose |
|----------|---------|
| `templates/commercial-adoption-checklist.md` | Phase-by-phase adoption checklist from readiness through operating rhythm |
| `templates/team-rollout-playbook.md` | 30-minute team training agenda, first pilot guidance, rollout roles, objections, retrospective prompts |
| `references/30-minute-adoption-guide.md` | Compact meeting agenda and first-demo script for introducing the pack to a team |
| `templates/pack-profile-mode-guide.md` | solo-fast, team-standard, and regulated operating-mode policy guide |
| `references/first-week-adoption-demo.md` | Day-by-day pilot path for fast fix, lean feature, E2E verification, release gate, and retrospective |
| `references/one-page-routing-decision-tree.md` | One-page route-to-skill decision tree, including AI/LLM product paths |
| `references/blind-test-feedback-fixes.md` | Post-blind-test fix guide for onboarding, routing, gate, output, and evidence friction |
| `templates/one-shot-validation.md` | 5-minute smoke test prompt: create hello.py, run it, verify completion. Also covers new project initialization & troubleshooting. |

Minimum commercial adoption evidence:
- named adoption owner
- pilot feature selected and scoped
- CI and review expectations stated
- incident owner/channel known for production systems
- `.hermes/state/` persistence policy chosen
- final verification evidence retention path chosen
- operating mode chosen: solo-fast, team-standard, or regulated

### Set Up CI Immediately

Don't wait. CI from day one:

```bash
# From ci-cd-integration skill — copy the GitHub Actions template
mkdir -p .github/workflows
# Load ci-cd-integration for the exact template
```

### Set Up Pre-Commit Hooks

```bash
pip install pre-commit
# Copy .pre-commit-config.yaml from ci-cd-integration skill
pre-commit install
pre-commit run --all-files
```

## Commercial Operating Policies

For Definition of Done, review, release, incident, evidence-retention, and exception-policy templates, use `compliance-audit/templates/commercial-operating-policy-templates.md`.

## Training & Onboarding Resources

**Quickstart (5 minutes):** `QUICKSTART.md` (English) or `QUICKSTART.zh-CN.md` (中文) — the fastest path to productive use.

**Self-paced learning:** load this skill first (project-bootstrap), skim the quickstart for the 5-minute overview, then let `claw-inspired-operator` handle routing for your first real task.

**One-shot validation:** use `templates/one-shot-validation.md` — a 5-minute smoke test that creates hello.py, runs it, and verifies the full pack pipeline end-to-end. Run this before your first real task to confirm the pack, env, and Hermes are wired correctly.

### Interactive Route Selection

For a self-guided Q&A flow that routes you to the right lane without understanding the full pack: `references/interactive-onboarding-wizard.md`. Answer 4-6 questions about your task and get a direct recommendation.

### End-to-End Walkthroughs

For complete, artifact-level walkthroughs showing every gate output: `references/end-to-end-case-walkthroughs.md`. Three cases:
1. **Bug fix** (fast lane, 20 min) — CSV export truncation
2. **New feature** (lean lane, 3 hours) — date-range filter with 2 developers
3. **AI model switch** (ai_release lane, 3 days) — GPT-4 → Claude Sonnet with eval + canary rollout

Each walkthrough shows the exact artifacts produced at each gate (spec, plan, review, verification).

## Common Workflow Examples

For detailed onboarding examples, use `references/common-workflow-examples.md`.

## Skill Loading Decision Tree

For the one-page route-to-skill decision tree, use `references/one-page-routing-decision-tree.md`.

Default rule: when unsure, load `claw-inspired-operator`; it dispatches to the right skill and preserves the required gates. The reference page exists for onboarding and training, not as a second controller.

## Pitfalls

1. **Trying to learn all pack skills before starting.** Don't. The operator orchestrates everything. Describe what you're building and it routes you to the right lane and gates.

2. **Skipping the router and going straight to implementation.** Every task needs a route classification. If you skip the router, you're executing without knowing whether you should be in fast, lean, exploratory, or full mode.

3. **Treating fast-path as the default.** Fast is for trivial work ONLY. If there's any ambiguity, the router will classify it as lean — that's intentional. Lean is the safe default for bounded but non-trivial work.

4. **Not setting up CI on day one.** CI catches issues when they're cheapest to fix. 10 minutes of CI setup saves hours of debugging later.

5. **Assuming the pack replaces human judgment.** The pack is a methodology, not a replacement for engineering decisions. Gates help you not skip steps; they don't make the decisions for you.

## Do Not

- Skip project-bootstrap and try to figure out the pack by loading skills randomly
- Start a project without CI, pre-commit hooks, and a README
- Assume you need to know every pack skill to be productive
- Let a new team member start without pointing them to this skill first