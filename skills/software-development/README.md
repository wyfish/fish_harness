# Software Development Skills Pack

A disciplined Hermes software-development workflow pack installed under `~/.hermes/skills/software-development/`.

The pack turns software requests into controller-visible execution with explicit routing, readiness, design, planning, review, recovery, and final-verification gates. It favors the smallest truthful artifact that preserves safe execution and clean resume state.

For installation and troubleshooting, see `INSTALL.md`. For Chinese documentation, see `README.zh-CN.md`. New users start with `QUICKSTART.md` (English) or `QUICKSTART.zh-CN.md` (中文) — 5 minutes to productive.

## Default entry

Load `software-development` for every software task; it immediately delegates to `claw-inspired-operator`.

`claw-inspired-operator` is the sole execution controller for the pack. It classifies new work into one of eight routes — fast, exploratory, investigation, lean, full, hotfix, ai_release, or audit — then loads only the next required skill, keeps `todo` aligned for multi-step work, and stops only at a truthful pause, route-specific closeout, report delivery, or verified completion.

## Contract and evidence boundaries

Machine truth: `workflow-shared-references/references/route-contracts.json`. Apply complete predicates in precedence hotfix → ai_release → audit → investigation → exploratory → fast → lean → full. All eight routes resume through the same router.

Checks are staged: `classification` assesses present scope/authority without future spec/plan/eval evidence; `implementation`, `release`, and `exit` require only their registered stage evidence. Normal fast uses inline L1 / eligible ultra inline L0; neither loads independent-review, dual-review or final-verification. Lean/full preserve independent review (one/two reviewers), acceptance + quality dual-review, and a separately delegated final-verification (L2+/L3+).

Before project writes, follow the controller's **Tool Guard — Before Modification** (`claw-inspired-operator/SKILL.md`): actual `engage → record`, current root/session authority and fail-closed checks. A signed no-verify waiver is required for hook bypass; `--force` is not recovery. Local tokens/hashes do not prove native session binding or skill loading. Exact guard semantics are in the controller's on-demand enforcement reference.

Events, recovery and archive tools are explicitly invoked local controls, not an asynchronous recovery service. Archive receipts bind checked evidence/digests and candidate lineage; a manifest alone is not acceptance. Load only the next needed reference; run expensive shared checks once and reuse fresh artifacts. CI de-duplication is not a measured token-billing reduction.

Current optimization candidate: implementation in progress, exact-candidate independent sign-off pending. Historical scores/tests are not current acceptance. See `workflow-pack-acceptance-suite/references/last-known-acceptance-status.md` and `METHODOLOGY.md`.

## Current skill inventory

| Skill | Version | Current role |
| --- | --- | --- |
| **Controller & Routers** | | |
| `claw-inspired-operator` | 3.13.4 | Default execution controller. Routes, gates, executes, reviews, and verifies with minimal recoverable state. |
| `engineering-workflow-router` | 3.13.4 | Classifies new work into all eight routes and returns resumed work in all eight routes to the earliest unresolved lawful gate. |
| **Lanes** | | |
| `fast-path-execution` | 3.13.4 | Executes clearly bounded low-risk work; includes permission enforcer and ultra-small shortcut. |
| `exploratory-spike-execution` | 3.13.4 | Time-boxed experiments, spikes, and prototypes with evidence-backed keep/discard decisions. (Supersedes old `spike`.) |
| `systematic-debugging` | 3.13.4 | Investigation lane diagnosis helper: reproduce, isolate, close out, then hand off authorized implementation. |
| `lean-disciplined-execution` | 3.13.4 | Lean lane: short spec, small plan, disciplined execution, review, verification. |
| `hotfix-execution` | 3.13.4 | Hotfix lane for SEV0/SEV1 incidents: skips design, closes the fix at L2, carries L4 on deploy (or an explicit deferred 24h obligation). |
| `ai-product-release` | 3.13.4 | Composite AI/LLM release: evaluate → gate → data quality → staged rollout → verify. |
| **Gates** | | |
| `design-spec` | 3.13.4 | Full-route design gate before broad implementation; includes spec-shortcut mode. |
| `task-planning` | 3.13.4 | Converts approved spec into executable tasks with checks, TDD, and Plan-Only mode. (Absorbed old `writing-plans`.) |
| `dual-review` | 3.13.4 | Mandatory task-level review gate: consumes independent-review evidence, runs acceptance + quality review. |
| `independent-review` | 3.13.4 | Mandatory pre-gate for lean/full: delegate_task subagents produce (a)(b)(c)(d) evidence. |
| `final-verification` | 3.13.4 | Final completion gate: evidence-mapped verification with green contract (L0-L4). |
| **Implementation Helpers** | | |
| `test-driven-development` | 3.13.4 | TDD helper: RED → GREEN → REFACTOR for behavior-changing work. |
| `subagent-driven-development` | 3.13.4 | Delegated implementation: explicit packets, two-stage review, human oversight, result caching. |
| `autonomous-multi-agent` | 3.13.4 | Parent-coordinated local multi-agent workflow: plan→spawn→collect→review→verify. Active control-plane: DAG deps, conflict detection, wave scheduling, result caching, and recovery planning. Native runtime is bounded by concurrency/depth; no durable distributed runtime or automatic coordinator failover. |
| `language-debuggers` | 3.13.4 | Interactive debugging: pdb/debugpy (Python), node inspect/CDP (Node.js/TS). |
| **Infrastructure** | | |
| `security-review` | 3.13.4 | Five-dimension security review: deps, secrets, injection, auth, config. |
| `ci-cd-integration` | 3.13.4 | CI/CD setup: GitHub Actions, GitLab CI, pre-commit hooks, pack audit CI. |
| `cloud-infrastructure` | 3.13.4 | Cloud infrastructure and IaC: Terraform, Pulumi, Docker, Kubernetes, topology, rollout, and drift. |
| `data-engineering` | 3.13.4 | ETL/ELT, data platforms, batch/stream pipelines, lineage, governance, backfills, and reconciliation. |
| `package-supply-chain` | 3.13.4 | Package publishing, SBOM, provenance, licensing, signing, registry, and dependency supply chain. |
| `domain-modeling` | 3.13.4 | Business rules, bounded contexts, domain language, user stories, and acceptance design. |
| `database-performance` | 3.13.4 | Query tuning, indexes, execution plans, pool/lock contention, and performance baselines. |
| `database-migration` | 3.13.4 | Schema/data migration safety: Alembic, Django, raw SQL, large-table strategies. |
| `release-management` | 3.13.4 | Full release lifecycle: semver, changelog, deploy strategies, rollback. |
| `documentation-standards` | 3.13.4 | Documentation standards: README, ADR, API docs, runbooks, inline docs. |
| `observability-standards` | 3.13.4 | Four pillars: structured logging, RED/USE metrics, tracing, alerting. |
| `inspecting-hermes-desktop-dom` | 3.13.4 | Read the live Hermes desktop DOM/CSS over CDP. |
| `python-ecosystem` | 3.13.4 | Python: asyncio, Pydantic, Poetry/uv, FastAPI, pytest fixtures, type system, project structure. |
| `incident-response` | 3.13.4 | Production incident: severity, mitigation-first, comms, postmortem. |
| `performance-testing` | 3.13.4 | Load testing, profiling, performance baselines, SLO-based criteria. |
| `contract-testing` | 3.13.4 | API contract tests: Pact, OpenAPI schema validation, CI integration. |
| `e2e-testing` | 3.13.4 | End-to-end testing: Playwright/Cypress, user journeys, flake triage. |
| `testing-strategy` | 3.13.4 | Unit/integration strategy, fixtures, mocks, flaky-test remediation, and evidence selection. |
| `event-driven-systems` | 3.13.4 | Event buses, queues, webhooks, delivery semantics, idempotency, replay, and schema evolution. |
| **AI/LLM Product** | | |
| `llm-evaluation` | 3.13.4 | LLM/prompt/agent evaluation: golden sets, regression, tool-use eval. |
| `llm-engineering` | 3.13.4 | RAG, agent workflows, inference, model routing, context boundaries, and LLM observability. |
| `embedded-iot` | 3.13.4 | Firmware, devices, sensors, edge software, OTA, hardware-in-loop, and field recovery. |
| `game-development` | 3.13.4 | Gameplay, real-time loops, assets, multiplayer, performance, and platform builds. |
| `desktop-development` | 3.13.4 | Desktop apps, native integration, permissions, packaging, signing, and auto-update. |
| `browser-extension` | 3.13.4 | Browser extensions, content scripts, service workers, permissions, messaging, and stores. |
| `data-quality-review` | 3.13.4 | Dataset/eval-set/corpus quality: leakage, drift, representativeness, audit. |
| **Cross-Cutting** | | |
| `compliance-audit` | 3.13.4 | Regulatory compliance: SOC2, GDPR, HIPAA, audit trails. |
| `team-coordination` | 3.13.4 | Multi-developer coordination: branching, review delegation, merge conflicts. |
| `github` | 3.13.4 | GitHub via gh CLI: PRs, issues, reviews, repos, auth. |
| `codebase-inspection` | 3.13.4 | Codebase analysis: LOC, language breakdown, code-vs-comment ratios. |
| `dependency-migration` | 3.13.4 | External dependency migration: dual-write, shadow reads, canary switching. |
| `api-design-standards` | 3.13.4 | API design conventions: REST, GraphQL, gRPC naming, versioning, error formats. |
| `feature-flags` | 3.13.4 | Feature flag patterns: gradual rollout, kill switches, cleanup lifecycle. |
| `error-handling-patterns` | 3.13.4 | Error taxonomy, retry with backoff, circuit breakers, graceful degradation. |
| `i18n-l10n` | 3.13.4 | Internationalization and localization: translation workflow, RTL support. |
| `mobile-development` | 3.13.4 | Mobile development: iOS, Android, Flutter, React Native — CI, app store release, testing. |
| `node-backend` | 3.13.4 | Node backends: Express/Fastify/NestJS, Prisma, tRPC, GraphQL, serverless deployment. |
| `frontend-standards` | 3.13.4 | Frontend: SSR/SSG, Tailwind, Storybook, Auth, Forms, Monorepo, TS strict, a11y, perf. |
| `java-ecosystem` | 3.13.4 | Java/Kotlin: Gradle/Maven, JUnit, Spring全家桶, Kotlin协程, MapStruct, AssertJ, Feign, GraphQL, CQRS, Quarkus, JVM tuning. |
| `software-migration-auditing` | 3.13.4 | Read-only installer, updater, rollback, and legacy-state migration auditing with isolated runtime probes. |
| `project-bootstrap` | 3.13.4 | New project onboarding: scaffolding, CI, pack quick-start, glossary. |
| `spring-framework` | 3.13.4 | Spring Boot core: layered arch, validation, caching, structured logging, MapStruct, AssertJ. |
| `spring-security` | 3.13.4 | Spring Security: SecurityFilterChain, JWT, OAuth2, CORS/CSRF, multi-tenant, security testing. |
| `spring-data` | 3.13.4 | Advanced JPA: N+1, @Version locking, read/write splitting, QueryDSL, Specification, Flyway. |
| `spring-cloud` | 3.13.4 | Microservices: service discovery, Resilience4j, OpenFeign, WebFlux, GraphQL, CQRS, Spring Batch. |
| `portable-dev-methodology` | 3.13.4 | Export pack methodology as portable AGENTS.md for non-Hermes tools (Claude Code, Codex, Cursor, etc.). |
| **Maintenance** | | |
| `workflow-shared-references` | 3.13.4 | Canonical shared references: field canon, status templates, fault taxonomy, guardrails. |
| `profile-skill-sync` | 3.13.4 | Syncs missing global skills into isolated Hermes profiles. |
| `workflow-pack-acceptance-suite` | 3.13.4 | Pack-level acceptance testing: structural audit, behavioral cases, commercial readiness. |

**Removed:** `spike` (absorbed into `exploratory-spike-execution`), `writing-plans` (absorbed into `task-planning`), `low-token-execution-mode` (vestigial; policy inherited through `claw-inspired-operator`), `todo-validation-method-pack` (absorbed into `workflow-pack-acceptance-suite` Track D).

**Build artifacts:** The `dist/` directory contains build outputs and is git-ignored (`.gitignore`). Run `scripts/cleanup-artifacts.sh` (dry-run by default); add `--apply` to remove `__pycache__/` directories, `*.pyc` files, `dist/`, and `.pytest_cache/` directories.

**Language coverage:** Java (via `java-ecosystem` plus the four `spring-*` skills) is the deepest ecosystem; Python and Node/TypeScript each carry one skill plus four on-demand references; frontend and mobile are single skills. Go, Rust, C#/.NET, and other languages intentionally have no dedicated skills yet — they are deferred until real usage demand justifies them, consistent with the pack's minimal-viable, demand-driven expansion philosophy.

## Shared reference layer

`workflow-shared-references/` is a discoverable support skill and the shared reference owner, but not an execution controller or execution lane. Runtime skills use it as their canon source for field names, status blocks, outcome schema, dispatch readiness, packet minimums, fault taxonomy, workflow guardrails, fast/ultra-small boundaries, runtime load policy, and complexity-upgrade triggers.

Important shared files include:

- `workflow-shared-references/references/pack-field-canon.md`
- `workflow-shared-references/references/shared-status-templates.md`
- `workflow-shared-references/references/shared-outcome-schema.md`
- `workflow-shared-references/references/shared-dispatch-readiness.md`
- `workflow-shared-references/references/shared-fault-taxonomy.md`
- `workflow-shared-references/references/shared-workflow-guardrails.md`
- `workflow-shared-references/references/shared-packet-minimums.md`
- `workflow-shared-references/references/shared-fast-ultra-small-block.md`
- `workflow-shared-references/references/runtime-load-policy.md`
- `workflow-shared-references/references/complexity-upgrade-triggers.md`

## Workflow routes

### Fast

Use fast only when the change is local, obvious, low-risk, directly verifiable, and does not change user-visible, API-visible, or architecture-visible contracts.

Primary skill: `fast-path-execution`.

The current pack also supports an ultra-small fast shortcut inside `fast-path-execution` when the rubric clearly holds. Fast still requires truthful local validation and must escalate when eligibility breaks.

### Exploratory

Use exploratory for experiments, spikes, prototypes, unknown feasibility, or uncertainty reduction where the correct output is a keep/discard/next-experiment decision rather than production completion.

Primary skill: `exploratory-spike-execution`.

Pure exploratory work closes with an exploratory result closeout, not `final-verification` as a production-completion claim. Full exploratory mode uses a brief; explicit No-Brief Mode records only the topic and lightweight keep/discard/next closeout.

### Investigation

Use investigation when a concrete problem's root cause is unknown and the truthful deliverable is a diagnosis, not a fix.

Primary skill: `systematic-debugging`.

Investigation is diagnosis-only: reproduce, isolate, record evidence and a handoff/no-change decision, then stop. Any fix is separately authorized through fast, lean, full, or hotfix.

### Audit

Use audit for bounded read-only review, assessment, or compliance analysis whose deliverable is an evidence-backed report.

Primary path: scope → evidence → classified findings → report delivery. Then select the relevant capability (`security-review`, `compliance-audit`, `dual-review`, `codebase-inspection`, or `data-quality-review`). Findings that need changes become separately classified work; an audit is not the lean/full `dual-review` gate.

### Lean

Use lean for bounded but non-trivial work. It keeps the important gates while allowing lighter artifacts.

Primary skill: `lean-disciplined-execution`.

A lean flow has a short spec, compact plan or lawful task stub, implementation, one `delegate_task` independent review, task-level or lawful batched `dual-review`, and separately delegated independent `final-verification` (L2+). Lean may use spec-lite direct execution when user authority and acceptance clarity are sufficient, but it may not skip independent review, dual review, or final verification.

### Full

Use full when the work has ambiguity, architecture or API impact, broader scope, higher failure cost, or material design choice.

Primary flow:

1. `design-spec`
2. `task-planning`
3. implementation
4. two `delegate_task` independent cross-reviews
5. `dual-review` at task or lawful review-batch boundaries
6. separately delegated independent `final-verification` (L3+)

Full path preserves design approval truth before broad implementation.

### Hotfix

Use hotfix only for SEV0/SEV1 production incidents that need an immediate code fix. Enters from `incident-response` after mitigation is underway.

Primary skill: `hotfix-execution`.

Flow: hotfix brief → implementation → `dual-review` (mandatory) → `final-verification` (L2, the fix contract) → `release-management` deploy with L4 production verification (or an explicit deferred 24h obligation) → post-fix test obligation (24h) → handback to `incident-response`.

### AI Release

Use ai_release for AI behavior changes shipping to production (prompt, model, retrieval, tool-use, agent policy).

Primary skill: `ai-product-release` (composite capability under the sole operator): evaluation → safety gate → data quality → staged rollout → L4 final verification. No-data skips require the registered structured reason; retain necessary implementation and incident/AI overlay gates.


## Resuming work

Use `engineering-workflow-router` when work is already in progress and needs to resume. It should route to the earliest unresolved lawful gate rather than restarting from scratch or guessing from transcript history.

## Implementation discipline

- Use `test-driven-development` by default for features, bug fixes, and behavior changes unless TDD is explicitly waived or truthfully not applicable.
- Use `subagent-driven-development` when an approved plan contains independent tasks suitable for delegated workers.
- On routes requiring it, use `dual-review` for task-level review (acceptance + quality with automated checks).
- Use `systematic-debugging` when a bug, failed check, or unexpected behavior blocks progress.
- On lean/full and applicable release routes, require `dual-review` before closing a task or lawful batch; fast does not load it.
- Use `final-verification` before claiming completion for lean or full production work; fast uses its inline L0/L1 self-verification instead.

## Planning-only helpers

Use these when the user asks for planning without implementation:

- `task-planning` (Plan-Only Mode): inspect context, write a concise actionable plan into the workspace, and stop.
- `task-planning`: convert an approved spec or user intent into packet-ready tasks (also serves as the formal pack planning gate).

Do not use planning-only helpers as substitutes for runtime execution gates.

## Maintenance and validation helpers

- `profile-skill-sync`: use when isolated Hermes profiles with `isolation_mode=clean` do not see newly added global skills.
- `workflow-pack-acceptance-suite`: pack-level acceptance testing (structural audit, behavioral cases, commercial readiness). Track D provides the live-validation recipe formerly in `todo-validation-method-pack`.

## Operational rules kept by the pack

- Readiness before meaningful execution, review, recovery, or completion claims.
- Route selection based on decision cost and failure cost, not only task size.
- Design before broad implementation on full path.
- Explicit approval before full broad execution when approval truth is required.
- Small executable tasks with acceptance basis, definition of done, checks, and TDD status.
- Route-required task-level or lawful batched dual review.
- Evidence-backed final completion claims.
- Repair the narrowest confirmed blocker and rerun the blocked gate.
- Treat terminal chatter, logs, diffs, and raw tool output as evidence inputs, not as the state source of truth.
- Preserve canonical next step and resume state so future sessions can continue without transcript archaeology.

## Quick start

**First time?** Read `QUICKSTART.md` (English) or `QUICKSTART.zh-CN.md` (中文) — 5 minutes to productive.

1. Load `claw-inspired-operator`.
2. Give Hermes a real software-development task.
3. Let the controller classify the work as fast, exploratory, investigation, lean, full, hotfix, ai_release, or audit.
4. Let it enter the selected lane instead of stopping at routing narration.
5. Keep the required gates visible.
6. Before any completion claim, ensure the right closeout exists: exploratory/investigation closeout for those evidence-only routes, audit report delivery for audit, fast inline self-verification for fast, and `final-verification` for lean/full and release routes.

## Typical prompts

English:

```text
Use the software-development workflow pack. Start from claw-inspired-operator. Route this task, execute the selected lane, preserve required gates, and do not claim completion until the correct verification or closeout has passed: <task>
```

Chinese:

```text
使用 software-development workflow pack，从 claw-inspired-operator 开始。请先路由这个任务，然后进入正确路径执行，保留必要 gate；在满足所选路径的验证、closeout 或报告交付条件前，不要声称完成：<任务>
```

## Additional documents

- `INSTALL.md`
- `INSTALL.zh-CN.md`
- `QUICKSTART.md`
- `QUICKSTART.zh-CN.md`
- `DESCRIPTION.md`
- `prompt-presets.md`
- `PUBLIC-RUNTIME-SURFACE.md`
- `LOW_TOKEN_ARCHITECTURE.md`
- `docs/release/release-checklist.md`
- `docs/release/V1-RELEASE-NOTES.md`
- `docs/release/V1-RELEASE-NOTES.zh-CN.md`
- `docs/maintainers/STYLE-GUIDE.md`
- `docs/maintainers/CLAW-ALIGNMENT.md`
