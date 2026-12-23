# Skill Dispatch Reference

The operator's dispatch table — maps user intent to the next skill to load. Load only the next needed skill.

## Routing

| User says / intent | Load |
|---|---|
| New task, not yet routed | `engineering-workflow-router` |
| Continuing any previously routed work (all eight lanes) | `engineering-workflow-router` (Resume at earliest unresolved gate) |

## Lanes (route-classification already done)

| User says / intent | Load |
|---|---|
| Trivial fix, low risk | `engineering-workflow-router` → routes to `fast-path-execution` |
| Experiment, spike, try something | `engineering-workflow-router` → routes to `exploratory-spike-execution` |
| Investigate root cause, diagnose problem | `engineering-workflow-router` → routes to `systematic-debugging` (investigation lane) |
| Bounded feature, small scope | `engineering-workflow-router` → routes to `lean-disciplined-execution` |
| Pure refactoring, behavior-preserving | `engineering-workflow-router` → routes to `lean-disciplined-execution` (refactor mode) |
| Complex feature, architecture change | `engineering-workflow-router` → routes to `design-spec` |
| Audit/review only (no implementation) | `engineering-workflow-router` → routes to the `audit` lane; then select the relevant audit capability (`security-review`, `compliance-audit`, `dual-review`, `codebase-inspection`, or `data-quality-review`) after scope definition |
| Production incident, SEV0/SEV1 code fix needed | `engineering-workflow-router` → `incident-response` → `hotfix-execution` (hotfix lane; do not bypass incident classification) |
| Read-only analysis, compliance audit, PR review | `engineering-workflow-router` → routes to `audit` lane (scope → evidence → classified findings → report; findings spawn separately classified work) |

All mappings below apply **after primary route classification/resume**. A capability request does not bypass the controller or establish gate entry readiness. Unique truth: `workflow-shared-references/references/route-contracts.json`; read only needed objects/canon.

## Gates

| User says / intent | Load |
|---|---|
| Design gate needed | `design-spec` |
| Task breakdown from spec | `task-planning` |
| Plan-first, no execution yet | `task-planning` (Plan-Only Mode) |
| Review completed work | `dual-review` |
| Verify completion | `final-verification` |

## Development Practices

| User says / intent | Load |
|---|---|
| Write tests first | `test-driven-development` |
| Debug unknown cause | `systematic-debugging`; load `language-debuggers` only when live debugger evidence is needed |
| Delegate to subagents | `subagent-driven-development` |
| Multi-agent orchestration | `autonomous-multi-agent` |
| E2E/browser/user-journey testing | `e2e-testing` |
| Simplify / cleanup code | `dual-review` (parallel 3-agent cleanup of recent changes) |
| Java: Spring Boot core, validation, caching | `spring-framework` |
| Java: Spring Security, JWT, OAuth2 | `spring-security` |
| Java: JPA, optimistic locking, QueryDSL | `spring-data` |
| Java: Microservices, Resilience4j, WebFlux | `spring-cloud` |

## Language / Platform

| User says / intent | Load |
|---|---|
| Python (asyncio, typing, pytest, packaging) | `python-ecosystem` |
| Node.js / TypeScript backend | `node-backend` |
| Java / Kotlin (Gradle, Maven, JUnit) | `java-ecosystem` |
| Frontend UI, CSS, a11y | `frontend-standards` |
| Mobile (iOS, Android, Flutter, React Native) | `mobile-development` |
| Go (testing, modules, build, lint) | No dedicated skill — route by task shape. Use `testing-strategy` for test patterns, `ci-cd-integration` for Go-specific CI, `language-debuggers` for dlv/delve. Key conventions: go test ./..., go vet, staticcheck, golangci-lint. |
| Rust (cargo, clippy, tests, benchmarks) | No dedicated skill — route by task shape. Use `testing-strategy` for test patterns, `ci-cd-integration` for cargo CI, `language-debuggers` for rust-gdb/lldb. Key conventions: cargo test, cargo clippy -- -D warnings, cargo fmt --check. |
| Other languages (C#, Ruby, PHP, etc.) | No dedicated skill — route by task shape: bounded fix → fast; feature → lean; apply this table's adjacent ecosystem skill only when genuinely relevant (e.g. C# API → none; do NOT force-load an unrelated language skill) |

## Domain Fallback

Use this table after lane classification and before implementation. It is a
minimal domain map, not a second controller: load the named skill only when it
is genuinely relevant, and keep `engineering-workflow-router` as the authority
for the lane.

| Task type / domain | Default domain skill or path | Default lane | Notes |
|---|---|---|---|
| Kubernetes, Terraform, Pulumi, Docker, cloud infrastructure, IaC | `cloud-infrastructure` | lean/full | Add `ci-cd-integration`, `security-review`, or `design-spec` when those surfaces are genuinely involved. |
| Kafka, RabbitMQ, NATS, event bus, webhook lifecycle, async message contracts | `event-driven-systems` | lean/full | Add `api-design-standards`, `contract-testing`, or `observability-standards` for the relevant boundary. |
| Unit/integration testing strategy, fixtures, mocks, flaky-test remediation | `testing-strategy` | lean/full | Add `e2e-testing`, `contract-testing`, or `performance-testing` when the evidence surface requires it. |
| Prompt, RAG, agent workflow, inference, model routing, LLM observability | `llm-engineering` | lean/full/ai_release | Add `ai-product-release` for production behavior changes, `llm-evaluation` for eval-only work, and `data-quality-review` for datasets/eval sets. |
| Product requirements, user stories, domain/业务 modeling, acceptance design | `design-spec` | exploratory/lean/full | Use exploratory only when the primary goal is to reduce uncertainty; otherwise lock a spec or spec stub. |
| ETL/ELT, data platforms, warehouse/lake, lineage, data governance | `data-engineering` | lean/full | Add `data-quality-review`, `database-migration`, `event-driven-systems`, or `cloud-infrastructure` for the relevant boundary. |
| Package publishing, SBOM, provenance, license, registry, artifact signing | `package-supply-chain` | lean/full | Add `release-management`, `security-review`, `ci-cd-integration`, or `dependency-migration` as needed. |
| Business rules, bounded contexts, domain language, user stories, acceptance design | `domain-modeling` | exploratory/lean/full | Use `design-spec` when boundaries, invariants, or stakeholder decisions are contested. |
| Slow queries, indexes, execution plans, pool/lock contention, database regressions | `database-performance` | lean/full | Add `database-migration`, `performance-testing`, or `observability-standards` for the affected surface. |
| Firmware, sensors, devices, edge agents, OTA, hardware-in-loop | `embedded-iot` | lean/full | Add `security-review` for provisioning/signing/remote control and `performance-testing` for resource budgets. |
| Gameplay, real-time loops, assets, multiplayer, engine/platform builds | `game-development` | exploratory/lean/full | Use exploratory for mechanics; add `performance-testing`, `mobile-development`, or `ci-cd-integration` as needed. |
| macOS/Windows/Linux desktop apps, native integration, installers, auto-update | `desktop-development` | lean/full | Add `security-review`, `release-management`, and `ci-cd-integration` for privileged or distribution changes. |
| Browser extensions, content scripts, service workers, permissions, store release | `browser-extension` | lean/full | Add `frontend-standards`, `security-review`, `e2e-testing`, or `release-management` for the relevant surface. |

### Unknown or Cross-Domain Work

- Unknown domain with clear low-risk scope → keep the router-selected `fast` or
  `lean` lane; do not force-load an unrelated domain skill.
- Unknown domain but bounded (non-trivial, clear acceptance, ≤3 surfaces, no
  architecture/security/migration impact) → default to `lean`; no domain skill
  needed. The lean lane's spec-lite + task decomposition handles bounded
  unknown work without requiring a domain expert skill. Flag with `domain_escalation:
  unknown` marker — if implementation reveals hidden domain complexity, upgrade
  to full with the appropriate domain skill.
- Unknown domain with architecture, migration, security, or release impact →
  escalate to `full`/`design-spec` and surface the unresolved domain as a
  readiness risk.
- Unknown domain with data-mutation surface → `lean` with data-mutation mode
  (dry-run + backup/rollback + data integrity check from lane-contracts);
  load `database-migration` or `data-engineering` as relevant.
- Cross-domain work → load only the smallest set of genuinely relevant skills;
  preserve one canonical plan and one review boundary.
- Never silently assign an unknown task to a cheap/scout worker. The
  coordinator must either classify it, route it to `design-spec`, or pause with
  `blocked_by: unknown_domain` and `next: domain classification`.

## AI / LLM Product Path

| User says / intent | Load |
|---|---|
| Ship AI behavior change to production | `ai-product-release` — composite: evaluate → gate → data → rollout → verify |
| AI/LLM eval only (no release) | `llm-evaluation` |
| AI release safety gate only | `ai-product-release` |
| Dataset / eval-set quality review | `data-quality-review` |

## Infrastructure

| User says / intent | Load |
|---|---|
| CI/CD pipeline | `ci-cd-integration` |
| Database schema/data migration | `database-migration` |
| Migrate external dependencies | `dependency-migration` |
| Cut release, version, deploy | `release-management` |
| Write/update docs | `documentation-standards` |
| Add logging/metrics/tracing | `observability-standards` |
| Production incident/outage | `incident-response`; route to `hotfix-execution` for SEV0/SEV1 |
| Security review | `security-review` |
| Performance/load testing | `performance-testing` |
| Contract testing | `contract-testing` |
| Compliance audit | `compliance-audit` |
| Team coordination | `team-coordination` |
| GitHub operations (PRs, issues, reviews, repos) | `github` |
| Codebase analysis (LOC, languages, metrics) | `codebase-inspection` |

## Migration Audits

| User says / intent | Load |
|---|---|
| Audit installer, bootstrapper, upgrader, project/profile migration, or destructive uninstall compatibility | `software-migration-auditing` |

## Pack Maintenance

| User says / intent | Load |
|---|---|
| New to pack / onboarding | `project-bootstrap` |
| Author / repair Hermes skill | `hermes-agent` (global skill) |
| Sync skills to profile | `profile-skill-sync` |
| Audit pack | `workflow-pack-acceptance-suite` |
| Export to portable pack | `portable-dev-methodology` (create AGENTS.md for non-Hermes tools) |
| Undo commits / revert | `release-management` |

## Route Contracts

`references/lane-contracts.md` is the JSON-derived explanation of entry/stages/gates/exit. Do not duplicate that chain here. Fast normal L1/ultra L0 self-verifies without dual/final skills. AI production release/hotfix AI overlay preserves implementation obligations. All eight routes resume at earliest unresolved gate. Domain lane examples above are suggestions, never overrides of classification predicates or canonical file ceilings.
