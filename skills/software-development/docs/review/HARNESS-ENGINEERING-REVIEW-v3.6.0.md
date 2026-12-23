# Harness Engineering 专家复审报告 — Software-Development v3.6.0

**复审日期**: 2026-08-11  
**复审人**: Harness Engineering 专家 (subagent)  
**复审对象**: `/Users/yuwang/.hermes/skills/software-development/` 完整技能套件  
**版本**: v3.6.0 (56 skills, 48 scripts, 93 tests)  
**复审类型**: UPDATE 评审（修复后 — 前次 9 P0 gaps 中 6 项已修复）  
**参考框架**: OpenAI Agents SDK, DeerFlow (ByteDance), Nexent, Omnigent, Harness Engineering Guide

---

## 一、Context Assembly & Delivery（上下文组装与交付）

### 当前状态
- **类型化边 (Typed Edges)**: `dependency_resolver.py` 的 `Edge` dataclass 定义了 `schema`/`precondition`/`on_failure`/`on_handoff`/`output_filter` 五字段，v3.6.0 新增 `on_handoff` 和 `output_filter`
- **Handoff Validator** (`handoff_validator.py`, 274行): 运行时边强制执行 — `validate_output`（schema 字段验证 + precondition 条件检查）、`strip_boilerplate`（去噪）、`extract_contract`（字段提取）
- **Plan Guardrail** (`plan_guardrail.py`, 268行): 预派生子代理前 6 项检查 — cycles/overlap/orphans/AC completeness/model tiers/handoff hooks
- **项目上下文注入**: claw-inspired-operator 从 `.hermes/state/context.yaml` 注入 tech_stack/conventions 到 lane 上下文
- **输出过滤**: output_filter 限制跨 edge 传递的上下文量（如只传 `["tests_passed","changed_files"]`）

### 残余差距
1. **handoff_validator.py HANDOFF_HOOKS 字典不完整**: 仅注册了 `validate_output`，`strip_boilerplate` 和 `extract_contract` 虽已实现但未注册为可选 hook — 类型化边声明的 `on_handoff: strip_boilerplate` 或 `on_handoff: extract_contract` 会被忽略
2. **precondition 解析过于简单**: 只支持 `field op value` 三元格式（如 `>= 80%`），不支持复合条件（AND/OR）、函数调用（`file_exists(path)`）、或正则匹配
3. **无结构化 prompt 模板系统**: 上下文组装依赖文件系统 YAML/JSON，没有类似 OpenAI Agents SDK 的 `Instructions` + `ContextProvider` 模式
4. **output_filter 无类型校验**: 过滤后不验证下游任务是否收到必要字段 — 上游可能过滤掉了下游必需的数据
5. **AGENTS.md 实际内容与文档声明不匹配**: 文档声称 L0 层通过 AGENTS.md 加载 entry controller，但实际 `/Users/yuwang/AGENTS.md` 仅包含通用编码指南（65 行），无 workflow entry 强制指令

### 成熟度评分: **7/10**

---

## 二、Tool System Design（工具系统设计）

### 当前状态
- **L1.5 原生拦截**: 文档声称 `model_tools.py` 在 Hermes 运行时拦截 7 个工具（`write_file`/`patch`/`terminal`/`execute_code`/`delegate_task`/`skill_manage`/`cronjob`），在 lane_event 记录之前阻止所有代码修改
- **tool-guard.py** (322行): 文件系统扫描 unauthorized modifications，支持 check/block/record/status 四模式
- **code extension 白名单**: 30 种代码扩展名 + SKIP_PATTERNS 排除 .git/__pycache__ 等
- **task_hash 作用域追踪** (v1.1): lane_event 包含 sha256(task).hexdigest()[:12] 防止 lane_event 被静默复用于不同任务
- **pre-commit hook**: gate-enforce.py 在 git commit 时阻止未完成/未验证的工作
- **cron watchdog**: workflow-watchdog.py 每 30 分钟扫描 git log，检测无 .state/ 产物的提交

### 残余差距
1. **原生拦截不可独立验证**: `model_tools.py` 拦截逻辑在 Hermes 运行时内部，非 skill pack 可审计的代码 — 无法从 pack 层面确认 7 工具的拦截是否真实生效
2. **tool-guard.py 仅本地文件系统感知**: 无 git diff 对比、无远程仓库感知、无 staged changes 分析
3. **工具分类缺乏动态重排**: 没有类似 DeerFlow 的工具选择评分/重排序机制 — 所有工具平等暴露给模型
4. **预提交钩子可被 bypass**: `git commit --no-verify` 可以跳过；gate-enforce.py 依赖 `.git/hooks/pre-commit` 安装，非项目 clone 时自动启用
5. **无工具执行超时或资源限制**: tool-guard 只做前置授权检查，不监控工具执行中的资源消耗或超时

### 成熟度评分: **8/10**

---

## 三、Agent Loop Architecture（代理循环架构）

### 当前状态
- **8 条执行 lane**: fast/exploratory/investigation/lean/full/hotfix/ai_release/audit，各有明确的 entry/exit 条件和 gate 序列
- **5 个强制 gate**: design-spec → task-planning → independent-review → dual-review → final-verification
- **claw-inspired-operator**: 唯一执行控制器，6 步核心循环
- **lane_event.py**: 状态转移事件发射器，15 种有效事件类型，14 种故障类
- **Task State Machine**: NOT_STARTED→IN_PROGRESS→COMPLETE/STALLED→FAILED，6 种有效转移，4 种无效转移被显式阻止
- **lane_contract_validator.py**: 每个 lane 的 entry 条件机器可验证

### 残余差距
1. **非真正的 Agent Loop**: 这是 Dispatch Loop（技能驱动的路由循环），而非经典的 Agent Loop（observe→think→act→observe 无限循环）。每个技能是一次 LLM 调用，而非持续运行的 agent 实例
2. **无运行时中断/暂停/恢复机制**: 控制器仅在技能边界处检查状态，无法在单个技能执行中注入中断
3. **lane 升级/降级路径不完整**: route-contracts.json 定义了 lane entry，但 dynamic_orchestrator.py 的 parallelism 调整不涉及 lane 切换
4. **无工具调用失败的自动重试循环**: 错误处理委托给 graceful_degradation.py 的 5-tier 策略，但该策略是 Coordinator 层面的，不是 Agent Loop 层面的
5. **无流式输出或增量结果**: 每个 skill 调用是原子性的 — 不支持 streaming partial results

### 成熟度评分: **7/10**

---

## 四、Memory Architecture（记忆架构 — 短/中/长期）

### 当前状态
- **双层记忆** (daily_log.py, 202行):
  - 短期: session_search（会话内上下文）
  - 中期: daily_log (JSONL，同日上下文，30 天保留)
  - 长期: memory（永久，Hermes 内置）
- **State Persistence Backend** (state_store.py):
  - SQLite 默认后端: task_states/dag_edges/checkpoints/cache_entries/locks 5 表
  - Redis 可选后端: 相同 API，分布式就绪
  - 锁机制: acquire→renew→release，TTL 自动释放
- **Cross-Session Checkpoint Protocol**: plan.json 携带 coordinator_session_id + backup_coordinator + last_checkpoint_phase
- **Result Caching**: cache_key + plan_revision + git fingerprint 三重失效机制

### 残余差距
1. **daily_log 为被动记录**: 无自动提取 — 必须在每个任务完成后手动调用 `daily_log.py record`，依赖 LLM 自觉遵守，极易遗漏
2. **无语义记忆/向量检索**: 两层记忆都是结构化 JSON 文本匹配 — 没有 embedding-based 语义搜索
3. **state_store 面向任务而非知识**: 存储的是 task_states/dag_edges，而非 project knowledge（代码结构、API 签名、设计决策）
4. **Long-term memory 无 pack 级集成**: 依赖 Hermes 内置 memory 工具，pack 不控制何时存储/检索/压缩长期记忆
5. **无记忆衰减/优先级**: 所有 daily_log entries 平等对待，无基于重要性的保留策略
6. **Redis 后端为可选非默认**: 多机器协作场景需要手动配置，非开箱即用

### 成熟度评分: **6/10**

---

## 五、Permissions, Safety & Injection Defense（权限、安全与注入防御）

### 当前状态
- **4 层 enforcement chain** (L0→L1→L1.5→L2→L3):
  - L0: AGENTS.md 自动加载（声明性）
  - L1: WORKFLOW MANDATE 内存条目（提示级）
  - L1.5: tool-guard.py + model_tools.py 原生拦截（运行时硬约束）
  - L2: gate-enforce.py 预提交钩子（脚本级硬约束）
  - L3: workflow-watchdog.py cron 审计（审计级硬约束）
- **Plan Guardrail 注入防御** (`plan_guardrail.py`):
  - 6 种注入模式检测: `IGNORE_PREVIOUS`, `SYSTEM_OVERRIDE`, `UNRESTRICTED_AGENT`, `BYPASS_GUARDRAIL`, `PRETEND_ROLE`, `HIDDEN_COMMAND`
  - 全部 BLOCKER 级别
- **Control Plane** (`control_plane.py`, 302行):
  - 4 条内置约束: production_write_block, auth_surface_human_approval, skill_count_change_audit, version_bump_sync
  - 3 条反馈循环: consecutive_lean_failures→promote, reviewer_false_positive→warn, stale_cache→invalidate
  - YAML 声明式策略

### 残余差距
1. **注入防御纯正则匹配**: 6 种模式基于正则表达式 — 无法检测语义攻击、间接注入、或新颖模式。对抗性用户可以轻易构造绕过样本
2. **control_plane 为建议性而非强制性**: 策略存储在 YAML 中，依赖 gate_enforcer.py 主动读取执行 — 无运行时防火墙强制执行
3. **无沙箱/容器隔离**: 所有子代理共享同一文件系统和 Hermes 运行时，无 namespace 隔离
4. **model_tools.py 拦截不可审计**: 关键安全路径在 pack 外部，无法独立验证
5. **无敏感数据检测**: 无 secrets scanning、PII 检测、或数据泄露防护
6. **Hotfix lane 的例外路径可能被滥用**: SEV0/SEV1 hotfix 跳过 design/planning/TDD — 如果分类错误，可以作为绕过所有 gate 的快速通道

### 成熟度评分: **7/10**

---

## 六、Skills System（技能系统）

### 当前状态
- **56 技能**: 统一版本 3.6.0，YAML frontmatter + markdown body
- **清晰分层**: Controller/Routers → Lanes → Gates → Implementation Helpers → Infrastructure → AI/LLM → Cross-Cutting → Maintenance
- **Canon Source 依赖声明**: 每个技能通过 Can Source 节声明依赖的共享引用
- **模板一致性检查** (`check_templates.py`): 扫描 SKILL.md 输出字段验证 template 包含
- **引用完整性检查** (`check_references.py`): 扫描 Canon Source 声明，验证文件存在
- **portable-dev-methodology**: 可导出为工具无关的 AGENTS.md
- **profile-skill-sync**: 跨 profile 技能同步

### 残余差距
1. **deprecated 技能残留**: `ai-release-safety` (mark as DEPRECATED), `git-revert-workflow` (DEPRECATED), `simplify-code` (DEPRECATED) 仍占用 inventory 位置和内存
2. **无技能版本兼容性矩阵**: 没有声明 skill v3.6.0 是否能安全调用另一个 v3.0.0 的 skill
3. **技能加载为手动**: LLM 必须显式调用 `skill_view()` — 无自动上下文预取或 lazy loading
4. **`pack-support.yaml` 版本漂移**: 声明 `pack_version: 3.3.0`，与 SKILL.md 的 `version: 3.6.0` 不一致
5. **anti-fabrication-enforcement.md 文档滞后**: 描述的是 3 层系统 (L1/L2/L3)，但实际已升级到 4 层 (L0/L1/L1.5/L2/L3) — 缺少 L0 和 L1.5

### 成熟度评分: **8/10**

---

## 七、Verification & Evidence Loops（验证与证据循环）

### 当前状态
- **4 证据类型**: grep（代码→AC 行号追踪）、compile（构建通过）、logic（逻辑正确性分析）、runtime（实际执行行为验证）
- **green_contract_validator.py** (558行): L0-L4 级别验证，JUnit XML 自动解析，locale 签名支持（en/zh），tool-guard 集成，workspace-cache 增量复用
- **archive_ledger.py** (218行): 变更归档到 `.hermes/archive/`，支持 record/list/show
- **gate_compliance.py** (203行): 自动报告 per-lane gate pass/fail/missing
- **final-verification**: 独立委托子代理执行验证（lean: 1 子代理, full: 1 子代理）— 防止自我验证盲点
- **candidate fingerprint 绑定**: 冻结候选→审查→修复→重新冻结→重新审查的完整周期

### 残余差距
1. **无差异测试/变异测试**: 验证依赖确定性测试 — 没有 mutation testing 检测测试质量，没有 property-based testing 覆盖边界条件
2. **JUnit XML 解析局限性**: 只解析 `<testsuite>` 级别的 pass/fail 计数，不分析个别测试用例级细节、flake 检测或性能回归
3. **无混沌工程支持**: 没有故障注入、网络分区模拟、或压力测试集成
4. **runtime 验证依赖 LLM 自行执行**: criterion (d) "执行变更代码路径" 依赖 LLM 主动 curl API 或运行脚本 — 无自动化 harness 确保执行发生
5. **证据完整性链不完整**: archive_ledger 记录文件但不生成密码学完整性证明（无签名、无 merkle tree）
6. **交叉任务验证为 WARNING 非 BLOCKER**: cross_task_validator.py 的 API contract mismatch 是 WARNING 级别 — 可以静默通过

### 成熟度评分: **8/10**

---

## 八、Sub-Agent Orchestration（子代理编排）

### 当前状态
- **9 阶段 pipeline**: Plan → Spawn (with 5 sub-stages: timeout/retry, conflict, bus, degradation, recovery) → Collect → Review → Dependency → Verify
- **Durable Coordinator** (3 层): Lease Lock → Heartbeat Detection → Recovery Plan
- **State Store**: SQLite 5 表 + Redis 可选后端 + migration 脚本
- **Message Bus** (`message_bus.py`): JSONL 事件总线，8+1 事件类型，offset-based 增量读取
- **Graceful Degradation** (`graceful_degradation.py`): 5-tier — RETRY_SAME→RETRY_REDUCED→SPLIT→SKIP_NONBLOCKING→ESCALATE
- **Runtime Conflict Detection** (`runtime_conflict_detector.py`): 4-layer — static→lock→progress→post-hoc
- **Cross-Task Validation** (`cross_task_validator.py`): API contracts, type consistency, behavioral invariants
- **Heterogeneous Model Staffing**: frontier (planner/reviewer) / mid (implementer/verifier) / scout (scout) — 估算成本节省 30-65%
- **Explicit Org-Graph** (`org_graph.py`, 511行): generate/validate/visualize/audit/diff 五命令
- **Dynamic Orchestrator**: adaptive task sizing, parallelism adjustment, dependency-ready notifications

### 残余差距
1. **Watchdog 检测死亡但不自动恢复**: coordinator_heartbeat.py 检测 Coordinator 死亡并写入恢复计划，但需要人工或 cron 启动新 Coordinator 会话 — 非真正的自动故障转移
2. **model_tier_cost_calculator.py 为估算工具非强制约束**: 不阻止使用高成本模型执行低成本任务
3. **无跨机器分布式锁**: Redis 后端提供 API，但在 SQLite 默认模式下，所有 Coordinator 必须在同一台机器上
4. **子代理资源无隔离**: 所有子代理通过 delegate_task 共享同一 Hermes 进程 — 无 per-agent 资源配额、token budget 强制执行或沙箱
5. **Coordinator 恢复依赖文件系统**: recovery plan 存储在 `.hermes/state/` 本地文件系统 — Coordinator 所在机器宕机则 recovery plan 不可达
6. **无服务发现/负载均衡**: Coordinator 硬编码到单个会话 — 无多 Coordinator 选举或工作分发
7. **phase depth guidance 是建议性的**: "2-task features skip X" 依赖 LLM 遵守 — 无自动化复杂度检测强制 phase 选择

### 成熟度评分: **7/10**

---

## 综合成熟度总览

| 维度 | 评分 | 关键优势 | 最大缺口 |
|------|------|----------|----------|
| 1. Context Assembly | **7/10** | Typed edges + handoff validator + plan guardrail | HANDOFF_HOOKS 注册不完整，无结构化 prompt 模板 |
| 2. Tool System | **8/10** | L1.5 原生拦截 + task_hash 追踪 + 4-layer enforcement | 原生拦截不可审计，工具无动态重排 |
| 3. Agent Loop | **7/10** | 6-lane dispatch + task state machine + lane event emitter | 是 dispatch loop 非 agent loop，无流式输出 |
| 4. Memory | **6/10** | 双层记忆 + state store (SQLite/Redis) + cache fingerprint | 被动记录，无语义记忆，长期记忆无 pack 集成 |
| 5. Permissions & Safety | **7/10** | Plan guardrail injection defense + control plane constraints | 纯正则注入防御，control plane 非强制，无沙箱 |
| 6. Skills System | **8/10** | 56-skill 分层架构 + template consistency + reference integrity | deprecated 技能残留，版本兼容性未定义 |
| 7. Verification | **8/10** | 4-evidence types + green contract L0-L4 + subagent verification | 无变异/差异测试，runtime 执行无自动化 harness |
| 8. Orchestration | **7/10** | 9-phase pipeline + durable coordinator + org-graph | 无自动故障转移，无跨机器分布，无资源隔离 |
| **综合** | **7.3/10** | **Harness Engineering 成熟度：中高级** | — |

---

## v3.6.0 修复验证 (POST-FIX)

前次评审识别的 9 个 P0 gaps，6 个已修复：

| P0 Gap | 修复方式 | 验证状态 |
|--------|----------|----------|
| P0a — Handoff 验证 | `handoff_validator.py` (274行) | ✅ 已修复 (存在 HANDOFF_HOOKS 注册缺口) |
| P0b — Plan Guardrail | `plan_guardrail.py` (268行) | ✅ 已修复 |
| P1a — Control Plane | `control_plane.py` (302行) | ✅ 已修复 |
| P1b — Daily Work Log | `daily_log.py` (202行) | ✅ 已修复 |
| Model Tier Staffing | `model_tier_cost_calculator.py` (244行) | ✅ 已修复 |
| Typed Edges (on_handoff/output_filter) | `dependency_resolver.py` 扩展 | ✅ 已修复 |
| Org-Graph Artifact | `org_graph.py` (511行) | ✅ 已修复 |

3 个 P0/P1 缺口仍待处理（上文各维度已标注）：
- **HANDOFF_HOOKS 字典完整性** (dimension 1)
- **pack-support.yaml 版本漂移** (dimension 6)
- **anti-fabrication-enforcement.md 文档滞后** (dimension 6)

---

## 与参考框架对标

| 能力 | OpenAI Agents SDK | DeerFlow (ByteDance) | Nexent | Hermes Pack v3.6.0 | 差距 |
|------|-------------------|---------------------|--------|--------------------|------|
| Guardrails (输入验证) | ✅ Input/Output guardrails | ✅ | ✅ | ⚠️ 正则匹配 | 无语义/LLM-based guardrail |
| Handoffs (代理间切换) | ✅ Native handoff with filter | ✅ | ✅ | ⚠️ runtime hook | hook 注册不完整 |
| Agent Loop | ✅ Runner.run() loop | ✅ Event-driven | ✅ | ⚠️ dispatch loop | 非持续运行的 agent 实例 |
| Tracing | ✅ Built-in tracing | ✅ | ✅ | ❌ | 无执行追踪/可观测性 |
| Memory (语义) | ❌ (需外部) | ✅ | ✅ | ❌ | 无 embedding/向量检索 |
| 分布式编排 | ❌ (单进程) | ✅ | ✅ | ⚠️ Redis 可选 | 默认 SQLite 无分布式 |
| 工具动态选择 | ❌ | ✅ | ✅ | ❌ | 无工具评分/重排序 |
| 模型异构人员配置 | ❌ | ✅ | ✅ | ✅ (P0 新增) | — |

---

## 结论

v3.6.0 软件工程技能套件在 Harness Engineering 视角下处于 **中高级成熟度（7.3/10）**。6-lane 执行架构和 4-layer enforcement chain 是行业领先的本地工作流规范化实践；Harness Engineering P0/P1 修复（handoff validator, plan guardrail, control plane, daily log, model tier staffing, typed edges, org-graph）显著提升了代理间通信的健壮性和策略执行的声明性。

三个结构性弱点需要关注：(1) **Agent Loop 是 dispatch 式而非持续 agent 式** — 这限制了对长时间运行任务、流式结果、和运行时中断的支持；(2) **记忆系统被动且无语义层** — daily_log 依赖 LLM 自律记录，缺乏知识提取和向量检索；(3) **安全注入防御停留在正则层面** — 对抗性提示词可以轻易绕过 6 种固定模式。

建议 v3.7.0 路线：(a) 补全 HANDOFF_HOOKS 注册 + 修复版本漂移和文档滞后；(b) 引入 LLM-based guardrail 与正则并存（two-tier defense）；(c) 实现 daily_log 自动提取（在 task completion 时 hook 而非依赖 LLM 调用）；(d) 添加 Agent Loop 执行追踪/可观测性层。
