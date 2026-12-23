# Route Boundary Casebook

Use this reference when the router must distinguish the eight registered routes (`fast`, `exploratory`, `investigation`, `lean`, `full`, `hotfix`, `ai_release`, `audit`) for ambiguous software-development work. It is a casebook, not a second router. Machine truth is `route-contracts.json`; the router applies classification precedence, stages/modes and all-eight-lane resume. Cases cannot override it.

## Boundary Principles

| Boundary | Prefer | When |
|---|---|---|
| fast vs lean | `fast` | One local behavior unit, obvious outcome, one narrow validation, cheap correction |
| fast vs lean | `lean` | More than one behavior unit, user-visible flow, config/runtime impact, or review would add real truth |
| lean vs exploratory | `lean` | Product loop, acceptance basis, and delivery boundary are clear; only implementation remains |
| lean vs exploratory | `exploratory` | Runtime/library/interface behavior must be learned before truthful implementation planning |
| investigation vs exploratory | `investigation` | Root cause is unknown and diagnosis is the goal; the deliverable is a report, not a prototype |
| investigation vs exploratory | `exploratory` | Need to learn how a library/approach works, not diagnose a concrete problem |
| investigation vs lean | `investigation` | No fix is planned yet — the task is to find the root cause first |
| investigation vs lean | `lean` | Root cause is already known; the task is to implement the fix |
| exploratory vs full | `exploratory` | A time-boxed experiment can answer the blocking question faster than a design artifact |
| exploratory vs full | `full` | Technologies are known but architecture, tradeoffs, sequencing, or ownership are contested |
| lean vs full | `lean` | One bounded acceptance slice with local sequencing and low cross-component risk |
| lean vs full | `full` | Broad/multi-component change, non-trivial rollout, migration, security, or compatibility tradeoffs |

## Investigation Cases

| Scenario | Route | Rationale |
|---|---|---|
| "Why is the checkout API slow?" with no known bottleneck | investigation | Root cause unknown; need profiling/log analysis before deciding on fix |
| "Users report intermittent 500 errors, no pattern identified" | investigation | Systematic evidence collection needed; below SEV threshold |
| "Suspected memory leak in the worker process" | investigation | Need heap analysis + trend data before any code change |
| Known N+1 query on the orders page — fix is obvious | lean | Root cause is known; task is to implement the fix |
| "Try out this new caching library to see if it's faster" | exploratory | Learning about a library, not diagnosing a concrete problem |
| Production down — 50% error rate | incident-response → hotfix | SEV0; route to incident-response, not investigation |
| "Investigate" used loosely to mean "read the code and understand it" | exploratory | Codebase understanding, not root cause diagnosis |

## Fast vs Lean Cases

| Scenario | Route | Rationale |
|---|---|---|
| Fix a typo in one user-facing error string and run the existing narrow test | fast ultra-small | One local target, obvious outcome, one validation |
| Rename one private variable with no behavior change and run formatter/type check | fast ultra-small | Mechanical local edit, no acceptance ambiguity |
| Update one validation message plus snapshot expected text | fast | Still one behavior unit if validation semantics do not change |
| One file change that alters parsing, validation, and rendering | lean | One file is not one surface; multiple behavior units need review truth |
| Toggle a config default that changes runtime behavior for users | lean | Config-visible behavior needs rollback/evidence beyond local edit |
| Add a feature flag guard around one already-implemented path | lean | User-visible gating and rollout semantics need review/final verification |
| Bump a dependency and lockfile only, no API use | lean | CI, compatibility, and rollback evidence matter even if code delta is small |
| Add one test for an existing bug without changing code | fast | Local evidence-only change if acceptance is obvious and risk is low |
| Fix bug by changing retry semantics or idempotency | lean or full | Retry/state semantics cross local behavior; full if architecture/consistency tradeoffs are contested |

## Lean vs Exploratory Cases

| Scenario | Route | Rationale |
|---|---|---|
| Build a clear CRUD endpoint following existing project patterns | lean | Acceptance and implementation boundary are known |
| Choose between two unfamiliar websocket libraries based on streaming behavior | exploratory | Runtime behavior must be learned by experiment |
| Product MVP loop is clear but visual style is open | lean | Style uncertainty is a bounded subproblem, not whole-project exploration |
| Need to see whether a browser API works on target devices before committing | exploratory | Feasibility evidence is the shortest truthful next step |
| Requirements are ambiguous because stakeholder intent is unclear | design clarification/full, not exploratory by default | Missing decision authority is not the same as technical uncertainty |

## Exploratory vs Full Cases

Exploratory exit requires `exploratory-closeout.json` with experiment/result evidence, observed `result` or `reason`, and timezone-aware `started_at`/`ended_at` (ordered, not future). Full-brief closeout also names `experiment`, `next` and verdict. At or beyond the canonical timebox, use `INCONCLUSIVE`, a substantive `shortfall`, and explicit next/stop; `keep` is rejected. No-brief authority does not waive evidence or time validation. 探索超时只能如实收口为不确定，不可把 `keep` 当作验收通过；后续实现须重新分类授权。

| Scenario | Route | Rationale |
|---|---|---|
| Compare two libraries with a 30-minute prototype | exploratory | Experiment evidence answers the question |
| Redesign authentication across services with known auth stack | full | Known technology; architecture and rollout decisions drive risk |
| Unknown performance ceiling for an embedding store | exploratory first | Measure before designing around guesses |
| Migrate monolith module into service boundary | full | Sequencing, data ownership, rollback, and contracts require design authority |
| Need to validate whether users understand a UX flow | exploratory | Prototype/usability evidence drives decision |

## Lean vs Full Cases

| Scenario | Route | Rationale |
|---|---|---|
| Add one bounded settings page backed by existing API conventions | lean | One acceptance slice; review and verification are enough |
| Add settings page, new API, migration, auth policy, audit log, and rollout plan | full | Multi-component and operational/security implications |
| Add one database column with backward-compatible nullable read/write path | lean with database-migration rules | Bounded if migration is simple and reversible |
| Change primary data model, backfill, and compatibility across old clients | full | Sequencing and rollback require explicit design |
| Ship one prompt-template behavior change to production with existing eval harness | ai_release + required implementation obligations | Production model-mediated behavior uses composite gates, even a one-line prompt |
| Change model provider, fallback, eval set, release policy, and monitoring for production | ai_release + full implementation obligations | Production AI classification preserves full architecture/design/review obligations |
| Add a new endpoint following existing patterns in one controller | lean | ≤3 files, no new abstraction, existing test patterns |
| Add a new endpoint that introduces a new service layer, repository, and ORM mapping | full | Multi-layer abstraction, new testing surface, architectural decision |
| Fix a bug by changing one conditional branch | lean | Bounded fix, one behavior surface, existing test coverage |
| Fix a bug that requires changing the retry strategy, error classification, and alerting rules | full | Cross-cutting behavior change, operational impact |
| Upgrade a library from v1 to v2 with 3 breaking API changes | lean with dependency-migration | Bounded surface, migration guide exists, each change testable |
| Upgrade a framework with 15+ breaking changes, new middleware, and config format change | full | Broad surface, architectural decisions, multi-phase rollout |
| Extract a helper function from one module into a shared utility | lean (refactor mode) | Behavior-preserving, existing test coverage, single extraction |
| Split a monolithic module into 3 files without changing behavior | lean (refactor mode) | Pure restructuring, test suite is acceptance criteria |
| Rename a public API method across the codebase with deprecation shim | lean/full standard | Public API/deprecation change is not no-API refactor; choose by scope/risk and canonical limits |
| Rewrite a module with different algorithm but same input/output contract | lean | Acceptance defined by output contract, not implementation |
| Rewrite a module with a new architecture, new data model, new API surface | full | Design change, not just implementation change |

## Refactor Mode Cases

| Scenario | Route | Rationale |
|---|---|---|
| Extract a private method from a long function | lean (refactor) | One surface, behavior-preserving, test coverage unchanged |
| Split a 500-line file into 3 modules by responsibility | lean (refactor) | Pure restructuring, existing tests verify correctness |
| Rename a class across 20 files, no behavior change | full (refactor intent; explicit waiver if applicable) | Exceeds canonical lean max_files=15; mechanical intent does not waive scope limit |
| Change a data structure internally (list→dict) but keep all public APIs identical | lean (refactor) | Behavior contract preserved, tests verify API surface |
| Rewrite a function with a different algorithm but same I/O — explicitly NOT refactor | lean | Behavior may differ at edges; needs acceptance criteria, not just "tests pass" |

## Data-Mutation Cases

`doc-only`, `ops-change`, `perf-only`, and `data-mutation` are exact registered overlay tokens, currently with `allowed_routes=[lean, full]`; they inherit the selected primary route's gates, review counts and Green minimum. They are not fast/audit shortcuts. Domain obligations remain controller requirements, not automatically executed domain checks; TDD skips require an applicable structured waiver. 四种 overlay 不改主 route、不减评审或最终门禁；仅注册模式不等于安全证据已执行。

| Scenario | Route | Rationale |
|---|---|---|
| Add a nullable column with default, no backfill | lean (no data-mutation mode) | No production data mutated; reversible instantly |
| Backfill 10,000 rows with a derived value | lean (data-mutation mode) | Mutates production data → dry-run + backup/rollback + integrity check |
| Migrate a table with 1M rows, new schema, ETL pipeline | full (data-mutation mode) | Architecture + data mutation → full gates + data safeguards |
| Fix 100 corrupted records with a one-off script | lean (data-mutation mode) | Bounded fix but data-mutating → dry-run on copy first |
| Run an analytics ETL that only reads, never writes to production | lean | No data mutation → standard lean gates |

## Audit/Review-Only Cases

All rows below enter the `audit` route first. After scope definition, select the named capability; delivery is an evidence-backed report, and any implementation finding becomes separately classified work.

Audit exit compares controlled-source hashes against `audit-scope.json` (`candidate_root`, candidate-relative `paths`, `source_fingerprints_before`); report scope must agree. The existing single-source JSON report baseline is also supported only for its exact controlled file. Changes/additions/deletions or symlink redirection within that scope fail exit; registered report/state/scratch exclusions and out-of-scope files are not whole-tree protection. This is exit-time read-only detection, not OS write prevention or authenticated baseline identity. 审计只读是绑定范围的退出检查，不是操作系统写保护；报告交付不授权修复。

| Scenario | Audit capability | Rationale |
|---|---|---|
| Review a PR for security vulnerabilities | security-review | No implementation phase; produce a security finding/report |
| Audit a module for GDPR compliance | compliance-audit | Read-only analysis; evidence is the audit report |
| Review code quality of a legacy module before planning refactor | dual-review | Produces review findings, not code changes |
| Review a dependency upgrade plan before execution | dual-review | Reviews the plan, not the implementation |
| Audit a module for SOC2 compliance | compliance-audit | Formal compliance audit with evidence requirements |
| Review all open PRs for a team | dual-review | Systematic review across multiple PRs; report findings |
| Security audit of a new third-party dependency | security-review | Full dependency audit: supply chain, known CVEs, license |

## Do Not

- Route by file count alone; route by behavior surface, risk, and evidence shape.
- Keep a task on fast after hidden coupling, second surface, or interpretive acceptance appears.
- Route stakeholder-decision gaps to exploratory unless observed prototype evidence is the fastest way to decide.
- Use this casebook as a second controller; it only sharpens the router's classification.
