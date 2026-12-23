# Software-Development Pack Architecture Overview

Use this reference for onboarding and training. Runtime execution should still enter through `claw-inspired-operator`; this page is not a second controller.

## Pack Architecture

This is a conceptual map, not an exhaustive inventory. Derive current skill totals from the live pack/checker output.

### Core Workflow

| Skill | Role |
|-------|------|
| `claw-inspired-operator` | Execution controller. Dispatches to everything else; it loads only the next needed skill. |
| `engineering-workflow-router` | Classifies new work into fast/exploratory/investigation/lean/full/hotfix/ai_release/audit. |
| `engineering-workflow-router` | Resumes interrupted exploratory/lean/full work at the correct gate. |

### Execution Lanes

| Skill | Route | When |
|-------|-------|------|
| `fast-path-execution` | fast | Trivial fix, ultra-small, low risk. |
| `exploratory-spike-execution` | exploratory | Time-boxed experiment, spike, prototype. |
| `lean-disciplined-execution` | lean | Bounded feature, medium scope. |

### Gate Chain

| Skill | Order | Purpose |
|-------|-------|---------|
| `design-spec` | 1st | Write and approve design before broad implementation. |
| `task-planning` | 2nd | Break approved spec into small executable tasks. |
| `dual-review` | 3rd | Review each task: acceptance first, then quality. |
| `final-verification` | 4th | Map acceptance criteria to evidence before completion. |

### Quality Helpers

| Skill | When |
|-------|------|
| `test-driven-development` | Writing feature/bugfix/behavior-change code. |
| `subagent-driven-development` | Delegating tasks to parallel workers. |
| `systematic-debugging` | Debugging a failure: reproduce, investigate, fix. |
| `e2e-testing` | End-to-end browser/user-journey and integrated workflow tests. |
| `llm-evaluation` | Prompt/model/agent/tool-use behavior evaluation and regression gates. |
| `ai-product-release` | AI release gate for model/provider/prompt rollout, fallback, rollback, and observability. |
| `data-quality-review` | Dataset, eval-set, retrieval corpus, labeling, privacy, leakage, and drift review. |

### Infrastructure

| Skill | When |
|-------|------|
| `security-review` | Reviewing for vulnerabilities, scanning dependencies. |
| `ci-cd-integration` | Setting up GitHub Actions, GitLab CI, or pre-commit hooks. |
| `database-migration` | Schema changes, data migrations, backfills. |
| `release-management` | Versioning, changelogs, deployment, rollback. |
| `documentation-standards` | Writing README, ADR, API docs, runbooks. |
| `observability-standards` | Logging, metrics, tracing, alerting. |
| `team-coordination` | Multi-developer workflows and human review delegation. |
| `performance-testing` | Load tests, benchmarks, profiling, SLO validation. |
| `contract-testing` | Pact consumer-driven tests and OpenAPI schema compliance. |
| `incident-response` | Production incidents, outages, degradation, postmortems. |

### Meta and Supporting

| Skill | Purpose |
|-------|---------|
| `language-debuggers` | Python and Node.js debugger commands. |
| `hermes-agent` (global) | Author or repair Hermes skills — lives outside the pack. |
| `profile-skill-sync` | Sync global skills into isolated project profiles. |
| `workflow-shared-references` | Canonical shared definitions. |
| `workflow-pack-acceptance-suite` | Test the pack itself. |
| `compliance-audit` | SOC2, GDPR, HIPAA compliance review. |

## Pack Glossary

| Term | Definition |
|------|------------|
| Route | Execution class: fast, exploratory, lean, or full. |
| Lane | Execution path: fast-path, exploratory-spike, or lean-disciplined execution. |
| Gate | Mandatory checkpoint: design, planning, review, verification. |
| Operator | The single execution controller: `claw-inspired-operator`. |
| Router | A skill that classifies or resumes route state. |
| Spec | Approved design artifact. |
| Plan | Task decomposition from `task-planning`. |
| Task packet | Executable unit with acceptance basis, scope, checks, TDD status, done definition, and next. |
| Review batch | Multiple microtasks reviewed together under one shared acceptance basis. |
| Dual review | Two-pass review: acceptance first, quality second. |
| Evidence | Concrete proof: test output, screenshot, log, command output, or documented observation. |
| Stale | Artifact/review whose basis no longer matches current revision. |
| Superseded | Artifact replaced by a newer canonical version. |
| Lineage | Chain from canonical artifact to revisions and superseded versions. |
| Ultra-small shortcut | Condensed fast-path for single-surface, single-goal, trivially verifiable changes. |
| Spec-lite | Compact lean spec when acceptance is already explicit. |
| Idempotent | Operation producing the same result when run multiple times. |
| RED/GREEN/REFACTOR | TDD cycle: write failing test, make it pass, improve structure. |
