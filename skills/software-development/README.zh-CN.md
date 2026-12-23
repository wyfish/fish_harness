# Software Development Skills Pack（软件开发技能包）

> **🆕 5 分钟入门：** 只想快速上手？先看 `QUICKSTART.zh-CN.md`。

这是一套安装在 `~/.hermes/skills/software-development/` 下的 Hermes 软件开发工作流技能包。

它把软件开发请求转换为 controller-visible 的执行流程：先路由，再确认 readiness，再按需要进入设计、规划、执行、评审、恢复与最终验证 gate。它的核心偏好是：只产出足够真实、足够小、足够可恢复的控制信息，而不是用冗长叙述代替状态。

安装与故障排查请见 `INSTALL.zh-CN.md`。英文版说明见 `README.md`。

## 默认入口

每个软件任务都先加载 `software-development`；它会立即委派给 `claw-inspired-operator`。

`claw-inspired-operator` 是本 pack 唯一执行控制器。它将新工作分类到八条路径之一：fast、exploratory、investigation、lean、full、hotfix、ai_release 或 audit；随后只加载下一步真正需要的技能，在多步骤工作中保持 `todo` 对齐，并且只在真实暂停、路径收尾、报告交付或已验证完成时停止。

## 合约与证据边界

机器真相：`workflow-shared-references/references/route-contracts.json`。按完整条件与优先序 hotfix → ai_release → audit → investigation → exploratory → fast → lean → full 分类；八条路径均由同一 router 恢复。

分阶段检查：`classification` 只判断当前范围/授权，不提前索要未来 spec/plan/eval；`implementation`、`release`、`exit` 消费各自注册证据。Normal fast 内联 L1，合格 ultra 内联 L0；两者都不加载 independent-review、dual-review、final-verification。Lean/full 保留独立审查（1/2 人）、验收+质量 dual-review，以及另行委派的独立 final-verification（L2+/L3+）。

项目写入前遵循 `claw-inspired-operator/SKILL.md` 的 **Tool Guard — Before Modification**：真实 `engage → record`、当前 root/session 授权与失败关闭检查。绕过 hook 需签名 no-verify waiver；`--force` 不是恢复。本地 token/hash 不证明 native 会话绑定或实际技能加载；精确保护规则按需读取控制器指向的 enforcement 引用。

事件、恢复与归档由控制器显式调用本地工具，不是异步自动恢复服务。归档 receipt 绑定已检查证据、digest 和候选谱系；单有 manifest 不等于验收。按需加载下一引用，昂贵公共检查只执行一次并复用新鲜证据；CI 去重复不等于实测 token 账单降幅。

本轮优化候选实施中，待精确候选独立签字；历史分数/测试不代表当前验收。见 `workflow-pack-acceptance-suite/references/last-known-acceptance-status.md` 与 `METHODOLOGY.md`。

## 当前技能清单

| 技能 | 版本 | 当前作用 |
| --- | --- | --- |
| **控制器与路由器** | | |
| `claw-inspired-operator` | 3.13.4 | 默认执行控制器。路由、守门、执行、评审、验证，最小可恢复状态。 |
| `engineering-workflow-router` | 3.13.4 | 将新工作分类到八条路径，并把恢复中的全部八条路径工作路由到最早未解决的合法 gate。 |
| **通道** | | |
| `fast-path-execution` | 3.13.4 | 执行边界清晰低风险工作；含权限执行器与 ultra-small 捷径。 |
| `exploratory-spike-execution` | 3.13.4 | 限时实验、spike、原型；证据支撑的 keep/discard 决策。（替代旧 `spike`。） |
| `lean-disciplined-execution` | 3.13.4 | Lean 通道：短 spec、小计划、规范执行、review、verification。 |
| `hotfix-execution` | 3.13.4 | 热修复通道：仅用于 SEV0/SEV1 生产事故，跳过 design，修复在 L2 收口、L4 落在部署侧（或显式延后 24h 义务），保留 dual-review。 |
| `ai-product-release` | 3.13.4 | AI/LLM 发布复合路径：评估 → 安全门禁 → 数据质量 → 灰度发布 → 验证。 |
| **门禁** | | |
| `design-spec` | 3.13.4 | Full 路径设计 gate；含 spec-shortcut 模式。 |
| `task-planning` | 3.13.4 | 将已批准 spec 转为可执行任务；含 Plan-Only 模式。（吸收旧 `writing-plans`。） |
| `dual-review` | 3.13.4 | 强制任务级 review gate：消费 independent-review 证据，运行验收 + 质量审查。 |
| `independent-review` | 3.13.4 | lean/full 强制前门禁：delegate_task 子代理产出 (a)(b)(c)(d) 四维证据。 |
| `final-verification` | 3.13.4 | 最终完成 gate：证据映射验证 + Green Contract（L0-L4）。 |
| **实现辅助** | | |
| `test-driven-development` | 3.13.4 | TDD helper：RED → GREEN → REFACTOR。 |
| `subagent-driven-development` | 3.13.4 | 委派实现：显式 packet、两阶段 review、人工 oversight、结果缓存。 |
| `autonomous-multi-agent` | 3.13.4 | 父会话协调的本地多代理工作流：plan→spawn→collect→review→verify。控制面提供依赖 DAG、冲突检测、波次调度、缓存和恢复计划；受活动运行时并发/深度约束，不提供持久化分布式调度或自动 failover。 |
| `systematic-debugging` | 3.13.4 | Investigation 诊断能力与已授权修复的调试 helper：先复现隔离，诊断收尾后另行分类实现。 |
| `language-debuggers` | 3.13.4 | 交互式调试：pdb/debugpy（Python），node inspect/CDP（Node.js/TS）。 |
| **基础设施** | | |
| `security-review` | 3.13.4 | 五维度安全审查：依赖、密钥、注入、认证、配置。 |
| `ci-cd-integration` | 3.13.4 | CI/CD 搭建：GitHub Actions、GitLab CI、pre-commit hooks、pack 审计 CI。 |
| `database-migration` | 3.13.4 | 数据库迁移安全：Alembic、Django、原生 SQL、大表策略。 |
| `release-management` | 3.13.4 | 完整发布生命周期：语义化版本、changelog、部署策略、回滚。 |
| `documentation-standards` | 3.13.4 | 文档标准：README、ADR、API 文档、runbook、行内注释。 |
| `observability-standards` | 3.13.4 | 可观测性四支柱：结构化日志、RED/USE 指标、链路追踪、告警。 |
| `inspecting-hermes-desktop-dom` | 3.13.4 | 通过 CDP 读取 Hermes 桌面 DOM/CSS。 |
| `python-ecosystem` | 3.13.4 | Python：asyncio, Pydantic, Poetry/uv, FastAPI, pytest fixtures, 类型系统, 项目结构。 |
| `incident-response` | 3.13.4 | 生产事故：分级、先止损、沟通、复盘。 |
| `performance-testing` | 3.13.4 | 性能测试：负载、压测、profiling、SLO 基准。 |
| `contract-testing` | 3.13.4 | API 契约测试：Pact、OpenAPI schema 验证、CI 集成。 |
| `e2e-testing` | 3.13.4 | 端到端测试：Playwright/Cypress、用户旅程、flake 分类。 |
| `cloud-infrastructure` | 3.13.4 | 云基础设施与 IaC：Terraform、Pulumi、Docker、Kubernetes、拓扑、发布与漂移。 |
| `testing-strategy` | 3.13.4 | 单元/集成测试策略、fixtures、mocks、flaky test 与证据选择。 |
| `event-driven-systems` | 3.13.4 | 事件总线、队列、Webhook、投递语义、幂等、重放与 schema 演进。 |
| **AI/LLM 产品** | | |
| `llm-evaluation` | 3.13.4 | LLM/prompt/agent 评估：golden sets、回归测试、工具调用评估。 |
| `llm-engineering` | 3.13.4 | RAG、Agent 工作流、推理、模型路由、上下文边界与 LLM 可观测性。 |
| `data-quality-review` | 3.13.4 | 数据集/评估集/语料库质量：泄漏、漂移、代表性、审计。 |
| `data-engineering` | 3.13.4 | ETL/ELT、数据平台、批流管道、血缘、治理、回填与对账。 |
| `package-supply-chain` | 3.13.4 | 包发布、SBOM、来源证明、许可证、签名、Registry 与供应链。 |
| `domain-modeling` | 3.13.4 | 业务规则、限界上下文、领域语言、用户故事与验收设计。 |
| `database-performance` | 3.13.4 | 查询调优、索引、执行计划、连接池/锁竞争与性能基线。 |
| `embedded-iot` | 3.13.4 | 固件、设备、传感器、边缘软件、OTA、硬件在环与现场恢复。 |
| `game-development` | 3.13.4 | 游戏玩法、实时循环、资源、多人联机、性能与平台构建。 |
| `desktop-development` | 3.13.4 | 桌面应用、原生集成、权限、打包、签名与自动更新。 |
| `browser-extension` | 3.13.4 | 浏览器扩展、内容脚本、Service Worker、权限、消息与商店发布。 |
| **跨领域** | | |
| `compliance-audit` | 3.13.4 | 合规审计：SOC2、GDPR、HIPAA、审计跟踪。 |
| `team-coordination` | 3.13.4 | 多开发者协调：分支策略、代码审查委派、合并冲突。 |
| `github` | 3.13.4 | GitHub 操作：PR、issue、代码审查、仓库管理、认证。 |
| `codebase-inspection` | 3.13.4 | 代码库分析：代码行数、语言分布、代码注释比。 |
| `dependency-migration` | 3.13.4 | 外部依赖迁移：双写、影子读、金丝雀切换。 |
| `api-design-standards` | 3.13.4 | API 设计规范：REST/GraphQL/gRPC 命名、版本控制、错误格式。 |
| `feature-flags` | 3.13.4 | Feature Flag 模式：灰度发布、Kill Switch、清理生命周期。 |
| `error-handling-patterns` | 3.13.4 | 错误分类、退避重试、熔断器、优雅降级。 |
| `i18n-l10n` | 3.13.4 | 国际化和本地化：翻译工作流、RTL 支持。 |
| `mobile-development` | 3.13.4 | 移动端开发：iOS/Android/Flutter/React Native — CI、应用商店发布、测试金字塔。 |
| `node-backend` | 3.13.4 | Node后端：Express/Fastify/NestJS, Prisma, tRPC, GraphQL, serverless部署。 |
| `frontend-standards` | 3.13.4 | 前端：SSR/SSG, Tailwind, Storybook, Auth, Forms, Monorepo, TS严格, a11y, 性能。 |
| `java-ecosystem` | 3.13.4 | Java/Kotlin：Gradle/Maven, JUnit, Spring全家桶, Kotlin协程, MapStruct, AssertJ, Feign, GraphQL, CQRS, Quarkus, JVM调优。 |
| `software-migration-auditing` | 3.13.4 | 只读审计安装、升级、回滚与旧状态迁移，并在隔离环境运行对抗性探针。 |
| `project-bootstrap` | 3.13.4 | 新项目引导：脚手架、CI、pack 快速入门、术语表。 |
| `spring-framework` | 3.13.4 | Spring Boot 核心：分层架构、Bean验证、缓存、结构化日志、MapStruct、AssertJ。 |
| `spring-security` | 3.13.4 | Spring Security：SecurityFilterChain、JWT、OAuth2、CORS/CSRF、多租户、安全测试。 |
| `spring-data` | 3.13.4 | 高级 JPA：N+1检测、@Version乐观锁、读写分离、QueryDSL、Specification、Flyway。 |
| `spring-cloud` | 3.13.4 | 微服务：服务发现、Resilience4j、OpenFeign、WebFlux、GraphQL、CQRS、Spring Batch。 |
| `portable-dev-methodology` | 3.13.4 | 将 pack 方法论导出为可移植 AGENTS.md，支持非 Hermes 工具（Claude Code、Codex、Cursor 等）。 |
| **维护** | | |
| `workflow-shared-references` | 3.13.4 | 规范共享引用：字段定义、状态模板、故障分类、护栏。 |
| `profile-skill-sync` | 3.13.4 | 将缺失的全局技能同步到隔离 Hermes profiles 中。 |
| `workflow-pack-acceptance-suite` | 3.13.4 | Pack 级验收测试：结构审计、行为用例、商业就绪评估。 |

**已移除：** `spike`（并入 `exploratory-spike-execution`）、`writing-plans`（并入 `task-planning`）、`low-token-execution-mode`（废弃；策略由 `claw-inspired-operator` 继承）、`todo-validation-method-pack`（并入 `workflow-pack-acceptance-suite` Track D）。

**构建产物：** `dist/` 目录包含构建输出，已由 `.gitignore` 忽略。运行 `scripts/cleanup-artifacts.sh`（默认仅预览）；加上 `--apply` 才会删除 `__pycache__/` 目录、`*.pyc` 文件、`dist/` 与 `.pytest_cache/` 目录。

**语言覆盖：** Java（通过 `java-ecosystem` 加四个 `spring-*` 技能）是覆盖最深入的生态；Python 与 Node/TypeScript 各有一个技能加四份按需引用；前端和移动端均为单个技能。Go、Rust、C#/.NET 及其他语言有意暂无专用技能，延后至真实使用需求足以支撑扩展时再加入，遵循 pack 最小可行、需求驱动的扩展理念。

## 共享参考层

`workflow-shared-references/` 是可发现的支持型技能和共享引用所有者，但不是执行控制器或执行 lane。各 runtime skill 会把它作为 canon source，用于字段名、状态块、outcome schema、dispatch readiness、packet minimums、fault taxonomy、workflow guardrails、fast/ultra-small 边界、runtime load policy 与复杂度升级触发条件。

关键共享文件包括：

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

## 工作流路径

### Fast 路径

仅当修改局部、预期行为明显、风险低、可直接验证，并且不改变 user-visible、API-visible 或 architecture-visible contract 时，才走 fast。

主要技能：`fast-path-execution`。

当前 pack 还支持 `fast-path-execution` 内部的 ultra-small 快捷路径，但只有在 rubric 明确成立时才能使用。Fast 仍然要求真实本地验证；一旦不再符合条件，必须升级路径。

### Exploratory 路径

用于实验、spike、原型、可行性未知或需要降低不确定性的任务。它的正确输出通常是 keep/discard/next-experiment 决策，而不是生产完成声明。

主要技能：`exploratory-spike-execution`。

纯探索任务应以 exploratory result closeout 结束，而不是用 `final-verification` 伪装成生产完成声明。完整探索模式使用 brief；显式 No-Brief Mode 仅记录主题，并保留轻量的 keep/discard/next closeout。

### Investigation 路径

根因未知且目标是诊断时，使用 `systematic-debugging`，交付证据、诊断与交接/不变更决策；不授权修复。

### Audit 路径

只读范围 → 证据 → 分级发现 → 报告与交接。按范围选择审计能力；发现需要修复时另行分类，不把报告当实现验收。

### Lean 路径

用于范围有边界但仍然非平凡的工作。它保留关键 gate，但允许更轻量的产物。

主要技能：`lean-disciplined-execution`。

典型 lean 流程包含短 spec、紧凑任务计划或合法 task stub、实现、一次 `delegate_task` 独立审查、任务级或合法批量 `dual-review`，以及另行委派的独立 `final-verification`（L2+）。authority 与 acceptance clarity 足够时可采用 spec-lite direct execution，但不得跳过独立审查、dual review 或 final verification。

### Full 路径

当任务存在需求或方案歧义、架构/API 影响、范围更广、失败成本更高或存在实质设计选择时，应走 full。

主要流程：

1. `design-spec`
2. `task-planning`
3. implementation
4. 两路 `delegate_task` 独立交叉审查
5. 在任务或合法 review-batch 边界进入 `dual-review`
6. 另行委派的独立 `final-verification`（L3+）

Full 路径在大范围实现前保留设计批准真实性。

### Hotfix 路径

仅用于 SEV0/SEV1 生产事故的紧急代码修复。从 `incident-response` 进入（止损已执行后才开始修复）。

主要技能：`hotfix-execution`。

流程：hotfix brief → 实现 → `dual-review`（强制） → `final-verification`（L2，修复收口合约） → `release-management` 部署并做 L4 生产验证（或显式延后 24h 义务） → 24h 回归测试义务 → 回交 `incident-response`。

### AI Release 路径

用于 AI 行为变更上线生产（prompt、模型、检索、工具使用、agent 策略）。

主要技能：`ai-product-release`（唯一 operator 下的复合能力）：评估 → 安全关 → 数据质量 → 灰度 → L4 终验。无数据变更跳过须有注册的结构化理由；保留必要实现和事故/AI 叠加门禁。


## 恢复进行中的工作

当工作已经开始、需要恢复时，使用 `engineering-workflow-router`。它应把工作路由回最早尚未解决的合法 gate，而不是从头重来，也不是依赖聊天记录猜测状态。

## 实现纪律

- 对功能、bugfix 与行为变更，默认使用 `test-driven-development`，除非 TDD 被显式豁免或真实不适用。
- 当批准的计划包含适合并行委派的独立任务时，使用 `subagent-driven-development`。
- 需要强制性任务级审查时，使用 `dual-review`（验收 + 质量含自动检查）。
- 当 bug、失败检查或 unexpected behavior 阻塞前进时，使用 `systematic-debugging`。
- Lean/full 与要求双审的发布路径，任务或合法 batch 收尾前必须经过 `dual-review`；fast 不加载它。
- 对 lean 或 full 的生产工作，在声称完成前必须经过 `final-verification`；fast 使用自身内联的 L0/L1 self-verification。

## 仅规划 helper

以下用于用户要求"只规划、不执行"的场景：

- `task-planning`（Plan-Only 模式）：检查上下文，把简洁可执行计划写入工作区，然后停止。

不要把仅规划 helper 当作 runtime execution gate 的替代品。

## 维护与验证 helper

- `profile-skill-sync`：当 `isolation_mode=clean` 的 Hermes profile 看不到新加的全局技能时使用。
- `workflow-pack-acceptance-suite`：Pack 级验收测试（结构审计、行为用例、商业就绪评估）。Track D 提供了原 `todo-validation-method-pack` 的 live-validation 配方。

## 本 pack 保留的操作规则

- 在有意义的执行、评审、恢复或完成声明前，先确认 readiness。
- 路由选择基于决策成本与失败成本，而不只是任务大小。
- Full 路径在大范围实现前必须先设计。
- 当 approval truth 是必要条件时，full broad execution 前需要显式批准。
- 小型可执行任务应包含 acceptance basis、definition of done、checks 与 TDD status。
- 保留所选路径要求的任务级或合法批量 dual review。
- 完成声明必须有证据支撑。
- 修复最窄已确认 blocker，然后重跑被阻塞的 gate。
- terminal chatter、logs、diffs 与 raw tool output 只是 evidence input，不是真实状态本身。
- 保留 canonical next step 与 resume state，让未来会话无需翻聊天记录也能继续。

## 快速开始

1. 加载 `claw-inspired-operator`。
2. 给 Hermes 一个真实的软件开发任务。
3. 让 controller 将任务分类为 fast、exploratory、investigation、lean、full、hotfix、ai_release 或 audit。
4. 让它进入所选路径，而不是停留在路由说明。
5. 保持必要 gate 可见。
6. 在任何完成声明前，确认正确的收尾已经通过：exploratory/investigation 需要各自 closeout，audit 需要报告交付，fast 使用内联 self-verification，lean/full 与 release 路径需要 `final-verification`。

## 常用提示词

中文：

```text
使用 software-development workflow pack，从 claw-inspired-operator 开始。请先路由这个任务，然后进入正确路径执行，保留必要 gate；在满足所选路径的验证、closeout 或报告交付条件前，不要声称完成：<任务>
```

英文：

```text
Use the software-development workflow pack. Start from claw-inspired-operator. Route this task, execute the selected lane, preserve required gates, and do not claim completion until the correct verification or closeout has passed: <task>
```

## 补充文档

- `INSTALL.md`
- `INSTALL.zh-CN.md`
- `DESCRIPTION.md`
- `prompt-presets.md`
- `PUBLIC-RUNTIME-SURFACE.md`
- `LOW_TOKEN_ARCHITECTURE.md`
- `docs/release/release-checklist.md`
- `docs/release/V1-RELEASE-NOTES.md`
- `docs/release/V1-RELEASE-NOTES.zh-CN.md`
- `docs/maintainers/STYLE-GUIDE.md`
- `docs/maintainers/CLAW-ALIGNMENT.md`

