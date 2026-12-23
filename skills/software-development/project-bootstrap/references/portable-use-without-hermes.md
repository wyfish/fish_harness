# Portable Use Without Hermes Runtime

This pack is written as Hermes SKILL.md files, but the methodology can be used in other agent tools or as a human engineering process.

## Core Translation

| Hermes concept | Portable equivalent |
|----------------|---------------------|
| `claw-inspired-operator` | One controller prompt or team playbook entry point |
| Skill dispatch table | Decision tree in README/team handbook |
| `engineering-workflow-router` | Intake triage checklist |
| `design-spec` | Design doc / RFC template |
| `task-planning` | Issue/task breakdown template |
| `dual-review` | PR review checklist: acceptance then quality |
| `final-verification` | Definition-of-done evidence matrix |
| `workflow-shared-references` | Shared glossary and schema appendix |
| `workflow-pack-acceptance-suite` | Process audit checklist |

## Minimal Portable Bundle

For a non-Hermes team, copy these artifacts into a repo or handbook:

1. `project-bootstrap/references/one-page-routing-decision-tree.md`
2. `project-bootstrap/references/pack-architecture-overview.md`
3. `design-spec/templates/spec-template.md`
4. `task-planning/templates/task-plan-template.md`
5. `dual-review/templates/review-packet-template.md`
6. `final-verification/templates/evidence-matrix-template.md`
7. `compliance-audit/templates/commercial-operating-policy-templates.md`
8. `workflow-pack-acceptance-suite/templates/acceptance-evaluator-checklist.md`

## Prompt Wrapper for Other Agents

Use this compact controller prompt in tools that cannot load SKILL.md dynamically:

```text
You are using the software-development workflow pack methodology.
Route work first: fast, exploratory, lean, or full.
Fast: bounded local change, cheap validation, final verification required.
Exploratory: time-boxed experiment, close with evidence-backed keep/discard/reroute decision.
Lean: short spec/stub, bounded task/stub, TDD when behavior changes, dual-review, final-verification.
Full: design-spec approval, task-planning, implementation, dual-review, final-verification.
Do not claim completion without mapping acceptance criteria to concrete evidence.
Use security/release/observability/database/e2e/contract/performance/compliance/AI/data-quality checks when the change touches those risk surfaces.
```

## Human Process Checklist

At intake:
- What is the route: fast, exploratory, investigation, lean, full, hotfix, ai_release, or audit?
- What is the acceptance basis?
- What evidence will prove done?
- Which risk surfaces apply?

Before implementation:
- Is design needed?
- Is the task boundary small enough to review?
- Is TDD required, waived, or not applicable?

Before merge/completion:
- Did acceptance review pass?
- Did quality/security/specialized review pass?
- Are all checks current for this revision?
- Does final verification map every acceptance criterion to evidence?

## Limitations Outside Hermes

- No automatic skill loading; humans or wrapper prompts must choose the next checklist.
- No tool-enforced memory/state; store artifacts in repo paths such as `.workflow/state/` or `docs/evidence/`.
- No automatic related-skill resolution; keep links explicit in the handbook.
- No built-in audit script unless copied separately.

## Recommended Portable Directory

```text
.workflow/
  routing-decision-tree.md
  policies/
    definition-of-done.md
    review-policy.md
    release-policy.md
  templates/
    spec-template.md
    task-plan-template.md
    review-packet-template.md
    evidence-matrix-template.md
  state/
    specs/
    plans/
    reviews/
    verification/
docs/evidence/
```
