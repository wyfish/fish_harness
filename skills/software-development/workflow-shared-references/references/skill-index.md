# Skill Index — Software Development Pack

> Canonical index of all 67 skills in the software-development workflow pack (v3.13.4).
> Use this to find the right skill quickly. Each skill loads its own `SKILL.md` for full detail.
>
> Maintainer: `workflow-shared-references`
> Version: 1.0.0

---

## Entry Points (2)

| Skill | Tier | Description |
|-------|------|-------------|
| `software-development` | Entry | **MANDATORY for ALL code tasks.** Thin signpost — immediately delegates to `claw-inspired-operator`. |
| `project-bootstrap` | Entry | Onboarding entry point. First 5-minute overview, new project setup, team adoption. |

## Controller & Router (2)

| Skill | Tier | Description |
|-------|------|-------------|
| `claw-inspired-operator` | Core | **Sole execution controller.** Routes, gates, executes, reviews, verifies. All pack logic flows through here. |
| `engineering-workflow-router` | Core | Classification (new work → fast/exploratory/investigation/lean/full/hotfix/ai_release/audit) and Resume (re-enter at earliest unresolved gate). |

## Execution Lanes (8)

| Skill | Tier | Description |
|-------|------|-------------|
| `fast-path-execution` | Lane | Trivial, local, low-risk changes. 12-check permission enforcer. Ultra-small shortcut available. |
| `exploratory-spike-execution` | Lane | Time-boxed uncertainty reduction. Prototypes, comparisons, feasibility. Keep/discard decision. |
| `lean-disciplined-execution` | Lane | Bounded non-trivial work. Short spec, small plan, review, verify. Default for medium tasks. |
| `design-spec` | Lane/Gate | Full-route design gate. Architecture-level deliberation. Produces approved design artifact. |
| `hotfix-execution` | Lane | SEV0/SEV1 emergency fixes. Skips design/planning, closes the fix at L2 and carries L4 on deploy or a deferred 24h obligation. |
| `ai-product-release` | Lane | Composite AI/LLM release: eval→safety→data→rollout→verify. 5-phase governed path. |

## Gates (4)

| Skill | Tier | Description |
|-------|------|-------------|
| `task-planning` | Gate | Convert approved spec into executable tasks. Decomposition, review batching, TDD status. |
| `independent-review` | Gate | Mandatory delegate_task subagent review for lean/full. Produces (a)grep (b)compile (c)logic (d)runtime evidence. |
| `dual-review` | Gate | Mandatory task-level review: acceptance review + quality review. Consumes independent-review evidence. |
| `final-verification` | Gate | Pack-level completion gate. Green contract L0-L4. Evidence mapping. Archive step. |

## Testing (5)

| Skill | Tier | Description |
|-------|------|-------------|
| `test-driven-development` | Testing | RED→GREEN→REFACTOR contract. Iron law: no production code without failing test first. |
| `testing-strategy` | Testing | Test type selection matrix. Fixtures, mocks, flaky tests. Coverage strategy. |
| `e2e-testing` | Testing | User journey + browser flows. Playwright/Cypress. Environment + data control. |
| `contract-testing` | Testing | API contract verification. Consumer-driven (Pact) or schema validation (OpenAPI). |
| `performance-testing` | Testing | Load tests, benchmarking, profiling. Throughput, latency, saturation baselines. |

## Language & Platform (8)

| Skill | Tier | Description |
|-------|------|-------------|
| `java-ecosystem` | Language | Java/Kotlin foundations: Gradle, Maven, JUnit, JVM tuning. Umbrella for Spring sub-skills. |
| `spring-framework` | Language | Spring Boot core: layered arch, validation, caching, logging, MapStruct, AssertJ. |
| `spring-security` | Language | Spring Security: SecurityFilterChain, @PreAuthorize, JWT, OAuth2, CORS/CSRF. |
| `spring-data` | Language | Advanced JPA: N+1 detection, locking, read/write splitting, QueryDSL, Flyway. |
| `spring-cloud` | Language | Spring Cloud: discovery, config, gateway, circuit breaker, OpenFeign, WebFlux. |
| `python-ecosystem` | Language | Python: asyncio, Pydantic, pytest, Poetry. |
| `node-backend` | Language | Node.js: Express, Fastify, NestJS, Prisma. |
| `mobile-development` | Platform | iOS, Android, Flutter, React Native. |

## Frontend & Desktop (3)

| Skill | Tier | Description |
|-------|------|-------------|
| `frontend-standards` | Platform | UI components, CSS, a11y, responsive design. |
| `desktop-development` | Platform | macOS, Windows, Linux desktop apps, packaging, installers. |
| `browser-extension` | Platform | Browser extensions, content scripts, permissions, store release. |

## Specialized Domains (7)

| Skill | Tier | Description |
|-------|------|-------------|
| `cloud-infrastructure` | Domain | Cloud, IaC, containers, Kubernetes, deployment topology. |
| `llm-engineering` | Domain | RAG, agent workflows, inference, model routing, LLM production engineering. |
| `data-engineering` | Domain | ETL/ELT, data platforms, pipelines, lineage, governance. |
| `event-driven-systems` | Domain | Kafka, RabbitMQ, NATS, webhooks, delivery guarantees. |
| `embedded-iot` | Domain | Embedded, IoT, firmware, devices, sensors, edge. |
| `game-development` | Domain | Game systems, gameplay code, real-time loops, engine builds. |
| `domain-modeling` | Domain | Business rules, domain boundaries, user stories, acceptance design. |

## Quality & Standards (5)

| Skill | Tier | Description |
|-------|------|-------------|
| `api-design-standards` | Quality | REST, GraphQL, gRPC API design. |
| `documentation-standards` | Quality | API docs, ADRs, READMEs, runbooks. |
| `observability-standards` | Quality | Logging, metrics, tracing, health checks, alerting. |
| `error-handling-patterns` | Quality | Retry, circuit breaker, graceful degradation, error taxonomy. |
| `i18n-l10n` | Quality | Internationalization and localization. |

## Security & Compliance (3)

| Skill | Tier | Description |
|-------|------|-------------|
| `security-review` | Security | Pre-merge security review: auth, injection, secrets, dependencies. |
| `compliance-audit` | Security | Regulatory compliance: SOC2, GDPR, HIPAA. |
| `package-supply-chain` | Security | Package publishing, provenance, SBOM, licenses, signing. |

## Operations (9)

| Skill | Tier | Description |
|-------|------|-------------|
| `ci-cd-integration` | Ops | CI/CD setup, GitHub/GitLab CI, pipeline wiring. |
| `release-management` | Ops | Versioning, changelogs, deploy strategies, rollback. |
| `incident-response` | Ops | Production incident triage, mitigation, postmortems. |
| `feature-flags` | Ops | Gradual rollout, feature flag implementation. |
| `database-migration` | Ops | Schema changes, data migrations, backfills. |
| `database-performance` | Ops | Query tuning, indexes, execution plans, pool/lock contention. |
| `dependency-migration` | Ops | Migrating external dependencies (APIs, DB engines, caches, queues). |
| `github` | Ops | GitHub via gh CLI: PRs, issues, reviews, repos, auth. |
| `contract-testing` | Ops | (Also listed under Testing — dual-listed for ops use) |

## Debugging (2)

| Skill | Tier | Description |
|-------|------|-------------|
| `systematic-debugging` | Debug | Reproduce, hypothesize, narrowest fix. Investigation methodology. |
| `language-debuggers` | Debug | Interactive debuggers: pdb, debugpy, node inspect, CDP. |

## AI/LLM (2)

| Skill | Tier | Description |
|-------|------|-------------|
| `llm-evaluation` | AI | LLM eval: golden sets, baseline-vs-candidate, judge calibration. |
| `data-quality-review` | AI | Dataset, labeling, corpus quality. Privacy, leakage, representativeness. |

## Multi-Agent (3)

| Skill | Tier | Description |
|-------|------|-------------|
| `subagent-driven-development` | Multi-agent | Task-by-task delegation with fresh workers. Packet-based dispatch. |
| `autonomous-multi-agent` | Multi-agent | 6-phase orchestration: plan→spawn→collect→review→verify. Control-plane scripts. |
| `team-coordination` | Multi-agent | Human team workflows: branching, PR review, task ownership, parallel coordination. |

## Meta / Pack Maintenance (7)

| Skill | Tier | Description |
|-------|------|-------------|
| `workflow-shared-references` | Meta | **Canonical shared canon.** Field definitions, status templates, fault taxonomy, guardrails. |
| `workflow-pack-acceptance-suite` | Meta | Pack self-audit: structural, integrity, pytest, E2E. |
| `software-migration-auditing` | Meta | Audit installers, upgraders, migration scripts. Read-only, isolated testing. |
| `portable-dev-methodology` | Meta | Create tool-agnostic portable packs (AGENTS.md) for non-Hermes tools. |
| `profile-skill-sync` | Meta | Sync global skills into isolated Hermes project profiles. |
| `codebase-inspection` | Meta | Analyze codebases: LOC, languages, ratios. |
| `inspecting-hermes-desktop-dom` | Meta | Read live Hermes desktop DOM/CSS over CDP. |

---

## Quick Lookup by Task Type

| You want to... | Load |
|----------------|------|
| Start ANY code task | `software-development` |
| Onboard to the pack | `project-bootstrap` |
| Fix a typo / one-line change | `software-development` → auto-routes to `fast-path-execution` |
| Try something / spike / experiment | `software-development` → auto-routes to `exploratory-spike-execution` |
| Build a bounded feature | `software-development` → auto-routes to `lean-disciplined-execution` |
| Architecture / complex feature | `software-development` → auto-routes to `design-spec` |
| Emergency production fix | `software-development` → auto-routes to `hotfix-execution` |
| Ship an AI behavior change | `ai-product-release` |
| Review code | `independent-review` → `dual-review` |
| Verify completion | `final-verification` |
| Write tests | `test-driven-development` or `testing-strategy` |
| Debug a bug | `systematic-debugging` (+ `language-debuggers` for breakpoints) |
| Set up CI/CD | `ci-cd-integration` |
| Cut a release | `release-management` |
| Migrate a database | `database-migration` |
| Switch API providers | `dependency-migration` |
| Audit the pack itself | `workflow-pack-acceptance-suite` |
| Sync skills to profiles | `profile-skill-sync` |
| Export methodology | `portable-dev-methodology` |

---

## Tier Legend

| Tier | Meaning |
|------|---------|
| Entry | First skills to load. Onboarding and mandatory entry point. |
| Core | Always loaded by the entry point. Controller and router. |
| Lane | Execution lanes — one selected per task. |
| Gate | Mandatory checkpoints in the workflow. |
| Testing | Test-related domain helpers. |
| Language | Language-specific conventions and patterns. |
| Platform | Platform-specific (mobile, desktop, browser). |
| Domain | Specialized engineering domains. |
| Quality | Cross-cutting quality standards. |
| Security | Security and compliance. |
| Ops | Operational workflows. |
| Debug | Debugging tools and methodology. |
| AI | AI/LLM-specific evaluation and data quality. |
| Multi-agent | Multi-agent coordination and delegation. |
| Meta | Pack self-maintenance and tooling. |