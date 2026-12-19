# Design Spec — fish_harness 平台（full lane）

- revision: r1
- authority_source: 用户请求（2026-12-18，"实现一套和 Hermes, CodeX, ClaudeCode, DeepSeek Harness 完整等价的 Harness 工具平台…完整借鉴优点…给出完整详细的设计方案。并独立评审…代码放到 ~/fish_harness"）
- approval_state: approved（用户显式授权设计 + 实现 + 独立评审 + 代码落地）
- status: current

## Objective

在 `~/fish_harness` 交付一个 Python、零第三方运行时依赖的 agent harness 平台 `fish_harness`（CLI `fish`），架构上吸收 Hermes / Codex CLI / Claude Code / DeepSeek Harness 的核心机制，并附带四家架构研究报告、详细设计方案、可运行代码、自动化测试与独立评审记录。

## Non-goals

- 不做 GUI/TUI 富界面、不做多平台 IM 网关适配器。
- 不做远程/分布式执行、不做 Linux/Windows 沙箱实现（非 macOS 显式降级为策略门 + 提示）。
- 不交付真实商业模型凭据；默认离线 `mock` provider，可切换 OpenAI 兼容 HTTP provider。

## Recommended approach

分层：`kernel`（服务/事件/可逆插件注册 + profile/bundle 配置）→ `session`（仅追加 JSONL 事件日志 + 投影/fork/resume）→ `thread`（Op/Event 双队列，UI 无关）→ `loop`（turn/step，条件驱动，steering、compaction、hooks、stop）→ 能力插件（prompt / providers / tools 管线 / permissions+sandbox / hooks / skills / memory / subagents / compaction / mcp）→ 前端（CLI one-shot、exec JSONL、REPL、JSON-RPC app-server）。设计细节见 `docs/DESIGN.md`，四家研究见 `docs/RESEARCH.md`。

## Constraints

- Python ≥3.10（本机用 `python3.11`），仅标准库。
- 默认无网络：测试通过 `mock` provider 与本地假 MCP 服务器离线执行。
- 安全默认 fail-closed：未批准的高风险动作被拒绝而非放行。

## Acceptance Criteria

| ID | 可观察结果 | source_ref |
|---|---|---|
| AC-1 | 插件内核：服务/事件监听/可逆 effect 注册；waterfall 中间件可改写或短路；dispose 后注册全部回滚；profile/bundle 配置分层合并生效。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#4 |
| AC-2 | 会话与协议：仅追加 JSONL 日志为唯一真相；resume 重建消息；fork 生成带 parent 的独立会话；Thread `submit(Op)`/`next_event()` 解耦；CLI、exec JSONL、JSON-RPC app-server 共用同一事件流。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#4 |
| AC-3 | 循环与工具：条件驱动 turn/step；mock provider 驱动多步 tool call；工具经 pre-execute→execute→post-execute 管线；`apply_patch` 支持锚点+模糊匹配；输出截断与密钥脱敏。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#4 |
| AC-4 | 安全：三档权限模式 + 规则 DSL（deny>ask>allow）+ 路径越界/敏感路径阻断 + 审批回调 + macOS Seatbelt profile 生成 + Guardian fail-closed。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#2,#3 |
| AC-5 | 扩展能力：hooks 可 block；skills 渐进披露+skill_manage；memory 硬预算+冻结快照；compaction 剪枝+摘要并写 compact_boundary；subagents 隔离/工具过滤/深度限制/后台回注；MCP stdio 客户端可发现并调用假服务器工具。 | 用户请求「完整借鉴优点」;docs/RESEARCH.md#1,#3,#4 |
| AC-6 | 交付验证：unittest 全绿；RESEARCH/DESIGN/REVIEW/README 与实现一致；两名独立评审者（第二名审计第一名证据）+ 验收/质量判定 + final verification。 | 用户请求「完整详细设计方案并独立评审」 |

## Verification notes

- 测试命令：`cd /Users/yuwang/fish_harness && python3.11 -m unittest discover -s tests -v`
- 运行演示：`python3.11 -m fish_harness.cli run "..." --provider mock`
- 独立评审证据：`.hermes/state/reviews/`，最终验证使用 `gate_enforcer.py --outputs`。

---

# Spec Revision r2 — Hermes 等价平台层（第二阶段）

## Objective (r2)
在已冻结的 full 路线基础上，把 Hermes Agent 的核心平台能力落到 fish_harness：配置与模型/Provider、Profile 隔离、工作区/分区、Agent 管理、对话管理、IM 网关接入、定时任务、技能库（含外部技能源与 tap）、插件管理、MCP 管理、桌面/控制台。

## Constraints (r2)
- 仍为纯标准库（Python ≥3.10），零第三方运行时依赖；所有联网能力可离线测试（本地 HTTP 假服务器/本地目录/zip）。
- 保持既有 155 个测试全绿；不破坏既有 CLI/JSON-RPC/事件流契约。
- 凭证只以环境变量名或 ${VAR} 引用，不落明文；外部内容（zip/url/插件/技能）安装前做路径穿越、符号链接、大小上限与 secret 扫描。

## Acceptance Criteria (r2)

| ID | 可观察结果 | source_ref |
|---|---|---|
| AC-7 | 配置与模型：点路径 config get/set/unset 持久化；${VAR}/${env:VAR} 展开；providers 定义（custom:<name>/key_env/default_model/models/api_mode）解析；fallback_providers 链在首选失败时切换；fish model/provider CLI 可用。 | 用户请求:配置模型;Hermes study CLI/配置/模型 |
| AC-8 | Profile：profile 即独立 home 目录；create/use/list/show/delete/current；解析优先级 flag > FISH_PROFILE > active_profile > default；配置、会话、技能、插件、cron 随 profile 隔离。 | 用户请求:各种配置/分区;Hermes study Profile |
| AC-9 | 工作区与 Agent：sqlite 工作区库（add/list/show/use/remove/folder/最长前缀 resolve/partitions）；AgentStore（create/list/show/use/update/rm，persona SOUL.md、model/provider/skills/toolsets/disabled_tools/permission_mode/workspace）；运行时按 AgentSpec 生效（人格段落、技能子集、工具过滤）。 | 用户请求:工作区/分区管理;智能体管理;创建Agent |
| AC-10 | 对话管理：sqlite 会话索引；new/list/show/fork/rename/pin/unpin/archive/delete/search/stats；记录 title/agent/workspace/source/parent；resume 恢复上下文；搜索命中消息内容。 | 用户请求:新增对话;Hermes study 会话 |
| AC-11 | IM 网关：Message/SessionSource/build_session_key；Adapter 基类 + memory/filequeue/http-webhook 实现；PairingStore（加盐哈希配对码、TTL、限速、常量时间比较）；授权（白名单/allow_all/pairing，白名单存在时陌生人静默）；SessionRouter（key→session，忙时排队，/new /help）；delivery ledger；gateway CLI；HTTP webhook 端到端 echo 回复。 | 用户请求:接入IM;Hermes study gateway/IM |
| AC-12 | 定时任务：schedule 解析（cron 5 段/interval/once）+ compute_next_run；jobs.json 原子存储与锁；tick 抢锁、先推进 next_run_at 再执行（至多一次）、repeat/失败计数/暂停/恢复/立即执行/日志；script 无 agent 与 agent prompt 两种模式；executions 存储；cron CLI。 | 用户请求:定时任务;Hermes study cron |
| AC-13 | 技能库：分层扫描含 category 子目录；install（本地目录/zip/URL SKILL.md/tap 引用）带路径穿越/符号链接/大小/私钥扫描；lock.json 账本（source/hash/files）；update/uninstall/audit；taps add/list/rm/search/tap-install；skills CLI。 | 用户请求:技能库(安装/连接/下载外部技能库);Hermes study skills |
| AC-14 | 插件系统：plugin.yaml/json manifest；用户与项目插件发现；enabled/disabled 配置；register(ctx) 上下文（register_tool/hook/command/skill/on_unload）；逆序卸载回收工具/hook/命令；plugin-data 目录；install/remove/enable/disable CLI；插件工具与 hook 在运行时生效。 | 用户请求:插件管理;Hermes study plugins |
| AC-15 | MCP 管理：config mcp_servers 驱动（stdio command/args/env 与 HTTP url/headers，enabled、tools.include/exclude、trust、timeout）；mcp__server__tool 命名（清洗+64 截断）；失败隔离记录；test/list/add/rm/enable/disable CLI；HTTP 与 stdio 均经假服务器端到端验证。 | 用户请求:连接MCP;Hermes study MCP |
| AC-16 | 控制台与交付：fish desktop 本地 HTTP 控制台（单页 HTML + overview/sessions/agents/workspaces/cron/skills/plugins/mcp JSON API + chat POST）；app-server 扩展只读方法；全部 CLI 组接线；unittest 全绿（≥240）；docs/HERMES_STUDY.md、DESIGN/README/REVIEW 同步；两名独立评审 + 验收/质量 + final verification L3。 | 用户请求:完整了解Hermes并实现核心功能;桌面端功能 |


## Material packet mapping (r2)

评审包上限为 6 条 material criteria；r2 的详细 AC-7..AC-16 在 plan.json 聚合为 6 条 material AC：
AC-7=原 AC-7+AC-8（配置/模型/Profile）；AC-8=原 AC-9（工作区+Agent）；AC-9=原 AC-10（对话管理）；
AC-10=原 AC-11（IM 网关）；AC-11=原 AC-12（定时任务）；AC-12=原 AC-13..AC-16（技能库/插件/MCP/控制台/交付验证）。


---

# Spec Revision r3 — 原生 macOS Desktop App

## Objective (r3)
交付真正的 macOS 原生桌面应用（SwiftUI + AppKit，编译为 `FishHarness.app`，可双击/从 Dock 启动），而非网页；后端由随 app 打包的 Python 后端（fish_harness）通过本机回环 HTTP JSON API 提供完整功能：对话/会话、Agent、工作区、定时任务、技能库、插件、MCP、模型/Provider、Profile、网关、配置/诊断。

## Constraints (r3)
- 应用为 Mach-O arm64 原生可执行文件，SwiftUI 界面，App Bundle 含 Info.plist/图标/内置后端资源；可离线运行（默认 echo provider，可切真实 provider）。
- 后端仍零第三方依赖；旧 241 测试必须保持全绿。
- 安全：后端只绑定 127.0.0.1；app 退出时终止子进程；不引入网络下载。

## Acceptance Criteria (r3, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-13 | 桌面后端 API v1：overview/chat/sessions(CRUD+search+fork+pin+archive)/agents(CRUD+use+toolset/persona)/workspaces(CRUD+folders+resolve+use)/cron(CRUD+pause/resume/run/logs)/skills(install dir/zip+update+uninstall+audit+taps)/plugins(install+enable/disable+remove)/mcp(add/test/toggle/remove)/models+providers/profiles/config/gateway 全部可用并有 HTTP 测试。 |
| AC-14 | 原生 app：`desktop/*.swift` 编译为 `dist/FishHarness.app`（Info.plist、图标、内置后端 src），`--smoke` 自检通过；GUI 启动后进程与窗口存活，自动拉起后端并连接；退出时清理子进程。 |
| AC-15 | Desktop 完整功能界面：侧栏导航 Chat/Sessions/Agents/Workspaces/Cron/Skills/Plugins/MCP/Models/Profiles/Gateway/Overview/Config，聊天可发送并展示回复、可新建/切换会话；各资源可列表/创建/编辑/删除/操作；支持文件夹选择器（NSOpenPanel）、搜索、顶部状态与错误提示、菜单快捷键（新建对话/刷新）。 |
| AC-16 | 集成验证与交付：新增 Python 测试（API + app bundle/smoke）全绿且总数 ≥261；`scripts/build_desktop_app.sh` 可重复构建；docs/HERMES_STUDY.md 与 README 增补 Desktop App 说明；双独立评审 + 验收/质量 + L3 final verification 绑定最终指纹。 |


---

# Spec Revision r4 — 对话上下文管理 v2 与技能自动学习/积累

## Objective (r4)
把对话上下文管理从「阈值触发、全量摘要」升级为 Hermes 式分层上下文引擎，并引入可积累的技能学习闭环：词法/使用计量 -> 生命周期 curator -> /learn 生成规范技能 -> 学习日志与重复工作流候选 -> 学习图谱。

## Constraints (r4)
- 零第三方依赖；保持既有 264 测试全绿（旧 compaction 行为在未启用 staged 引擎时兼容）。
- 新能力默认在 FishRuntime 生效；旧 AgentLoop 配置兼容（未配置 context_engine 时走 legacy）。
- 学习永不静默删除用户技能：归档可恢复；promote 仅生成草稿/规范技能，不覆盖已有同名技能（需显式 action）。
- 敏感信息：学习日志只存摘要与元数据，不落密钥；技能文本不得包含自动采集的凭据。

## Acceptance Criteria (r4, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-17 | 上下文引擎 v2（`context.py`）：`staged_compact` 保护头部摘要与预算尾部（保留当前用户请求与 tool_call/result 配对）；先对旧工具输出做确定性裁剪（保留最近若干条），再用结构化摘要提示（Goal/Constraints/Decisions/Files/Commands/Errors/Open Tasks/Verbatim User Requests + 路径锚点 + 已知事实 vs 未验证假设）调用 compaction provider；失败回退确定性 digest；滚动摘要合并旧 summary；拒绝无进展压缩（older 为空 no-op）；输出 tokens_before/tokens_after/pruned/summarized/merged_previous。 |
| AC-18 | 会话投影与循环接线：`compaction` 事件可携带 `tail`（消息 dict 列表）+ 指标；`SessionLog.messages()` 兼容旧事件（无 tail 仍折叠为单条）与新事件（summary + tail）；AgentLoop staged 模式在 turn 内限制最多 N 次压缩（默认 1），触发 `post_compact` hook；`fish context` 输出策略、历史 token、提示分段大小、记忆/技能索引字符数与最近一次压缩指标。 |
| AC-19 | 会话检索与记忆：agent 工具 `session_search`（跨会话 LIKE 搜索命中片段 / 指定 session_id 时读取或过滤该会话事件与消息 / 无参数列出最近会话），返回 JSON；记忆快照仍在会话开始冻结（不被中途写入改变），compaction 提示不丢失既有 memory snapshot。 |
| AC-20 | 技能学习闭环（`learning.py` + runtime + CLI）：使用账本 `.usage.json`（views/created/last_used/created_by/session/version/related_skills/pinned/state）；`skill_view` 记录使用；`skill_manage` 按作者规范校验（名称、描述 ≤60 字符单行句号结尾、无营销词、正文非空）并写 provenance/version；`fish learn <topic> [--from src]` 运行标准 /learn 提示并保存技能；`SkillCurator` 按闲置天数 active→stale→archived（pinned 豁免，移动至 `.archive/` 可恢复，永不删除），生成相似技能合并建议并支持 `fish skills curator`/`merge`/`pin`；`LearningJournal` 记录每轮 turn（工具序列/文件/结果），重复模式生成候选，`fish learning list/show/accept/dismiss/graph` 可接受候选生成草稿技能并输出技能+记忆+关联的学习图谱。 |
| AC-21 | 文档与交付：DESIGN/README/HERMES_STUDY/REVIEW 增补 r4 说明；新增测试覆盖 AC-17..20 且全量测试通过；TDD RED/GREEN 记录、证据刷新并提交。 |


---

# Spec Revision r5 — 上下文边界重建与运行时韧性（P0/P1 借鉴落地）

## Objective (r5)
把 Codex/Claude Code/Cursor/Cline/Aider/OpenHands 的最佳上下文实践落到 fish_harness：窗口解析与有效上限、压缩边界重建提示上下文、手动 /compact 与聚焦指令、防抖动与溢出恢复、可审计 compaction 元数据、大工具输出落盘、持久目标清单、预算化仓库符号地图与桌面 Compact 入口。

## Acceptance Criteria (r5, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-22 | 窗口与触发：`resolve_context_window(config, model)` 支持内置模型窗口目录（精确/最长子串）+ `model_context_windows` 覆盖 + `effective_context_window` 上限；ContextPolicy.from_config 使用该解析并含 `min_reduction`；`context_warning_thresholds` 触发 `context_warning` 事件（每阈值每会话一次）。 |
| AC-23 | 边界重建：`RuntimePromptBuilder` 每次压缩边界重建 prompt（重读项目指令、重扫技能索引、`memory_refresh_on_compact` 刷新记忆快照、`git_status_snapshot` git 状态、`repo_map_tokens` 预算符号地图）；`repomap.build_repo_map` 输出受限结构地图；`GoalStore` + `goal` 工具（set/add/done/show）持久化 `goals/<session>.md` 并在每次渲染注入（压缩后保留）；`fish map` CLI。 |
| AC-24 | 压缩韧性：手动 `fish compact --session --instructions` 与 REPL `/compact [focus]`、desktop `POST /sessions/{id}/compact`；`compact_instructions` 自动并入；thrash guard（`compaction_min_reduction` 收益不足发 `compaction_thrashed` 并停止本 turn 再压）；摘要 provider 异常先半量输入重试一次再回退 digest；provider 语境外溢错误触发强制压缩并重试一次；compaction 事件含 `forgotten_seqs`/`reduction`/`thrashed`，`Message.seq` 投影与 tail 保留。 |
| AC-25 | 大输出落盘：`spill_tool_outputs`+`artifact_threshold_chars`+`artifact_head_chars` 时超阈值成功工具输出写入 `artifacts/<session>/<call>.txt`，返回内容为 head+指针（含路径与字符数），不破坏既有 max_output_chars 截断语义（默认未开启的 ToolPipeline 直接调用保持兼容）。 |
| AC-26 | 交付：新增 `tests/test_r5_context.py` 全绿且既有 296 测试保持通过；README/DESIGN/HERMES_STUDY/REVIEW 更新；T21→T23 TDD 记录、证据刷新生效；桌面 app 重建（Swift Compact 按钮）并运行。 |


---

# Spec Revision r6 — Desktop 配置体验升级（参考 Hermes Desktop）+ Hermes 提供商/模型目录与配置导入

## Objective (r6)
参考 Hermes Desktop 的 Settings/Models/Providers/Keys/Config 页面体验，重构 fish_harness 桌面端 Models & Providers、Config 等配置页面；并导入 Hermes 支持的 provider/model 目录（models.dev 快照 + HERMES_OVERLAYS）以及用户 Hermes 配置中的 provider/model/api_mode 配置与 API key（写入 fish home .env，不泄露密钥）。

## Acceptance Criteria (r6, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-27 | Hermes 目录导入：`scripts/build_hermes_catalog.py` 从 Hermes models_dev_cache + overlays 生成 gzip 目录；`hermes_catalog.py` 提供 load/search/list providers/models（含 context/output/transport/auth/env/api/doc）；`GET /api/v1/catalog?query=&provider=` 可检索。 |
| AC-28 | Hermes 配置导入：`hermes_import.py` + `fish import-hermes --from DIR --json` + `POST /api/v1/import/hermes` 读取 Hermes config.yaml（含 dict 形式 models、api/transport/default_model/model）与 `.env` 指定键，写入 fish providers、model/provider 映射、fish home/.env（0600），返回不含密钥值的摘要；可幂等重复执行。 |
| AC-29 | Provider/Key 可用性：fish 解析 provider key 时合并 `<home>/.env`；`GET /providers` 附 `key_status`(set/missing/source)、目录元数据；`POST /providers/{name}/key` 写 .env；`POST /providers/{name}/test` 测试 base_url/模型可达（离线安全返回 ok/error）；`POST/PUT providers` 支持编辑（含 api_mode/models 列表或 dict）。 |
| AC-30 | Config Schema：`GET /config/schema` 返回分组 schema（group/key/label/description/type/default/value/options）+ raw values + effective（解析后的 context_window 等）；原 `GET /config` 仍返回原始 dict（兼容既有测试/客户端）。 |
| AC-31 | Desktop UI（SwiftUI）：Models & Providers 页重做（当前模型选择+Dashboard 卡片；Providers 列表带 key 状态/transport/base_url/default_model/模型数；Edit/Test/Remove/Add；Key 保存 SecureField；Import from Hermes 按钮；Hermes 目录搜索浏览/一键填充）；Config 页重做为分类+搜索+类型化表单（Toggle/TextField/Number/Picker/Textarea + 每项重置 + Raw 高级编辑）；Profiles/Gateway 保持可用并补 key 状态等必要信息；桌面构建通过。 |
| AC-32 | 交付：新增 tests/test_r6_desktop_config.py 全绿且既有 315 测试保持通过；文档（README/DESIGN/HERMES_STUDY/REVIEW）更新；TDD 记录/证据/提交；重建并启动桌面 app；真实执行 `fish import-hermes` 将用户 Hermes providers/model/keys 导入本机 ~/.fish_harness。 |


---

# Spec Revision r7 — 模型列表完整导入、模型切换与模型编辑/删除

## Background
r6 导入仅复制 Hermes config.yaml 中每个 provider 显式声明的 models（部分 provider 只声明 1 个），Hermes 实际可选模型还来自 models.dev 目录与 provider /models；桌面端缺少按 provider 浏览/切换模型、补录缺失模型、编辑/删除模型的能力。

## Acceptance Criteria (r7, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-33 | 导入合并目录：`import_hermes` 对目录中存在的 provider 合并其全部目录模型（如 deepseek 4、zai 21）与已声明模型，去重排序，保留 default_model；summary 报告 models_imported 数量；未知 provider 保留声明模型并可由 `/models` 同步补齐。 |
| AC-34 | 模型同步：`models.fetch_provider_models` + `POST /api/v1/providers/{name}/sync-models` 调用 provider `GET {base_url}/models` 合并新模型并返回 added/models；离线失败返回 ok:false 不改配置。 |
| AC-35 | 模型 CRUD：`POST /providers/{name}/models` 添加缺失模型；`PUT /providers/{name}/models/{model}` 重命名并可写 `model_context_windows[model]` 覆盖上下文窗口（`resolve_context_window` 生效），同步 default_model/active?（default_model 跟随重命名）；`DELETE /providers/{name}/models/{model}` 删除并回落 default_model；`POST /models/set` 支持 `add_if_missing`（默认 true）将缺失模型补入 provider 列表；`GET /models` 的 `models_by_provider` 带 name/context/output/reasoning/source/configured 元数据。 |
| AC-36 | Desktop Models & Providers 页：Provider 可展开管理模型（逐模型 Use/Edit/Delete + Add model + Sync from /models）；Active model 卡片提供 Provider 选择器 + 模型下拉/搜索选择 + 自定义缺失模型输入（Set & add）；catalog 卡片对已配置 provider 支持 "Add model"/"Add all catalog models"/"Use model"（自动补入并切换）；provider Edit/Delete 保持可用。 |
| AC-37 | 测试与交付：新增 tests/test_r7_models.py 全绿且 326 既有测试保持通过；文档更新；TDD 记录/证据/提交；重建并启动桌面 app；重跑 `fish import-hermes` 刷新本机 ~/.fish_harness 模型列表并可验证同步结果。 |


---

# Spec Revision r8 — Desktop Chat 会话级模型与推理强度选择（Hermes Desktop 风格）

## Acceptance Criteria (r8, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-38 | 会话设置持久化：会话 JSONL 记录 `session_settings` 事件（model/provider/reasoning_effort），`SessionLog.settings()` 合并最新设置；ConversationIndex 镜像 `reasoning_effort`（旧库自动加列），`create(reasoning_effort=)`、`update_settings`（校验枚举）、fork 复制、重新 sync 保留设置。 |
| AC-39 | 会话设置 API 与请求生效：`POST /sessions/{id}/settings`（校验 effort/provider/model，404/400）；`POST /chat`、`POST /sessions/{id}/chat` 接受并持久化覆盖；`GET /sessions/{id}` 返回 reasoning_effort；`POST /sessions/{id}/compact` 使用会话 model/provider；全局 config 不被改写；OpenAI 兼容请求在有 reasoning_effort 时 payload 携带 `reasoning_effort` 且 model 使用会话模型。 |
| AC-40 | Desktop Chat 头部：Model 菜单（按 provider 分组列出模型+ctx，当前 ✓，Reset to global default）与 Reasoning 菜单（Default/none/minimal/low/medium/high/xhigh，当前 ✓）；选择立即更新当前会话（无会话时作用于下一条消息），openSession 加载会话设置，newChat 重置全局默认；桌面构建通过。 |
| AC-41 | 交付：tests/test_r8_chat_model.py 全绿且既有 333 测试通过（338 总计）；文档更新；TDD/证据/提交；重建并启动桌面 app，AX 验证 Chat 头部出现 Model/Reasoning 控件。 |


---

# Spec Revision r9 — Desktop 中文界面本地化

## Acceptance Criteria (r9, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-42 | Sidebar/CommandMenu/所有页面标题与控件（按钮、标签、占位符、GroupBox、Picker、Toggle、菜单、alert、help、徽标、toast、客户端错误）均为中文；技术标识（api_mode/base_url/key_env/URL/MCP/模型 ID/cron 表达式）保留。 |
| AC-43 | Config schema（GET /config/schema）五组 28 项 title/description/label 全部中文；Info.plist 声明 CFBundleDevelopmentRegion=zh_CN 与 zh_CN 本地化。 |
| AC-44 | 回归测试 tests/test_r9_localization.py 覆盖中文侧栏/页面/旧英文短语禁用/schema CJK/技术 token 保留；总计 343 测试全通过；文档、TDD、证据、提交；重建并启动桌面 app，AX 实测中文界面。 |


---

# Spec Revision r10 — 参考 Hermes Desktop 前端的桌面壳与对话体验

## Background
实际打开并操作 Hermes Desktop 应用（Electron, zh-CN）观察其渲染结构：左侧窄边栏（品牌 Hermes Agent + 搜索 + 对话/智能体/连接/资源库/例行任务/收件箱 + 底部设置）；对话区顶部会话标签、底部卡片式 composer（附件、输入框、模型 chip 弹出模型选择器：搜索模型/提供商筛选/按提供商分组的模型列表与推理标记、听写、更多、发送）；右侧 Overview 面板（项目、Routine、项目文件）；底部状态栏（工作区/系统资源/审批/版本）。设置首页为全页分组卡片（账户与数据/模型/外观与提醒/你的计算机/帮助与高级，含搜索设置与横幅）。

## Acceptance Criteria (r10, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-45 | 桌面壳重构为 Hermes 风格：SidebarView 品牌头+搜索+主导航（对话/智能体/连接/资源库/例行任务/收件箱）+对话分区（新建对话、工作区选择、最近会话）+底部设置与后端状态；全局底部状态栏（工作区/审批/模型/版本/设置）；新增 AppSection.settings 与 SettingsHomeView 全页分组卡片（搜索设置、横幅、返回设置）。 |
| AC-46 | 对话页重构：顶部会话与工作区/智能体/压缩/右侧栏工具条；空状态 hero 与建议提示词；消息区居中最大宽度；卡片式 composer（附件选择、multiline 输入、模型 chip、推理 chip、更多菜单、圆形发送）；ModelPickerPopover（搜索模型、所有提供商筛选、按提供商分组模型+推理标记+当前✓、自定义模型输入）；推理强度菜单；右侧 Overview 面板可隐藏。 |
| AC-47 | 保持既有功能（压缩、会话设置持久化、模型/推理切换、工作区/智能体、新建/打开会话）与中文界面（无旧英文 UI 短语）；新增 tests/test_r10_shell.py 与全量测试通过；文档/TDD/证据/提交；重建并启动桌面 app，AX 实测新壳/设置首页/模型选择器。 |

---

# Spec Revision r11 — 桌面端字体大小对齐 Hermes Desktop

## Background
用户反馈 fish 桌面端字体偏小。核对 Hermes Desktop 前端设计令牌 `src/app/redesign/tokens/type.css`：UI/正文/设置行标签 14px（0.875rem）、设置描述 14px、meta/caption/chip 12px（0.75rem）、composer 输入 15px（0.9375rem）、compact 13px、section 标题 14px semibold、页面标题 display-xl 40px（fish 采用 30px 以适配窗口宽度）。fish 旧实现大量使用 macOS `.caption`/`.caption2`（约 10pt）与 13pt 显式字号。

## Acceptance Criteria (r11, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-48 | 集中定义 FishFont 排版尺度：body/ui 14、meta 12、metaBold 12 semibold、composer 15、compact 13、section 14 semibold、display 30、mono 12；全部 desktop Swift 视图移除 `.caption/.caption2/.callout/.headline/.title2/.title3` 与 9/10pt 文本字号，改用 FishFont 或对应显式字号。 |
| AC-49 | 关键阅读面达到 Hermes 同级：侧栏导航/设置行/描述 14、会话列表标题 14 与时间 12、composer 输入 15、模型/推理 chip 13、消息气泡 14、设置/页面标题 30、分组标题 14 semibold、品牌标题 20、状态栏与 meta 12。 |
| AC-50 | 新增 tests/test_r11_typography.py 覆盖 token 定义与关键视图字号；全量测试通过；文档/TDD/证据/提交；重建并启动桌面 app，AX 实测窗口正常渲染新字号。 |

---

# Spec Revision r12 — Hermes Desktop 逐页面功能对齐与 composer “+” 附件菜单

## Background
用户指出 Hermes 桌面端 composer 的 “+” 按钮可添加文件和照片、链接地址、文件夹；fish 仅有回形针路径插入。并要求严格打开 Hermes Desktop 逐页面、逐功能复刻到 Fish 桌面端。实际打开 Hermes Desktop（zh-CN）并用 AX 逐页读取：
- 侧栏主导航：对话、智能体、连接、Hermes Market、资源库、例行任务、收件箱；底部设置。
- 智能体：页头说明 + 搜索 + 添加分区/从文件导入智能体…/创建智能体；卡列表（名称 + 此设备）；AI 账户与密钥说明 + Open in Settings。
- 连接：已连接应用 + 推荐应用分类卡（Google/工程/工作与效率/设计与内容/财务/客户与增长/模型提供商）。
- Hermes Market：插件/技能 两个 tab（带计数）、搜索插件、更新筛选、筛选条件/排序、从 Git 安装、配置下拉、plugin 卡（描述/来源/版本/开关）。
- 资源库：全部/图片/文件/链接；图片卡（文件名/来源对话/时间）+ 文件表（名称/路径/对话/时间）。
- 例行任务：页头说明 + 新建例行任务；已计划/已暂停/已结束分组卡（名称、周期、状态、来源）。
- 收件箱：cron 运行结果收件列表 + 刷新 + 搜索/空状态。
- 设置首页：分组卡片 + 搜索设置 + 横幅。
Hermes composer “+” 菜单（源码 i18n `portal-composer-copy.ts` + `portal-composer.test.tsx`）：简单模式 “文件和照片”“链接” + 粘贴提示；高级模式增加 “文件夹”；选择照片为 image 附件、其他文件为 `@file:` 引用；链接对话框插入 URL。

## Acceptance Criteria (r12, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-51 | fish composer 的 “+” 按钮（替换回形针）打开菜单：文件和照片…（NSOpenPanel 多选，图片按 image、其他按 file 加入附件）、链接…（sheet 输入 URL 校验 http/https）、文件夹…（NSOpenPanel 目录多选）；附件以可移除 chip 显示在输入框上方；发送时把 `@image:`/`@file:`/`@folder:`/`@link:` 引用与正文一起发送并清空附件；新对话清空附件。 |
| AC-52 | 侧栏主导航对齐 Hermes：对话/智能体/连接/Hermes 市场/资源库/例行任务/收件箱；新增 ConnectionsView（已连接 MCP/模型提供商 + 推荐连接 + 管理的入口）、MarketView（插件/技能 tab + 搜索 + 从 Git 安装 + 启用开关 + 技能安装/更新/卸载）、LibraryView（全部/图片/文件/链接 tab + 搜索 + 图片卡/文件表 + 在访达中显示）、InboxView（例行任务结果收件 + 刷新 + 未读错误徽标 + 打开例行任务）。新增后端 `/api/v1/library`（工作区图片/文件扫描 + 会话日志链接提取）与 `/api/v1/inbox`（Cron 运行结果）。 |
| AC-53 | AgentsView 对齐 Hermes 智能体页：页头说明“此设备和已连接机器上的所有智能体。打开一个即可查看和修改其设置。”、搜索智能体、创建智能体、从文件导入智能体…（读取 .md/.json 人设并创建）、条目显示 “此设备”、AI 账户与密钥卡（打开模型与提供商设置）；CronView 页头改为 例行任务 + Hermes 说明并按 已计划/已暂停/已结束 分组展示。 |
| AC-54 | 新增 tests/test_r12_hermes_parity.py 覆盖 composer 附件/链接/文件夹、导航与新页面、library/inbox API、智能体/例行任务页对齐、构建脚本含 HermesPages.swift；全量测试通过；文档、TDD、证据、提交；重建并启动桌面 app，AX 实测新导航、资源库/收件箱/连接/Hermes 市场页面、+ 菜单及附件 chip。 |

---

# Spec Revision r13 — “技能与插件”页面与 Git 安装技能/插件

## Background
用户要求把桌面端“Hermes 市场”更名为“技能与插件”（当前 Harness 没有市场概念）；页面应列出当前已安装的插件和技能，并支持从 Git 安装技能等。

## Acceptance Criteria (r13, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-55 | 所有桌面 Swift 源码不再出现“Hermes 市场”：AppSection.market 标题、侧栏、设置首页行与页面标题统一为“技能与插件”；页面无插件/技能 tab 切换，改为同时展示“已安装技能”与“已安装插件”两个分区（计数、搜索过滤、空状态提示）。 |
| AC-56 | 安装区支持安装类型（技能/插件）+ Git 仓库地址输入 + 从 Git 安装技能 / 从 Git 安装插件按钮，并提供从文件夹/zip 安装技能与插件；技能卡显示版本/来源/路径 + 更新/卸载；插件卡显示启用开关/路径 + 移除。 |
| AC-57 | 后端 git 源支持：新增 git_source.py（is_git_source 与 clone_git_source 浅克隆 --depth 1、#ref、移除 .git、超时错误摘要）；SkillHub._fetch 与 PluginManager.install 使用 git 克隆；技能 update 可从原 Git 源重新克隆；桌面 API /skills/install、/plugins/install 接受 git 地址。 |
| AC-58 | 新增 tests/test_r13_skills_plugins.py；更新 r12 测试；全量 372 测试通过；文档、TDD、证据、提交；重建并启动桌面 app，AX 实测“技能与插件”页面与安装控件。 |

---

# Spec Revision r14 — 会话上下文管理与会话恢复验证/测试

## Background
用户要求验证和测试会话上下文管理能力（自动/手动压缩、摘要+尾部投影、上下文报告、溢出恢复/抖动保护、持久化）与会话恢复能力（进程重启后恢复会话历史/设置、AppServer thread/resume、压缩后 resume、fork、崩溃/截断 JSONL 恢复）。验证中发现 `SessionStore.open` 遇到截断或损坏的 JSONL 行会抛 JSONDecodeError，导致会话永久不可读、ConversationIndex 跳过该会话；已修复为保留 `.jsonl.corrupt` 备份并原子重写有效前缀。

## Acceptance Criteria (r14, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-59 | 崩溃恢复：SessionStore.open 容忍截断尾部与损坏行，保留 `.jsonl.corrupt` 备份并原子重写有效事件；全损坏文件不重写；恢复后可继续 append（seq 单调）且 ConversationIndex 能索引恢复后的会话。 |
| AC-60 | 上下文管理端到端：自动压缩触发一次并持久化 compaction 事件（summary+tail+forgotten_seqs，tokens_after < tokens_before）；进程重启后新线程从磁盘恢复 summary 与 tail，模型输入含 summary、当前任务与后续请求；手动 `/sessions/{id}/compact` 后 `/context` 报告含 policy/last_compaction/tokens/ratio；重启后会话设置（model/provider/reasoning_effort）保留且可继续 chat；fork 复制 compaction 历史与设置。 |
| AC-61 | 会话恢复端到端：截断 JSONL 恢复后在新线程继续执行并持久化回复；未完成 turn（仅 user_message）重启后可继续；AppServer thread/resume 在新 runtime 恢复会话并完成第二轮；新增 tests/test_r14_context_recovery.py（6）并通过；全量 378 测试通过；文档/TDD/证据/提交。 |

---

# Spec Revision r15 — 长上下文触发 Cursor 类上下文处理机制验证

## Background
测试长上下文/大工具输出是否触发 Fish 中映射的 Cursor 类机制：大输出落盘 artifact+指针、长上下文压缩时旧工具输出裁剪并保留 artifact 路径可回查、滚动摘要引用历史文件、repo map 符号签名上下文并在压缩边界重建。验证发现旧工具输出的裁剪桩会丢掉 `[output saved to ...]` artifact 路径，且 `collect_paths` 不识别绝对路径，导致确定性摘要无法引用 artifact 文件；已修复。

## Acceptance Criteria (r15, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-62 | 大工具输出（> artifact_threshold_chars=1000）落盘到 artifacts/<call>.txt，模型可见内容为 head + `[output saved to …; use read_file to inspect]` 指针；小输出保持 inline；通过 `read_file` 读取 artifact 路径可恢复完整内容（含 line 0/line 119）。 |
| AC-63 | 长上下文触发 staged 自动压缩：compaction 事件 engine=staged、tokens_after < tokens_before、pruned_tool_results > 0、forgotten_seqs 非空、tail 保留当前请求；摘要 prompt 中旧工具输出变为 `[pruned read_file output …; saved: <artifact path>; head: …]`，包含 artifact 绝对路径与 big.log；summary provider 失败时确定性 fallback 摘要也包含 artifact 绝对路径；压缩后模型请求与恢复会话投影（[compaction summary] + tail）包含该路径；原 JSONL 仍保留 pointer 事件。 |
| AC-64 | repo_map（# Repository map，mod.py/alpha）出现在系统 prompt；压缩边界重建后包含磁盘新增的 gamma 符号；新增 tests/test_r15_cursor_long_context.py（3）全过；全量 381 测试通过；文档/TDD/证据/提交。 |

---

# Spec Revision r16 — 智能体分区（Hermes Agents 目录）与 Hermes 风格创建智能体

## Background
用户指出桌面端智能体菜单缺少 Hermes 桌面端的“分区”概念，并要求完全参考 Hermes 桌面端创建智能体的实现方式。已参考 Hermes `app/agent-settings/directory.tsx`、`plugins/hermes-bots/create-dialog.tsx`、`user-sections.ts`、`user-sections-ui.tsx`、zh i18n 文案。

## Acceptance Criteria (r16, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-65 | 后端 AgentStore 支持用户分区：`sections.json`（id/name 有序、原子写）、创建/重命名/上移下移/删除；成员关系存于 agent.spec.section_id；删除分区成员回未分类（moved 计数）；分区名非空且 ≤40；保留名称 hermes/test/tmp/root/sudo 创建被拒；AgentSpec 新增 display_name/section_id/avatar_color/mcp_servers/plugins；PUT null 可清空可选字段；桌面 API `/agents/sections` GET/POST、`/agents/sections/{id}` PUT/DELETE、`/agents/sections/{id}/move` POST、`/agents/{name}/section` POST；Capability 过滤：mcp_servers 过滤 mcp__<server>__ 工具、plugins 过滤未选插件工具。 |
| AC-66 | 桌面端智能体页面重构为 Hermes Agents 目录：标题/操作 `添加分区`、`从文件导入智能体…`、`创建智能体`；`你的智能体` 计数 + 搜索（≥9 显示）；分区按存储顺序渲染且最后为 `未分类`，空分区保留（搜索时隐藏空分区），可折叠，分区头部菜单 重命名…/上移/下移/删除（双击重命名），卡片显示头像/显示名称/`默认 · 此设备` 或 `此设备`，卡片菜单 编辑…/设为当前/移动到分区（分区列表/新建分区…/移出分区）/删除；`所有智能体` + `AI 账户与密钥` 卡片 + `在设置中打开`；分区对话框 添加分区/新建分区/重命名分区 文案与校验；AppModel 加载 agentSections/activeAgentName；APIClient 新增对应端点。 |
| AC-67 | 创建/编辑智能体弹层完全对齐 Hermes 流程：标题/描述、头像预览 + 自动/色板、`名称`（placeholder inbox-triage + `@标识由此生成，例如 inbox-triage。`、slugify 支持非 ASCII→u<hex>、48 字符上限、保留/重名校验提示）、`显示名称`（可选，聊天中代替名称）、`描述`（placeholder 这个机器人应该帮你做什么？）、`高级` 折叠；常规页：从配置档案克隆/新配置档案（内置技能）、模型/提供商（继承启动时的配置档案）、权限/工作区、SOUL.md、共享密钥说明、创建空配置（跳过内置技能）、禁用的工具；能力页：技能/工具/MCP/插件子标签 + 筛选 + 复选清单（已安装技能/工具集/MCP 服务器/插件），提示文案对齐；底部 取消 + 创建智能体/保存（busy 文案 正在创建…）；错误框；创建/编辑调用对应 API 并刷新；新增 tests/test_r16_agent_sections_create.py（7）全过；全量 388 测试通过；桌面重建 + AX 实测分区渲染（客户/爱丽丝、开发/鲍勃、未分类/卡罗尔）与创建/分区弹层；文档/TDD/证据/提交。 |

---

# Spec Revision r17 — Hermes 桌面端连接功能（应用连接 + 消息平台连接）

## Background
用户指出当前 Harness 连接菜单只支持 MCP，要求参考 Hermes 桌面端“连接”菜单复刻应用与消息平台连接。已参考 Hermes `app/capabilities/connectors/redesign/*`（目录/分类/文案/状态/sheet）、`taxonomy.ts`、`connections-copy-intl.ts`、`app/messaging/*`（平台列表/设置/配对）、平台插件 env 定义与 zh 文案。

## Acceptance Criteria (r17, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-68 | 应用连接后端：内置 Hermes 分类目录（9 类 106 应用：Google/工作与效率/设计与内容/财务/客户与增长/数据与分析/工程/旅行与健身/参考，含 aliases/no_sign_in/中文描述/凭据标签）；`ConnectionStore` 本地账户（多账户、默认别名唯一化，如 Gmail / Gmail 2）、token 凭据写入 `connections/app_credentials.json`（0600）且 API 永不回显；连接/重命名/断开/持久化；无登录应用（如 AWS Knowledge）免凭据添加；未知应用 404、缺令牌 400。 |
| AC-69 | 消息平台后端：11 个平台目录（Telegram/Discord/Slack/Matrix/Signal/Mattermost/WhatsApp/BlueBubbles/Email/SMS/Webhook），字段含 key/label/help/required/advanced/secret；配置存 `connections/messaging_credentials.json`（0600）与 `connections/messaging.json`；状态 not_configured/disabled/connected 随必填字段与 enabled 转换；敏感字段永不回显、非敏感字段可回显；clear_env 清除；PairingStore 扩展 request_id/user_name/approve_user/list_approved，支持待批准列表、批准、撤销；保存/启用/清除/配对 API 可用。 |
| AC-70 | 桌面端 Connections 复刻 Hermes：页头 `连接 / Fish 可以为你使用的应用和工具。`、`添加 MCP 服务器`、`模型与提供商`；`应用 / 消息平台` 双 tab；Apps 目录含搜索 `搜索连接`、类别/状态筛选、`已连接`（应用账户 + MCP + 模型提供商）、`推荐连接`、分类分区（预览数、`查看全部 N 个`、详情返回、`已在上方列出`、空状态 `没有匹配的连接`/`清除全部`）、应用行 CTA 连接/管理/添加、应用连接 sheet（账户列表、连接/添加、token 隐藏输入、`+ 添加其他账户`、重命名、断开确认 `断开 X？`/`在你重新连接之前…`）；Messaging tab 含搜索 `搜索消息平台…`、状态筛选、`已设置`/`未设置` 分区、状态徽章（已连接/需要设置/已禁用）与等待配对徽章、平台 sheet（描述/指引/`获取你的凭据`/`启用 X`/必填/可选/高级字段/已保存/清除/配对请求批准/已批准用户撤销/保存）；新增 tests/test_r17_connections_apps_messaging.py（8）全过；全量 396 通过；桌面重建 + AX 实测；文档/TDD/证据/提交。 |

---

# Spec Revision r18 — 微信（Weixin）连接：扫码登录 + iLink 文本收发

## Background
用户最需要连接微信。Hermes 通过腾讯 iLink Bot API 提供 personal Weixin（官方 weixin 插件）：`get_bot_qrcode`/`get_qrcode_status` 扫码登录，`getupdates` 长轮询入站，`sendmessage` 回复并回显 context_token。已参考 Hermes weixin 插件 README/adapter 协议、环境变量与官方 iLink 端点。

## Acceptance Criteria (r18, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-71 | 消息平台新增 `weixin`（微信（Weixin），排第一）与 `wecom`（企业微信（WeCom））：weixin 字段 WEIXIN_ACCOUNT_ID/WEIXIN_TOKEN（必填，token secret）/WEIXIN_BASE_URL/WEIXIN_DM_POLICY/WEIXIN_ALLOWED_USERS/WEIXIN_HOME_CHANNEL/WEIXIN_ALLOW_ALL_USERS/WEIXIN_GROUP_POLICY；wecom 字段 WECOM_BOT_ID/WECOM_SECRET（必填 secret）/WECOM_ALLOWED_USERS/WebSocket/回调高级字段；凭据 0600、不回显。`weixin.py` 实现 iLink QR start/status（wait/scanned/scaned_but_redirect/expired/confirmed，含 token 保存）与 WeixinAdapter（poll getupdates + sync buf 0600 + context_token 0600；send sendmessage 回显 context_token；空文本/错误 ret 返回失败）；`MessagingStore.start_weixin_qr`/`poll_weixin_qr` 确认后自动保存 WEIXIN_* 并启用、写 `home/weixin/accounts/<id>.json`（0600）。API `POST /connections/messaging/weixin/qr/start|status`（status 不回显 token）。 |
| AC-72 | 桌面端微信平台 sheet 新增 `微信扫码登录` 区：`获取二维码`/`刷新二维码`、CoreImage `QRCodeView` 渲染二维码、显示 liteapp URL 与 `在浏览器中打开二维码`、状态文案 `等待微信扫码…`/`已扫码，请在微信中确认…`/`二维码已过期，请刷新`/`已连接微信`；轮询 1.2s，确认后更新平台状态/刷新面板/提示；关闭 sheet 取消轮询。新增 tests/test_r18_wechat_connection.py（5：平台字段、QR 流程与 0600 凭据、适配器 poll/send/context token、API QR/掩码、UI/CoreImage 构建）；全量 401 通过；真实 iLink `get_bot_qrcode` 实测可获取二维码且 App 显示等待扫码；TDD/证据/文档/提交。 |

---

# Spec Revision r19 — Hermes 对话菜单复刻（会话侧栏 + 会话操作菜单）

## Background
用户要求复刻 Hermes 桌面端“对话”菜单功能。已参考 Hermes `app/chat/sidebar/session-actions-menu.tsx`、`session-row.tsx`、`portal-list`/`zh.ts` sidebar copy：会话行 kebab/右键菜单（终端打开、重命名…、置顶、未读、外观、复制 ID、分支、导出、移动到项目、归档/取消归档、删除确认），会话侧栏搜索/筛选/已置顶/已归档/空态/未读点/颜色条/时间年龄。

## Acceptance Criteria (r19, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-73 | 会话索引扩展：conversations 表新增 `unread`、`color` 列（迁移兼容旧库）；`_row` 输出 unread/color；`_index_session` 重建保留 unread/color/workspace；新增 `set_unread`、`set_color`、`set_workspace`、`export_markdown`（标题/会话 ID/模型/时间 + 用户/助手消息 + 压缩摘要，文件名 .md，无标题为 无标题会话）。API：`POST /sessions/{id}/unread|color|workspace`（color 仅 red/orange/yellow/green/blue/purple/pink/gray，null/空清空；workspace null 清空）、`GET /sessions/{id}/export`、`POST /sessions/{id}/rename` 允许空标题清除（缺少 title 仍 400）。 |
| AC-74 | 桌面端 Chat 复刻 Hermes 对话菜单：ChatView 新增可折叠会话侧栏（显示/隐藏会话列表）含 `搜索会话…`、筛选菜单（全部/已置顶/未读/已归档）、`新建对话`、刷新；分区 `已置顶`/`会话`/`未读`/`已归档会话`；空态 `暂无会话`/`没有会话匹配“…”`/`没有会话符合这些筛选条件`/全部置顶提示；行显示颜色条、置顶图钉、未读点、标题或 `无标题会话`、时间年龄（刚刚/N分/N时/N天）、agent 标签；行 kebab 菜单与右键 contextMenu 共用 Hermes 顺序：`在终端中打开`、`重命名…`、`置顶/取消置顶`、`标记为未读/已读`、`外观`（无颜色 + 8 色）、`复制 ID`、`分支`、`导出`、`移动到工作区`（当前目录（无工作区）+ workspaces）、`归档/取消归档`、`删除`；顶部标题菜单旁新增当前会话 `会话操作` 菜单；重命名 alert `重命名会话` / placeholder `无标题会话` / `留空则清除。`；删除确认 `删除会话？` / `这将永久删除“X”，且无法撤销。`；打开会话自动标记已读；导出用 NSSavePanel 保存 markdown；终端打开在会话 cwd 启动 Terminal；AppModel 加载 archivedSessions；Models/APIClient 增加字段与方法；新增 tests/test_r19_chat_menu.py（4）全过；全量 405 通过；桌面重建 + AX 实测会话侧栏 12 条会话；文档/TDD/证据/提交。 |

---

# Spec Revision r20 — 移除对话页左侧常驻历史列表

## Background
用户反馈左侧菜单栏下一直显示对话历史列表影响美观，要求移除。r19 的会话操作菜单保留在顶部标题/会话操作入口。

## Acceptance Criteria (r20, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-75 | `ChatView` 不再渲染 `ChatSessionSidebar` 与左侧会话历史列表；移除 `显示/隐藏会话列表` 开关与 `sidebar.left` 按钮；保留顶部标题下拉（最近会话）与当前会话 `会话操作` 菜单（重命名/删除弹窗仍可用）；删除 `ChatSessionSidebar`/`SessionSidebarRow` 组件与 `showSidebar` 状态；r19 菜单其余功能与后端 API/索引不变；更新 r19 UI 测试并新增 tests/test_r20_remove_chat_sidebar.py（2）全过；全量 406 通过；桌面重建 + AX 实测对话页无历史列表；文档/证据/提交。 |

---

# Spec Revision r21 — 回滚 r20 + 移除全局左侧导航栏下的“对话”历史列表

## Background
用户澄清：r20 误解了需求。应保留 ChatView 左侧常驻会话历史（r19 复刻），回滚 r20 的移除；真正要移除的是**全局左侧导航栏（对话/智能体/连接等）下方**一直显示的“对话”分组：新建对话 +、“当前目录”工作区选择器与最近会话列表（SidebarView 中的 `visibleSessions` 区块）。

## Acceptance Criteria (r21, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-76 | 回滚 r20：恢复 `ChatView` 内嵌的 `ChatSessionSidebar`、显示/隐藏会话列表开关与 `ChatSessionSidebar`/`SessionSidebarRow` 组件、r19 UI 测试与文档；全局 `SidebarView` 移除“对话”分组（Divider、`Text("对话")` 头、新建对话 +、`chatWorkspace` 工作区选择器、`ForEach(visibleSessions)` 会话列表）及 `visibleSessions` 辅助计算；保留全局导航项（对话/智能体/连接/…）、搜索、设置与后端状态底部；新增 tests/test_r21_remove_global_sidebar_history.py（2）全过；全量 407 通过；桌面重建 + AX 实测全局左侧栏仅导航/设置/状态，对话页保留会话侧栏；文档/证据/提交。 |

---

# Spec Revision r22 — 右侧工作区面板 + ⌘K 命令面板 + Composer 斜杠/@/拖拽

## Background
按上一轮 Hermes Desktop 差异建议的 P0 路线实现 r22：右侧面板从仅概览扩展为 概览/文件/变更；新增 ⌘K 命令面板（页面/会话/设置深链/动作）；Composer 支持 `/` 斜杠命令、`@` 工作区文件引用与拖拽文件/文件夹。

## Acceptance Criteria (r22, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-77 | 后端 workspace API：`GET /api/v1/workspace/files?path=`（目录列表，目录优先、忽略隐藏/跳过目录、路径越界 400）；`GET /workspace/file?path=`（文本/二进制/图片 base64，200KB 截断，图片 >2MB too_large，缺失 404）；`GET /workspace/changes`（git status porcelain + numstat，非 git `git:false`）；`GET /workspace/diff?path=`（工作区+暂存 diff，未跟踪文件合成 new file diff，200KB 截断）；非 GET 405。 |
| AC-78 | 右侧面板 `RightOverviewPanel`（宽 320）三 tab `概览`/`文件`/`变更`（help 切换到概览/文件/变更）；文件 tab 目录导航（上一层/刷新/路径）、目录优先列表、文本/图片预览（返回/截断/二进制/过大提示）；变更 tab 状态行、增删行数、diff 查看、非 Git/无变更空态；Models/APIClient/AppModel 新字段与 `selectWorkspaceTab/loadWorkspaceFiles/loadWorkspaceFile/loadWorkspaceChanges/loadWorkspaceDiff`。 |
| AC-79 | ⌘K 命令面板：FishHarnessApp `应用 → 命令面板…` ⌘K；ContentView sheet `CommandPaletteView`；搜索框 placeholder `搜索页面、会话、设置或命令…`、空态 `没有匹配的命令或页面。`、footer `输入搜索 · Enter 执行 · Esc 关闭`；动作（新建对话/压缩当前会话/刷新全部）、页面导航、14 个设置深链（直接 select section）、最近会话；方向键选择/Enter 执行/Esc 关闭。 |
| AC-80 | Composer：输入 `/` 显示 `斜杠命令` 菜单（/new /compact /model /agent /clear，点击或输入完整命令回车执行）；输入 `@` 显示 `引用工作区文件` 列表（过滤工作区根条目，选择插入 `@path `）；拖拽文件/文件夹到 Composer（`.dropDestination(for: URL.self)`，高亮 `松开以添加文件或文件夹`，`addDroppedURLs` 生成附件）；测试 tests/test_r22_workspace_palette_composer.py（5）全过；全量 412 通过；桌面重建 + AX 实测右侧三 tab/文件列表/变更 diff/⌘K；文档/TDD/证据/提交。 |

---

# Spec Revision r23 — 流式对话、工具调用/推理卡片、审批交互与停止生成

## Background
按 P0 路线实现 r23：OpenAI 兼容 provider 真流式 SSE（含 reasoning_content 与 tool_calls 分片）；AgentLoop 在 stream_responses 时发 assistant_delta/reasoning_delta；桌面后台 TurnJobManager 执行异步 turn、捕获 thread/event、支持轮询/中断/引导/审批；桌面端聊天切换为流式任务，渲染工具调用卡片、思考过程、审批卡片与停止按钮。

## Acceptance Criteria (r23, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-81 | `OpenAICompatProvider.complete_stream`：POST `/chat/completions` payload `stream: true`，解析 SSE `data:` 行（content/reasoning_content/tool_calls 分片/usage/[DONE]），回调 on_delta/on_reasoning，返回完整文本与 ToolCall 列表；Mock/Echo 也提供分片 complete_stream；异常且未产生内容时回退同步 `complete`。 |
| AC-82 | AgentLoop 在 `config["stream_responses"]` 且 provider 有 complete_stream 时调用流式并发出 `assistant_delta`/`reasoning_delta` 事件，否则维持原同步调用（默认行为不变，旧测试不受影响）。 |
| AC-83 | 流式任务：新增 `stream_jobs.TurnJobManager`（后台线程 FishRuntime+Thread，运行 cfg.stream_responses=True；捕获 thread/event；审批 handler 发 `approval_request` 阻塞等待 decision；支持 get(since)/decide/interrupt/steer、状态 running/completed/aborted/error/timeout、完成后 ConversationIndex.sync）。API：`POST /sessions/{id}/chat/stream`（空文本 400、未知会话 404）、`GET /runs/{id}?since=`（增量 events、pending_approvals）、`POST /runs/{id}/approvals/{request_id}`、`POST /runs/{id}/interrupt`、`POST /runs/{id}/steer`；未知 job/审批 404、重复审批 404。 |
| AC-84 | 桌面端：Models 增加 ChatToolCall/ChatMessage reasoning/toolCalls/streaming、RunHandle/RunApproval/RunStatusResponse、JSONValue bool/objectValue；APIClient 增加 startSessionChatStream/runStatus/runApproval/interruptRun/steerRun；AppModel sendChat 改流式轮询（创建会话、处理 assistant_delta/reasoning_delta/assistant_message/tool_result/error/turn_aborted、runApprovals、stopChat/decideApproval、openSession 重建工具调用与结果）；MessageBubble 渲染思考过程/ToolCallCard/正在生成；Composer 显示 ApprovalCard（允许/拒绝）并 chatBusy 时显示停止按钮（stop.fill，停止生成）；测试 tests/test_r23_streaming_tools_approval.py（6）全过；全量 418 通过；桌面重建 + 实测；文档/TDD/证据/提交。 |

---

# Spec Revision r23b — 桌面端流式改为 SSE 直连

## Background
用户要求在继续 r24 前把桌面端聊天从 120ms 轮询改为 SSE 直连。后端新增 `/api/v1/runs/{id}/stream` SSE（event: update / event: done / keepalive），桌面端用 URLSession AsyncBytes 直读解析。

## Acceptance Criteria (r23b, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-85 | 后端 SSE：`stream_jobs.TurnJobManager.wait` 基于条件变量等待新事件/状态变化（超时返回 None），`run_signature` 用于变化检测；`desktop_api.run_event_stream(job_id,since)` 生成 SSE 帧（`event: update` 增量 JSON、`event: done` 终止、空闲 `: keepalive`），游标推进后不重复发空 update；webui `GET /api/v1/runs/{id}/stream?since=N` 直接写 `text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`、`Connection: close`，逐帧 flush，未知 job 404；原 JSON polling `/runs/{id}` 保留兼容。 |
| AC-86 | 桌面端：`APIClient.streamRunEvents(jobId,since)` 返回 `AsyncThrowingStream<RunStatusResponse,Error>`，用 `URLSession.bytes(for:)` 逐行解析 SSE（忽略 `:` 心跳与 `event:` 行，按 `data:` 累积并在 event/空行边界 flush；URLSession lines 跳过空行时也能正确帧切分；非 2xx 抛 APIError），流结束/取消清理；`AppModel.sendChat` 改用 `for try await status in client.streamRunEvents(handle.job_id, since: 0)`，处理事件/审批/终止状态，未收到终止状态追加 `流式连接已中断`；源码中无 120ms 轮询 sleep；tests/test_r23_sse_stream.py（3）全过；全量 421 通过；桌面重建 + 临时 echo home AX 实测发送得到 `echo: ...` 无中断提示；文档/TDD/证据/提交。 |

---

# Spec Revision r24 — 持久终端面板 + Composer 排队/steer + 外观与键位设置

## Background
继续 P0/P1 路线：右侧工作区面板新增持久 PTY 终端；Composer 在生成中支持排队引导（/runs/{id}/steer）；新增 外观与键位 设置页（主题、字号缩放、界面模式、命令面板快捷键），全局面板与字体即时生效。

## Acceptance Criteria (r24, material ≤6)

| ID | 可观察结果 |
|---|---|
| AC-87 | 持久终端：`terminals.TerminalManager`（pty.openpty + subprocess start_new_session，/bin/zsh|/bin/bash|/bin/sh 白名单，cwd 限制在工作区内，MAX_SESSIONS=8，200k 缓冲，reader 线程，增量 cursor，write/resize/close/close_all）；API `GET/POST /terminals`、`GET/DELETE /terminals/{id}?since=`、`POST /terminals/{id}/input|resize|close`（未知 404、缺 text/cols/rows/shell/cwd 越界 400、已退出写入 400）；右侧面板新增 `终端` tab（帮助 切换到终端；启动/重启/清空/关闭/发送中断 Ctrl-C、输出等宽可选中、`输入命令…` + 发送终端输入、250ms 轮询增量输出）；运行时实测 `echo R24_TERM_OK` 输出可见并可关闭。 |
| AC-88 | Composer 排队/steer：生成中 Enter 或 `排队发送` 调用 AppModel.steerChat → APIClient.steerRun → `POST /runs/{id}/steer`，本地追加用户消息并提示 `已排队，将在下一步生效`；Composer 显示 `生成中，输入内容将排队引导下一步`；停止按钮保留。 |
| AC-89 | 外观与键位：`AppearanceStore`（UserDefaults 持久化 fish.appearance.theme/fontScale/interfaceMode/commandPaletteKey；theme system/light/dark → colorScheme；fontScale 0.85-1.25；interfaceMode standard/simple 隐藏设置说明；commandPaletteKey k/p；resetDefaults）；FishFont 所有 token 按 fontScale 动态缩放；新增 `AppearanceSettingsView` 设置页（主题/界面字号/界面模式/键盘快捷键/恢复默认/KeyBindingRow）；新增 AppSection `.appearance`（外观与键位）并接入设置首页、命令面板与 detailView；FishHarnessApp 注入 AppearanceStore，命令面板 ⌘K/⌘P 动态键，ContentView preferredColorScheme；测试 tests/test_r24_terminal_steer_appearance.py（4）全过；更新 r11/r10/r22 断言；全量 425 通过；桌面重建 + AX 实测终端；文档/TDD/证据/提交。 |

---

# Spec Revision r25 — 例行任务模板/日志详情 + 资源库搜索/预览与路径加固

## Background
Routines 页面增加内置模板（一键填充或直接创建）与完整执行日志详情；资源库后端增加 q 搜索与安全预览（路径限工作区相对、绝对路径/穿越 400），桌面端增加预览 sheet 与匹配计数。

## Acceptance Criteria (r25, material ≤4)

| ID | 可观察结果 |
|---|---|
| AC-90 | 例行任务模板与日志详情：`routines.py` 6 个模板（daily-brief/weekly-review/repo-health/dependency-watch/disk-cleanup/inbox-digest，含 id/name/description/category/icon/schedule/mode/prompt/tags）；`GET /api/v1/cron/templates` 返回 `{templates:[...]}`；`POST /api/v1/cron/from-template`（缺 template_id 400、未知模板 404、非法 schedule 400、成功 201 创建 scheduled 任务并继承 prompt/调度/deliver/workdir）；`Scheduler.logs` 增加 duration_ms，新增 `Scheduler.log(job_id, execution_id)`；`GET /api/v1/cron/{id}/logs/{execution_id}` 返回完整日志（未知 job/execution 404）；CronView 新增 从模板开始 卡片（使用模板填充、立即创建调用 API）、日志 查看完整输出/收起输出/执行详情/耗时/退出码/错误。 |
| AC-91 | 资源库后端：`_library` path 仅允许工作区内相对目录（绝对路径/../越界/非目录 400）；q 大小写不敏感过滤 images/files/links（label/value/dir/sessionTitle/path），返回 query/total；新增 `GET /api/v1/library/preview?path=`（缺失 path 400、目录/缺失 404、越界/绝对路径 400；文本/markdown 200k 截断、图片 base64≤2MB、binary、too_large）。 |
| AC-92 | 资源库桌面端：`LibraryPreview` 模型与 APIClient.libraryPreview；LibraryView 预览按钮（预览图片/预览文件）、LibraryPreviewSheet（关闭、图片/文本/二进制/过大/截断提示）、匹配 N 项计数、sheet 绑定；Models/APIClient/AppModel/CronView 接线；tests/test_r25_routines_library.py（4）全过；全量 429 通过；桌面重建；文档/TDD/证据/提交。 |

---

# Spec Revision r26 — MCP 工具集、工具过滤与活动日志

## Background
MCP 页面补齐 Hermes 的工具集视图与最近活动：按服务器发现全部工具并标注是否被 include/exclude 过滤，可编辑保存过滤规则；MCP 服务器添加/移除/启停/测试/工具发现/工具调用写入脱敏 JSONL 日志并在 UI 展示。

## Acceptance Criteria (r26, material ≤4)

| ID | 可观察结果 |
|---|---|
| AC-93 | 工具集与过滤：`McpManager` 接受 `log_store`；`list_servers` 返回 `tool_filter{include,exclude}`；`server_tools(name)` 返回 `{name,ok,error,tools:[{name,description,allowed,input_schema}],count,allowed,filter}`（禁用/deny/缺失命令返回 ok:false；未知服务器 API 404）；API `GET /api/v1/mcp/{name}/tools`、`POST /api/v1/mcp/{name}/tools` 保存 include(null/数组)/exclude(数组)（非法 400）；`POST /api/v1/mcp` 支持 tools_include/tools_exclude。 |
| AC-94 | MCP 活动日志：`mcp_logs.McpLogStore`（JSONL、最多 4000 条、append/recent、limit/server 过滤、Bearer 与 api_key/token/secret/password 值脱敏）；`FishRuntime` 把 log_store 交给 McpManager，工具调用成功/失败/审批拒绝记录 `tool_call`（tool/ok/duration_ms/detail/error）；`_mcp` 记录 server_added/removed/enabled/disabled/test/tools_listed/tool_filter_updated；新增 `GET /api/v1/mcp/logs?limit=&server=` 返回 `{logs,count}`。 |
| AC-95 | 桌面端：Models McpToolFilter/McpToolInfo/McpServerTools/McpLogEntry/McpLogsResponse；APIClient mcpLogs/mcpTools/updateMcpTools；AppModel mcpLogs/loadMcpLogs 并在 refreshAll 加载；MCPView 选择服务器、显示工具集列表（允许/已过滤、共 N 个允许 M 个）、include/exclude 编辑与 保存工具过滤、刷新工具集；最近活动列表（成功/失败、中文活动标签、耗时、详情、错误）与 刷新日志；tests/test_r26_mcp_tools_logs.py（3）全过；全量 432 通过；桌面重建；文档/TDD/证据/提交。 |

---

# Spec Revision r27 — 技能详情（SKILL.md/文件预览）与 Git/URL 安装入口

## Background
技能页补齐 Hermes 的 progressive disclosure：可查看已安装/项目技能的元数据、SKILL.md 全文与文件清单，点击查看关联文件（路径越界保护），并支持在 UI 直接输入 Git URL/本地路径安装技能；已安装技能列表合并版本与安装来源。

## Acceptance Criteria (r27, material ≤4)

| ID | 可观察结果 |
|---|---|
| AC-96 | 技能详情后端：`SkillHub.skill_detail(name)` 返回 {name, description, path, root, meta, skill_md(≤200k，truncated), files[{path,size}(≤200、忽略 . 开头与 symlink), source, version, installed_at, content_hash, installed}；非法名字 400，未知技能 404；`SkillHub.skill_file(name, relpath)` 读取关联文件（`SkillLibrary.read_file` 越界/绝对路径 400，缺失 404，>200k 截断）；API `GET /api/v1/skills/{name}`、`GET /api/v1/skills/{name}/file?path=`；`GET /api/v1/skills` 合并 installed lock 的 source=installed/version/install_source。 |
| AC-97 | 技能页桌面端：工具栏新增 `Git URL 或本地路径` 输入 + `安装` 按钮（onSubmit/点击调用 POST /skills/install，帮助文本 `从 Git/URL/路径安装技能`）；已安装技能行新增 `详情` 按钮（help 查看技能详情 name）；`SkillDetailSheet` 显示版本/来源/安装状态/安装时间/路径/文件清单（大小+`查看` 按钮）、SKILL.md 全文、`返回 SKILL.md`、文件截断提示。 |
| AC-98 | Models SkillDetail/SkillFileEntry/SkillFilePreview 与 SkillEntry.install_source；APIClient skillDetail/skillFile（/skills/{name}、/skills/{name}/file?path=）；tests/test_r27_skills_detail.py（2，含本地目录 API 安装、列表元数据、项目技能、file 路径/绝对路径/穿越/缺失守卫、200k 截断）全过；全量 434 通过；桌面重建；文档/TDD/证据/提交。 |

---

# Spec Revision r28 — 多终端分页（多标签持久终端）

## Background
终端面板从单会话改为多标签分页：每个标签独立 PTY 会话与增量 cursor/输出/尺寸，可新建、切换、关闭（面板关闭当前、标签右键关闭指定）、重启当前；所有标签由后台轮询统一刷新，状态点显示存活。

## Acceptance Criteria (r28, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-99 | 后端多会话独立性：`POST /terminals` 可创建多个会话；各会话输入/输出/cursor/尺寸互不影响；`GET /terminals` 列出全部；`DELETE /terminal/{id}` 或 `POST .../close` 仅关闭目标会话且其他会话继续可交互；已关闭会话返回 404。 |
| AC-100 | 桌面状态模型：Models 新增 `TerminalTab{id,title,output,cursor,alive,shell,cwd}`；AppModel 以 `terminalTabs`+`activeTerminalId` 为真源，保留 `terminalId/terminalOutput/terminalCursor/terminalAlive` 兼容计算属性；`terminalSequence` 生成 `终端 N`；新增 `addTerminal`/`selectTerminalTab`/`closeTerminalTab`/`pollTerminalTabsOnce`/`terminalPollKey`/`activeTerminalTitle/Shell/Cwd`；`startTerminal` 追加标签并激活；`restartTerminal` 原位替换标签 id 并保留标题；关闭标签后选择相邻标签或清空 active。 |
| AC-101 | 终端面板 UI：标签条（横向滚动）显示每个 `终端 N`、存活圆点、选中高亮、`切换到 终端 N` help、右键 `关闭 终端 N`；`新建终端` + 按钮；空态提示可同时打开多个标签；`.task(id: model.terminalPollKey)` 驱动全部标签轮询；顶部状态显示当前标题；保留中断/重启/清空/关闭按钮与输入框；tests/test_r28_terminal_tabs.py（3）全过；全量 437 通过；桌面重建 + AX 实测创建多个标签；文档/TDD/证据/提交。 |

---

# Spec Revision r29 — 终端标签拖拽排序、分屏与重命名

## Background
多终端标签支持拖拽重排、侧向分屏并排查看两个会话（独立输入与输出），以及为标签重命名（顶部铅笔按钮或标签右键菜单，内联重命名条保存/取消）。

## Acceptance Criteria (r29, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-102 | 拖拽排序：`TerminalTab` 新增每标签 `input`；AppModel `moveTerminalTab(draggedId:before:)` 在移除后按 from<target 插入 targetAfter+1、否则 targetAfter；桌面标签条 `.draggable(tab.id)` + `.dropDestination(for: String.self)` 调用 moveTerminalTab，支持拖到任意标签位置（含拖到末尾）。 |
| AC-103 | 分屏：AppModel `terminalSplit`/`splitTerminalId`/`toggleTerminalSplit`/`assignSplitTerminal`；只有 1 个标签时进入分屏显示右侧占位并可在新建终端时保持左 pane、右侧取新会话；≥2 标签自动选另一标签为右 pane；选择已在右 pane 的标签时交换左右；关闭标签时清理/重选分屏目标，剩 <2 标签自动退出分屏；重启当前标签同步更新 splitTerminalId；面板 `分屏/取消分屏` 按钮（help 切换终端分屏）、左右列 `左侧/右侧 · 标题`、`选择左侧终端`/`选择右侧终端` 菜单、`关闭右侧终端`、独立输出 ScrollView 与输入框（`terminalInputBinding`/`sendTerminalInput(tabId:)`）。 |
| AC-104 | 重命名：AppModel `renameTerminalId`/`renameDraft`/`beginTerminalRename`/`renameTerminalTab`/`commitTerminalRename`/`cancelTerminalRename`；顶部铅笔按钮（help 重命名当前终端）与标签右键 `重命名 终端 N` 打开内联重命名条（`重命名终端`、`TextField("终端名称", text: $model.renameDraft)`、`保存`、`取消`），空名不保存；关闭/重启/分屏下标题保留；tests/test_r29_terminal_tabs_extras.py（2）全过；r24/r28 断言更新；全量 439 通过；桌面重建 + AX 实测分屏与重命名；文档/TDD/证据/提交。 |

---

# Spec Revision r30 — 桌面端完整测试与响应式布局/双向滚动修复

## Background
用户反馈：窗口放大缩小时页面与内容不自适应，部分超出内容不支持左右/上下滑动。修复：引入自适应双向滚动容器与响应式工具栏/页头；聊天侧栏与右侧面板随宽度缩放；终端面板/分屏/重命名在窄宽度下自适应；窗口最小尺寸降低并锁定最小尺寸语义；全量桌面 AX 冒烟与字体缩放实测。

## Acceptance Criteria (r30, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-105 | 基础响应式组件：`AdaptiveScrollView`（GeometryReader + `ScrollView([.horizontal, .vertical])`，内容 `minWidth: geo.size.width`，不向窗口传播理想尺寸）；`ResponsiveBar`（`ViewThatFits` 首候选原布局，溢出时回退横向 ScrollView + fixedSize）；`PageHeader` 窄宽回退纵向布局且 trailing 可横向滚动；`KeyValueRow` 长值横向滚动；`ToolCallCard` arguments/result 横向/双向滚动。 |
| AC-106 | 页面与面板自适应：所有主要页面与 Sheet 的纵向 ScrollView 改为 `AdaptiveScrollView`（Views/Views2/HermesPages/ConnectionsViews/AgentsEditor/Appearance/SettingsHome）；关键工具栏用 ResponsiveBar（技能安装/Taps、市场搜索与安装、资源库 tabs/搜索、收件箱搜索、连接搜索、会话详情操作、终端头部与重命名条）；Models/Config 固定宽行用 ResponsiveBar；聊天顶栏拆两行并包 ResponsiveBar；会话侧栏/右侧面板宽度按窗口比例缩放（150–256 / 200–320）；Composer 拆为输入行与 chips 行；右侧面板 tab 条横向滚动；终端输出 `ScrollView([.horizontal,.vertical])` + fixedSize；分屏在窄宽用 ViewThatFits 切换上下布局；状态栏 ResponsiveBar；窗口最小 920×620 且 `.windowResizability(.contentMinSize)`。 |
| AC-107 | 测试与实测：`tests/test_r30_responsive_layout.py`（3）通过；r22 断言更新；全量 442 通过；桌面重建；AX 实测 920×700 窗口在 100%/125%/85% 字体下逐页切换尺寸稳定、滚动区域宽度匹配视口、终端分屏/重命名/预览/智能体编辑器 Sheet 可用、echo 会话与终端输入正常；文档/TDD/证据/提交。 |

---

# Spec Revision r31 — 右侧边栏左右拖拽调宽 + 终端中文/UTF-8 清晰输出

## Background
用户反馈右侧边栏不支持左右拖拽导致内容看不清；终端打开时出现乱码/控制码，对中文支持不好。实现拖拽分割条调宽并持久化；终端增量 UTF-8 解码 + UTF-8 locale 强制 + ANSI/控制码过滤。

## Acceptance Criteria (r31, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-108 | 右侧边栏拖拽：`AppearanceStore.rightPanelWidth`（默认 320，范围 200–760，持久化 `fish.layout.rightPanelWidth`，resetDefaults 复位）；ChatView 注入 appearance；`rightPanelResizeHandle(totalWidth:leftWidth:handleWidth:)` 10pt 命中区 + 3×36 拖拽指示条，悬停 `NSCursor.resizeLeftRight`，`DragGesture` 以按下时宽度为起点，向左拖加宽/向右拖收窄，按窗口与左栏动态 clamp（主区至少 200）；右键 `恢复默认宽度`；help `左右拖拽调整右侧边栏宽度`；宽度实时改变右侧面板与分栏布局。 |
| AC-109 | 终端 UTF-8 与可读性：`codecs.getincrementaldecoder("utf-8")("replace")` 跨块解码并在 EOF flush；`ensure_utf8_locale` 在 LANG/LC_ALL/LC_CTYPE 为 C/POSIX 时强制 en_US.UTF-8 并设 PYTHONIOENCODING/TERM；`TerminalTextFilter` 跨块剥离 ANSI CSI/OSC、ASCII 括号转义、过滤 C0 控制字符、处理退格、CRLF 归一化、孤立 CR 行替换；`TerminalSession.write` 循环写完整 UTF-8 字节；关闭时读线程安全退出（fd 本地快照，捕获 TypeError）。 |
| AC-110 | 测试与实测：`tests/test_r31_right_sidebar_resize_and_terminal_utf8.py` 6 项（增量慢速中文分块、LC_ALL=C 下 locale charmap=UTF-8、中文输入回显、ANSI/CR/OSC/退格过滤、拖拽状态/UI 接线、UTF-8 实现源码）；r22/r30 断言更新；全量 448 通过；桌面重建；AX+CGEvent 实测拖拽 handle 改宽（320→443→490 持久化）、终端 `printf '你好，世界'` 输出清晰无替换字符/ESC；文档/TDD/证据/提交。 |

---

# Spec Revision r32 — 移除窗口顶部 Fish Harness 标题 + 右侧终端直接输入（无底部输入框）

## Background
用户要求：桌面顶部 Fish Harness 标题移除（左侧栏已有品牌 Logo，对齐 Hermes 桌面隐藏窗口标题）；右侧边栏终端改为系统 shell 交互式终端，键盘直接输入，移除底部输入框/发送按钮。

## Acceptance Criteria (r32, material ≤3)

| ID | 可观察结果 |
|---|---|
| AC-111 | 顶部标题移除：AppDelegate 设置 `window.titleVisibility = .hidden`、`titlebarAppearsTransparent = true`、`window.title = ""`；ContentView `.navigationTitle("")`；左侧 Sidebar 品牌（logo + Fish Harness + Agent）保留；AX 实测窗口 title 为空。 |
| AC-112 | 终端直接输入：新增 `desktop/TerminalSurfaceView.swift`（`TerminalKeyEncoder` 映射 Return/Backspace/Tab/Esc/方向/Home/End/PageUp/PageDown/F1-F12/Ctrl 控制键/Option/Shift 修饰；`TerminalKeyTextView: NSTextView` 直接捕获 keyDown、Cmd+V 粘贴、点击聚焦、`NSTextField` 非编辑 NSTextView 显示输出、自动滚底；`TerminalSurfaceRepresentable` + `TerminalSurface` 占位提示与聚焦边框）；WorkspacePanelViews 使用 `TerminalSurface(onSend:)` 与 GeometryReader `.task` 调用 `resizeTerminal` 适配 PTY cols/rows；彻底移除底部 `TextField("输入命令…")`/`发送`/`发送终端输入`/`terminalInputBinding`；AppModel 新增 `sendTerminalKeys` 按 tab 链式保序写入 + 立即轮询，轮询间隔 100ms；工具栏保留新建/切换/分屏/重命名/Ctrl-C/重启/清空/关闭；TerminalTextFilter 修复连续 `\r`（`\r\r\n`）不再误删命令行回显。 |
| AC-113 | 测试与实测：`tests/test_r32_title_and_direct_terminal.py`（4 项：CR/CRLF/提示符重绘过滤、raw `\r` 直接执行回显与中文/退格、标题隐藏源码、TerminalSurface/无底部输入源码）；更新 r24/r28/r29/r30 断言；全量 453 通过；桌面重建；AX 实测窗口 title 为空、终端 AXTextArea 直接键击 `echo ...`+Enter 执行、粘贴中文 `echo 中文_测试` 正常、无底部输入框、无 `发送终端输入` 按钮；文档/TDD/证据/提交。 |

---

# Spec Revision r33 — 对话页主区域标题与其它 PageHeader 对齐

## Background
左侧栏其它页面主区域标题都已统一为 PageHeader 大标题；对话页标题仍在顶部小号 ui 字体的会话菜单里。将对话页标题改为 FishFont.display 粗体，复用 PageHeader 的 18/12 内边距与 ViewThatFits 自适应布局，工作区/智能体菜单作为副标题行，保留标题切换会话、新建、会话操作、压缩、右侧栏按钮。

## Acceptance Criteria (r33, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-114 | ChatView 头部重构：`chatTitleBlock` 标题 Menu 使用 `Text(currentTitle).font(FishFont.display).fontWeight(.bold).lineLimit(1)` + chevron，help `切换会话`，accessibilityLabel `当前对话：\(currentTitle)，切换会话`；第二行工作区/智能体菜单样式与 subtitle 一致；`chatHeaderActions` 保留侧栏切换/新建对话/会话操作菜单/压缩/右侧栏切换，包 ResponsiveBar；`topBar` 用 `ViewThatFits(in: .horizontal)` + 横向滚动兜底，`padding(.horizontal, 18)` + `padding(.vertical, 12)` + maxWidth infinity leading，对齐 PageHeader；旧小号 `Text(currentTitle).fontWeight(.medium)` 移除。 |
| AC-115 | 测试与实测：`tests/test_r33_chat_title_header_alignment.py`（3 项）；r30 断言更新；全量 456 通过；桌面重建；AX 实测对话标题菜单 x=861,y=94,高度 35 与 智能体/例行任务页 PageHeader 标题同位置同高度（30pt display 字重 bold），工作区/智能体行位于 y=131 副标题位；文档/TDD/证据/提交。 |

---

# Spec Revision r34 — 整套 Fish Harness 端到端测试与回归修复

## Background
用户要求端到端测试整套 Fish Harness 所有功能。执行 CLI/平台 18 项、HTTP API 15 项、核心运行时 8 项、原生桌面 App/--smoke AX 实测与全量 456 单元测试；发现并修复 CLI `workspace resolve <path>` 单参数无法解析与 ⌘, 设置快捷键被系统默认 Settings 命令遮蔽两个缺陷。

## Acceptance Criteria (r34, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-116 | `fish workspace resolve <path>` 单位置参数即可按最长前缀解析工作区；两位置参数兼容；未知路径返回 1 + `none`。桌面设置快捷键改由 `CommandGroup(replacing: .appSettings)` 绑定 `Button("设置…")` ⌘,，移除“前往”菜单重复快捷键；AX 实测 ⌘, 打开设置。 |
| AC-117 | E2E 证据：CLI 18/18、API 15/15、核心 8/8、桌面 AX 页面/Sheet/终端/拖拽/聊天实测 + `--smoke` SMOKE_OK；`tests/test_r34_e2e_regressions.py` 3 项通过；全量 459 通过；文档/证据/提交。 |

---

# Spec Revision r35 — 对话桌面窗口最小宽度（完整容纳输入框）

## Background
窗口过窄时右侧栏 + 会话列表挤压对话主列，输入框宽度被压到 100px 甚至更小，占位文案和输入内容不可完整显示。为窗口设置最小宽度 1200，并为对话主列设置最小宽度 380，同时右侧栏最大宽度按主列最小宽度让位，输入框设置 layoutPriority(1) 防止被按钮挤压。

## Acceptance Criteria (r35, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-118 | FishHarnessApp 内容 frame `minWidth: 1200`（原 920）保留 `windowResizability(.contentMinSize)`；ShellViews ChatView 定义 `let centerMinWidth: CGFloat = 380`，主列 `.frame(minWidth: centerMinWidth, ...)`，`maxRightWidth` 公式使用 `geo.size.width - leftWidth - centerMinWidth - handleWidth`；composer TextField 设置 `.layoutPriority(1)`；r30 断言同步更新。 |
| AC-119 | 测试与实测：新增 `tests/test_r35_chat_min_width.py`（2 项）；AX 尝试把窗口缩到 900x700 实际被限制 ≥1200，1200 宽时输入框宽度 ≥240px 且占位文案完整；全量 461 通过；桌面重建、文档、TDD/证据/提交。 |

---

# Spec Revision r36 — 技能在线新建/编辑/全文搜索 + 资源库语义搜索

## Background
补齐边界：技能不能在线编辑/新建/全文搜索；资源库无语义搜索。为 SkillHub 增加 create_skill/save_skill，search 覆盖技能正文与关联文本文件；Desktop API 增加 POST /skills、PUT /skills/{name}；桌面技能页增加新建与编辑入口；资源库查询升级为本地语义相关性排序（CJK 二元组 + 英文词 + 同义词扩展 + 短语加权），保持零第三方依赖。

## Acceptance Criteria (r36, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-120 | `SkillHub.create_skill(name, description, body)` 新建用户技能并拒绝重复/非法名/私钥内容；`save_skill` 编辑已有技能（含已安装技能同步更新 lock 哈希使审计仍通过）；`search` 全文匹配 SKILL.md 与引用文件并返回 match/snippet。CLI 增加 `skills create/edit`。Desktop API `POST /skills`、`PUT /skills/{name}`、GET /skills?query=全文；桌面技能页有“新建技能”与详情编辑保存，APIClient 有 createSkill/updateSkillContent。 |
| AC-121 | `GET /library?q=部署说明` 返回 semantic=true 与按语义分数排序的 files，notes.md 命中且带 score/snippet；英文同义词 deployment guide 命中；不相关文件不误命中；原有元数据搜索仍工作。新增 tests/test_r36_skills_library.py 7 项并通过，全量测试通过，桌面构建/文档/证据/提交。 |

---

# Spec Revision r37 — 终端持久化、可配置上限、ANSI 彩色与输入法组合

## Background
补齐边界：终端标签/分屏不跨应用重启持久化；后端终端上限 8；终端无 ANSI 彩色；输入法逐字组合未接入。后端新增 styled 增量流（保留 SGR 颜色、剥离其他 CSI），Swift 以 NSAttributedString 渲染颜色；TerminalKeyTextView 接入 NSTextInputClient 组合输入（interpretKeyEvents / marked text）；AppModel 持久化 terminal layout 并在启动时按保存的 cwd/title 重建标签、active/split 状态；终端上限默认 16 且支持 FISH_TERMINAL_MAX_SESSIONS 配置。全屏 TUI/VT 光标定位仍不在本轮范围（清洗输出）。

## Acceptance Criteria (r37, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-122 | terminals.py `max_sessions()` 默认 ≥16、支持 FISH_TERMINAL_MAX_SESSIONS、非法值回退；TerminalTextFilter(preserve_sgr=True) 保留 SGR 并继续剥离光标/清屏等 CSI；snapshot 输出 plain `output`（无 ESC）与独立 `styled`/`styled_cursor`；`GET /terminals/{id}` 传递 styled_since；桌面 TerminalTab/TerminalSnapshot/APIClient 接线 styled；TerminalSurfaceView AnsiTextRenderer 解析 SGR 并 setAttributedString 渲染。 |
| AC-123 | AppModel 持久化 fish.layout.terminalLayout（TerminalLayoutEntry/State，title/cwd/activeIndex/splitIndex/split），启动 boot 调用 restoreTerminalLayoutIfNeeded 重建标签与分屏，关闭清空；TerminalKeyTextView 实现 insertText/setMarkedText/unmarkText/hasMarkedText/markedRange/selectedRange/firstRect/interpretKeyEvents 支持输入法组合；新增 tests/test_r37_terminal_persistence_ansi_ime.py 6 项全过，全量测试通过，桌面构建/文档/证据/提交。 |

---

# Spec Revision r38 — Telegram Bot API 适配器与进程内像素快照

## Background
继续补齐边界：Telegram 仅有配置/状态，无真实协议适配器；桌面无屏幕录制权限无法做像素快照对比。新增 TelegramAdapter（getUpdates 轮询 / sendMessage 发送，支持 base_url 本地模拟 Bot API 与 gateway 路由/ledger），CLI gateway run 支持 kind=telegram（token/token_env/TELEGRAM_BOT_TOKEN）；新增进程内窗口快照（FISH_SNAPSHOT_PATH 环境变量触发 NSView bitmapImageRepForCachingDisplay + cacheDisplay 输出 PNG，不依赖屏幕录制权限）。

## Acceptance Criteria (r38, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-124 | `TelegramAdapter` 实现 poll()/send()，通过本地模拟 Bot API 验证 getUpdates 解析、sendMessage 参数、错误返回；Gateway.run_once() 完成入站→runner→出站+路由+ledger delivered；CLI `gateway run` 识别 kind=telegram 并从 spec.token/spec.token_env/TELEGRAM_BOT_TOKEN 读取令牌与 base_url。 |
| AC-125 | AppDelegate 在 FISH_SNAPSHOT_PATH 设置时延迟捕获首个窗口 contentView 为 PNG（bitmapImageRepForCachingDisplay/cacheDisplay/representation(using: .png)）并退出；新增 tests/test_r38_telegram_snapshot_external.py 3 项通过；实测生成的 PNG 非空可读；全量测试/桌面构建/文档/证据/提交。 |

---

# Spec Revision r39 — 四波建议第一波（Composer/会话/插件配置/自动化）

## Background
按 DeepSeek Harness 桌面端调研建议落地第一波：Composer 模式（standard/chat/ptc/minimal/creator）与 read-only 映射、@plugin/@session 引用展开、↑ 历史召回、token 估算；会话侧栏分组/排序/归档全部；插件页“内置配置”（子智能体/终端/自动授权审查）；自动化任务搜索、状态筛选与推荐模板标识。

## Acceptance Criteria (r39, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-126 | 后端 `_apply_composer_mode` + `_expand_references`：`/chat` 与 session chat 接受 mode（非法 400；chat/minimal→read-only），@plugin:name/@session:id 展开为 Refs 并出现在回复；`POST /sessions/archive-all` 归档全部并返回数量；`GET/POST /plugins/builtin` 持久化 subagents/terminal/auto_approval_review 并校验范围。 |
| AC-127 | Swift AppModel composerMode/inputHistory/回召/composerTokenEstimate/pluginReferences/sessionReferences；APIClient 传 mode、archiveAllSessions、builtinPlugins/saveBuiltinPlugins；ShellViews 模式与 token 显示、ComposerHistoryKeyMonitor；SessionMenuViews 分组/排序/归档全部；PluginsView 内置配置表单；CronView 搜索/状态筛选/推荐；新增测试 7 项全过，全量测试/构建/证据/提交。 |

---

# Spec Revision r40 — 四波第二波（浏览器/分屏/压缩摘要/轨迹/侧栏对话）

## Background
第二波：右侧栏新增 WebKit 浏览器、侧栏对话（/side + 拖拽会话到右侧栏）、轨迹只读视图（基于 session JSONL）、压缩摘要预览、全屏/分屏入口。

## Acceptance Criteria (r40, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-128 | 后端 `GET /sessions/{id}/trajectory` 返回按事件生成的 items（user/assistant/tool/compaction 等含 seq/kind/title/detail/ts）；`GET /sessions/{id}/compaction` 返回 summaries；`POST /sessions/{id}/side` 派生带“侧栏”标题与 parent_id 的新会话；未知会话 404。 |
| AC-129 | Swift BrowserPanelView（WKWebView）与 build 脚本 WebKit 链接；RightOverviewPanel 增加 浏览器/侧栏对话/轨迹 tabs、全屏/分屏按钮、压缩摘要；/side slash 命令；会话行 .draggable(session.id) + 右侧栏 dropDestination；AppModel sideSessionId/sideMessages/openSideChat/openSessionInRightPanel/sendSideMessage/trajectory/compactionSummaries；APIClient createSideSession/sessionTrajectory/sessionCompaction；新增测试 4 项全过，全量/构建/证据/提交。 |

---

# Spec Revision r41 — 四波第三波（PR/Worktree、连接器/MCP导入、插件发现、IM 适配、创造模式草稿）

## Background
第三波：代码审阅与 worktree 隔离；官方连接器目录与从 Claude/Codex 导入 MCP；插件索引 Discover；飞书/Lark/QQ 发送适配器；Creator 对话式技能草稿预览/保存。

## Acceptance Criteria (r41, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-130 | 后端 worktree 创建/列表/删除（真实 git worktree）与 GET /reviews（provider/available/items）；POST /mcp/import 解析 mcpServers 并写入 home mcp_servers；GET /connectors（linear/notion/feishu/wecom/dingtalk 等）与 POST /connectors/{id} 启用持久化；插件索引 POST/GET /plugins/indexes、GET /plugins/discover、POST /plugins/discover/install（真实安装）；POST /creator/draft 返回 skill/plugin 预览不落盘、/creator/save 落盘；FeishuAdapter/QQAdapter 通过本地 HTTP 验证发送。 |
| AC-131 | Swift 新增 ReviewWorktreeViews.swift（代码审阅/PR/MR/worktree UI）与 .reviews 页面；PluginsView 增加 发现/插件索引/连接器/导入 MCP/创造模式 草稿 UI；APIClient/Models 对应方法/结构；构建包含新文件；新增测试 7 项全过，全量/构建/证据/提交。 |

---

# Spec Revision r42 — 四波第四波（CUA opt-in、语音输入/朗读、远程设备配对）

## Background
第四波：按建议以 opt-in 插件边界实现自动电脑操作（默认关闭、按应用授权、dry-run/需要原生 helper）、语音输入/朗读命令钩子、远程 Web 设备配对码（一次性、设备列表、撤销）。

## Acceptance Criteria (r42, material ≤2)

| ID | 可观察结果 |
|---|---|
| AC-132 | 后端 `GET /cua/status` 默认 disabled；POST /cua/config 保存 enabled/show_previews/show_animations/allow_system_input；disabled 时 /cua/plan 403；启用后 /cua/plan 报告 app_allowed/requires_approval；/cua/permissions 增删应用授权；/cua/act dry_run 成功，非 dry_run 403/501（无原生 helper）；/voice/config 开关、/voice/transcribe 通过 FISH_VOICE_TRANSCRIBE_CMD、/voice/speak 通过 FISH_VOICE_TTS_CMD（关闭时 403）；/remote/pair/start、/pair/claim 一次性配对码、/remote/devices、/revoke 设备撤销。 |
| AC-133 | Swift APIClient/Models 接入全部接口；桌面 Plugins/Gateway UI 增加自动电脑操作（权限/偏好/已保存应用）、语音输入/朗读、远程连接（生成配对码/设备配对/清除配对）UI；新增测试 5 项全过；全量/构建/证据/提交。 |

---

# Spec Revision r43 — P0/P1 安全与交付加固 + 真实 DeepSeek E2E

## Acceptance Criteria (r43)

| ID | 可观察结果 |
|---|---|
| AC-134 | 控制面安全：ConsoleServer 支持 require_auth、token 强制（非空）、Host/Origin 校验、POST/PUT/DELETE 强制 JSON Content-Type；desktop_backend 默认生成高强度 token 并开启 require_auth；Swift APIClient 发送 X-Fish-Token，App 生成并传入 FISH_CONSOLE_TOKEN。项目 hooks/plugins 默认不加载，必须经 trust 文件/API 显式信任；worktree 路径限制在仓库父目录且 branch 校验；MCP 导入拒绝敏感路径与 >1MB 文件；插件索引拒绝私网/回环 URL；远程配对 claim 限流（5 次/60s → 429）。 |
| AC-135 | 交付卫生：pyproject/版本一致 0.2.0、LICENSE、README 测试数 500、CI workflow；桌面端优先使用内嵌 Resources/python/bin/python3，build 支持 FISH_EMBED_PYTHON；真实 DeepSeek 模型 E2E 脚本/记录（缺 key 时诚实 SKIP，不伪造）；全量测试/构建/证据/提交。 |

---

# Spec Revision r44 — 下一阶段优先级：CUA helper、语音 provider、远程传输、连接器 OAuth

## Acceptance Criteria (r44)

| ID | 可观察结果 |
|---|---|
| AC-136 | CUA 原生 helper 路径：`desktop/tools/cua_helper.swift` 提供 check（AXIsProcessTrusted/CGPreflightScreenCaptureAccess）与 act（CGEvent 点击/键盘/文本/激活），build 脚本编译进 App，Swift 启动后端时传 FISH_CUA_NATIVE_HELPER；wave4 `/cua/status` 调用 helper check 报告权限、`/cua/act` 在 enabled + app allowed + allow_system_input + helper 可用时真实执行并写 cua_audit.jsonl，否则 403/501。 |
| AC-137 | 语音 provider：`/voice/config` 支持 provider=command/openai、base_url、model、tts_model、voice、api_key_env（不回显 key）；`/voice/transcribe` 对 openai provider 走 multipart `/audio/transcriptions` + Bearer；`/voice/speak` 走 `/audio/speech` 并保存音频文件；命令 provider 保持兼容。 |
| AC-138 | 远程客户端传输：`/remote/client/status`、`/remote/client/messages` 需要 `X-Fish-Device-Token`（不支持返回 401，撤销后 403）；消息按设备存储并可拉取；`/remote/pair/start|claim` 复用。 |
| AC-139 | 连接器 OAuth：`GET /connectors/{id}/oauth/start` 用环境变量 client_id/secret/auth_url/token_url/redirect_uri/scopes 生成授权 URL+一次性 state；`POST /connectors/{id}/oauth/callback` 校验 state、交换 token、以 0600 保存到 connections/<id>.json、标记 connector enabled+connected，响应不回显 token/secret；缺失配置 400。 |
| AC-140 | 测试 5 项新增；全量 515 测试、构建、文档、证据、提交；TDD valid。 |

---

# Spec Revision r45 — 桌面拆模块、Swift XCTest、Developer ID 签名/Notarization 流水线

## Acceptance Criteria (r45)

| ID | 可观察结果 |
|---|---|
| AC-141 | `desktop/Core` 为 SwiftPM 包：`FishDesktopCore` 库提供 `DesktopLogic` 纯逻辑（token 估算、provider 归一、reasoning 文案、会话标题/年龄）；AppModel/SessionMenuViews 调用该模块；`swift test --package-path desktop/Core` 的 XCTest（import XCTest + @testable import FishDesktopCore）通过且输出 0 failures。 |
| AC-142 | 桌面入口拆分：`desktop/AppEntry.swift` 承载 FishHarnessApp/SmokeRunner/Launcher，AppDelegate（含 FISH_SNAPSHOT_PATH）保留在 FishHarnessApp.swift；build 脚本编译 AppEntry.swift 与 Core 源码。 |
| AC-143 | Developer ID 签名/Notarization 流水线：`desktop/FishHarness.entitlements`、Info.plist 麦克风说明、`scripts/sign_notarize.sh`（--options runtime/--timestamp/--entitlements、components 签名、notarytool submit --wait、stapler staple/validate、spctl assess、preflight 身份/凭据检查且不泄漏密钥）；无证书时 --preflight 明确输出 DEVELOPER_ID_MISSING/NOTARY_CREDENTIALS_MISSING。 |
| AC-144 | 测试 3 项新增；全量 518 测试、桌面构建（内嵌运行时）、文档、证据、提交；TDD valid。 |

---

# Spec Revision r46 — 真实 DeepSeek 多场景 E2E + 桌面新能力 UI 闭环 + AX/截图回归

## Acceptance Criteria (r46)

| ID | 可观察结果 |
|---|---|
| AC-145 | `scripts/e2e/deepseek_scenarios_e2e.py` 使用真实 DeepSeek 完成：流式 SSE（/sessions/{id}/chat/stream + 事件/SSE）、工具审批（rules ask + /runs/{id}/approvals 允许）、上下文压缩（/sessions/{id}/compact 且 summary 非空）、错误隔离/恢复（invalid model -> error -> valid model 恢复）、并发 HTTP 对话（两个并发请求均成功）；key 不打印；缺 key 诚实 SKIP。 |
| AC-146 | 桌面 UI 闭环：CUA 状态 helper/辅助功能/屏幕录制/检查权限；语音 provider=openai 配置字段与保存；连接器 OAuth 授权 sheet（开始授权/回调授权码/state/完成回调）；远程消息设备 token 拉取；APIClient/Models 对应方法与类型；build 包含 ConnectorOAuthViews.swift；App 支持 FISH_INITIAL_SECTION。 |
| AC-147 | AX/截图回归：`scripts/e2e/desktop_pages_snapshot_e2e.py` 以 FISH_INITIAL_SECTION 逐页启动 App，System Events 检查窗口进程，FISH_SNAPSHOT_PATH 生成 PNG 并验证尺寸/大小（plugins/connections/gateway/reviews）；实际运行通过并保存报告。 |
| AC-148 | 测试 3 项新增；全量 521 测试、构建（内嵌运行时）、DeepSeek 多场景实跑、文档、证据、提交；TDD valid。 |

---

# Spec Revision r47 — 跨平台桌面重构（Electron + Web Renderer，对齐 Hermes 桌面架构）

## Acceptance Criteria (r47)

| ID | 可观察结果 |
|---|---|
| AC-149 | 新增 `apps/desktop`：Electron main/preload + React/TypeScript/Vite renderer + 跨平台 Python 后端进程管理（process.platform、python.exe、Resources 运行时、FISH_CONSOLE_TOKEN/PORT、PYTHONPATH、退出清理、--smoke ELECTRON_SMOKE_OK）；contextIsolation true / nodeIntegration false。 |
| AC-150 | Renderer API 客户端与页面：/api/v1 + X-Fish-Token；覆盖对话、会话、插件/CUA/语音、连接器 OAuth、网关/远程设备/消息、设置等 Hermes 风格导航；TypeScript typecheck、Vite build、前端单测通过。 |
| AC-151 | 跨平台打包与 CI：electron-builder 配置 mac dmg / win nsis / linux AppImage+deb、extraResources backend；stage-backend 脚本复制 Python 源码/可选内嵌运行时；CI 增加 ubuntu/windows/macos 桌面构建/测试矩阵；README 标注 Electron 跨平台为默认、Swift 为 macOS legacy。 |
| AC-152 | 测试 3 项新增；全量 525 Python 测试、npm test/typecheck/build、Electron --smoke、内嵌 Python 后端、文档、证据、提交；TDD valid。 |

---

# Spec Revision r48 — 窄窗口布局对齐 Hermes 桌面端

## Acceptance Criteria (r48)

| ID | 可观察结果 |
|---|---|
| AC-153 | Electron 主窗口最小尺寸对齐 Hermes：minWidth=400、minHeight=620；默认页为对话页；窄于 1024px（Hermes below wide）侧栏变为 overlay sheet，隐藏会话列表，仅显示全宽对话区；对话区使用 Hermes 的 --chat-min-width: 28rem 令牌并适配最小窗口。 |
| AC-154 | 窄窗提供浮动“打开导航”按钮与遮罩，点击导航后关闭侧栏；宽窗恢复侧栏布局；CSS 媒体查询与状态类共同工作。 |
| AC-155 | Electron --smoke 实机验证 400x620 窄窗：sidebarHidden、chatSessionsHidden、chatPageVisible、composer 可见、chatMinWidth >= 400；全量 528 Python tests + npm typecheck/test/build/smoke + 文档/证据/提交/TDD valid。 |

---

# Spec Revision r51 — 左侧边栏工作区功能（对齐 DeepSeek Harness Workspace）

## Acceptance Criteria (r51)

| ID | 可观察结果 |
|---|---|
| AC-156 | 左侧边栏新增“工作区”WorkspaceBrowserSection：列出注册工作区（可折叠、显示会话数、当前工作区高亮），展开显示按 workspace_id 归属的会话；“未分组”收纳未归属会话；支持添加工作区目录（NSOpenPanel）、在工作区新建对话、重命名/删除工作区、会话打开/重命名/分叉/置顶/归档/标已读未读/复制 ID/删除/移动到工作区。 |
| AC-157 | 工作区与会话接通：APIClient.createSession 支持 workspace_id；AppModel.createSession(in:) / createWorkspace / renameWorkspace / deleteWorkspace / moveSession；sendChat 新建会话携带当前工作区；openSession 同步当前工作区；WorkspaceStore.rename + desktop_api PUT /workspaces/{key}。 |
| AC-158 | 测试 3 项新增；全量 531 Python tests 通过；重建 dist/FishHarness.app；窄窗/宽窗侧栏截图验证；文档、证据、提交、TDD valid。 |

---

# Spec Revision r54 — 思考过程默认隐藏，配置可开启

## Acceptance Criteria (r54)

| ID | 可观察结果 |
|---|---|
| AC-159 | 默认配置 `show_reasoning=false`；configschema 模型分组新增“显示思考过程”（bool，默认关闭）；配置页可切换并持久化到 home config。 |
| AC-160 | 桌面对话 MessageBubble 仅在 showReasoning=true 时渲染思考过程；ChatView 传入 model.showReasoning（由 configValues["show_reasoning"] 计算）；所有模型默认只显示最终结果，开启配置后才显示思考过程。 |
| AC-161 | 新增测试；全量 533 Python tests；重建 dist/FishHarness.app；快照/配置验证；文档、证据、提交、TDD valid。 |

---

# Spec Revision r55 — 移除右侧轨迹；收件箱合并进例行任务

| ID | 可观察结果 |
|---|---|
| AC-162 | 右侧边栏移除“轨迹”标签与轨迹面板；概览/文件/变更/终端/浏览器/侧栏对话保留。 |
| AC-163 | 左侧主导航移除“收件箱”；例行任务页内置“任务 / 运行结果”视图，运行结果复用收件箱数据与搜索（未读错误徽标），点击结果选中对应任务并回到任务视图。 |
| AC-164 | 更新测试断言 + 新增 test_r55；全量测试；重建 FishHarness.app；文档；TDD valid；提交。 |

---

# Spec Revision r56 — 移除左侧边栏“审阅”

| ID | 可观察结果 |
|---|---|
| AC-165 | 左侧主导航移除“审阅”；ReviewView 页面/路由与后端能力保留为休眠能力（不删除文件/API），便于以后恢复。 |
| AC-166 | 更新 test_r12 断言 + 新增 test_r56；全量测试；重建 FishHarness.app；文档；TDD valid；提交。 |

---

# Spec Revision r57 — Electron 唯一主线，完整迁移 Swift 功能并删除 Swift 实现

| ID | 可观察结果 |
|---|---|
| AC-167 | Electron 侧栏与 Swift 最终版对齐：主导航 对话/智能体/连接/技能与插件/资源库/例行任务 + 工作区浏览器（主导航下方，可折叠/新建/重命名/删除/添加）+ 固定设置；窄窗 400×620 仅对话区；宽窗右侧 6 标签（无轨迹）；状态条；⌘K 命令面板。 |
| AC-168 | Chat 迁移：SSE 流式 + polling 回退、工具调用/审批/停止/排队 steer、压缩、斜杠命令、附件（文件和照片/照片/链接/文件夹，原生 dialog IPC）、会话分组与菜单、推理过程默认隐藏（show_reasoning 配置开启）、侧栏对话。 |
| AC-169 | 页面迁移：Agents（分区/编辑器）、Workspaces（文件夹/解析/当前）、Cron+运行结果、Market（技能/插件/CUA/语音/发现/创造模式）、MCP、Connections（应用/消息平台/OAuth）、Gateway/远程、Models/Providers/目录、Config schema+Raw、Library、Settings（档案/外观/信任/诊断）、Sessions/Overview。 |
| AC-170 | 删除 Swift：desktop/、desktop/Core、Swift 构建/测试/签名脚本、Swift E2E 快照脚本、dist/FishHarness.app；CI 移除 Swift 步骤；文档更新；旧 Swift 源码断言测试标记退役（skipped）并由 Electron smoke/typecheck/r57 测试覆盖。 |
| AC-171 | 验证：npm typecheck、vitest 9、npm run smoke（14 页面/窄宽布局/无轨迹收件箱审阅/show_reasoning/chat）通过；Python 全量 542 tests OK（skipped=94）；ci_local OK；TDD valid；evidence commit。 |

---

# Spec Revision r58 — Electron 视觉风格对齐 Hermes Desktop；工作区紧贴主导航

| ID | 可观察结果 |
|---|---|
| AC-172 | Electron 采用 Hermes Desktop 设计语言：navy canvas、#0000f2 brand、ink 阶梯、hairline、扁平不套卡、3/4/6/9/15px 圆角、Oswald/Mona Sans/JetBrains Mono 打包字体、mono signal captions、Hermes 侧栏/状态条/输入区/右侧栏/浮层风格。 |
| AC-173 | 左侧边栏工作区区块紧贴主导航下方（primary-nav 不 flex-grow）；工作区列表自身滚动增长；底部设置固定。 |
| AC-174 | 新增 test_r58 + Electron smoke workspaceGap 断言；npm typecheck/test/smoke 通过；Python tests OK；TDD valid；重开 Electron 验证。 |

---

# Spec Revision r59 — Electron 完整采用 DeepSeek Harness 桌面端设计风格

| ID | 可观察结果 |
|---|---|
| AC-175 | 采用 DeepSeek Harness design tokens（light 默认）：白色主画布、#f9fafb 侧栏+蓝紫 wash、DeepSeek 蓝 rgb(65,118,230)、ink/label 阶梯、border l1-l4、interactive hover、elevation soft/panel、radius 4/8/12/16/20/28、系统字体栈与 SF Mono。 |
| AC-176 | 布局与组件按 DeepSeek Harness：280px 侧栏（品牌、全宽新建对话按钮、搜索、导航、工作区浏览器）、隐藏重复会话列、聊天列 748px 居中、28px 圆角输入卡（底部工具行 + 32px 圆形发送/添加按钮）、扁平消息流与右侧栏、16px 圆角卡片与 8px 控件。 |
| AC-177 | 默认 light 主题、dark 主题按 DeepSeek dark tokens；移除 Hermes 字体与令牌；test_r58 更新 + test_r59；npm typecheck/test/smoke、Python 全量、TDD valid、截图复查。 |

---

# Spec Revision r60 — Apple HIG UX 整改实施

| ID | 可观察结果 |
|---|---|
| AC-178 | 清除 Electron 不支持的 window.prompt（13 处）与非 HIG window.confirm（25 处）；可访问 PromptDialog（role=dialog/aria-modal/焦点陷阱/Esc/Enter/label htmlFor）与原生 dialog.showMessageBox 确认。 |
| AC-179 | 对比度与小字号修复：light tertiary/caption/ business-text ≥4.5:1；状态栏/侧栏状态 12px；增加强化对比 token；主题支持跟随系统。 |
| AC-180 | 可访问性基线：aria-label/live/tablist/tab/aria-selected/aria-current/dialog；ErrorBoundary；toast/stream 状态播报；键盘/Esc/焦点归还。 |
| AC-181 | macOS 原生壳：hiddenInset 标题栏与拖拽区、主题匹配 backgroundColor、窗口 bounds 持久化、原生确认对话框、完整应用菜单（设置…⌘,/新建对话⌘N/显示隐藏侧栏⌘B/关于）、菜单事件接线。 |
| AC-182 | 信息架构：设置首页→概览并移除开发诊断/架构说明（运行环境进诊断）；Agents 去除重复新建入口、空数据禁用清除；Market 首次空态 CTA、批量操作禁用；Cron 新建任务/下次运行预览；侧栏工作区空态 CTA；状态栏术语本地化；0 计数隐藏。 |
| AC-183 | 验证：test_r60 + r58/r59 更新；npm typecheck/vitest/smoke；Python 全量；TDD valid；重开 Electron 截图检查。 |

---

# Spec Revision r61 — 完成剩余 UX 优化

| ID | 可观察结果 |
|---|---|
| AC-184 | TokenField/ColorWell 落地：Agents 技能/禁用工具/MCP/插件改为可增删 token 输入；头像颜色使用带色值/预设的 ColorWell；ui 组件可访问（role=group/aria-label/移除按钮）。 |
| AC-185 | 路由懒加载 + Suspense；Sessions/Agents/Market/Cron 骨架屏；Sessions 搜索 useDeferredValue；归档/置顶支持 Undo；后端离线横幅与重试；toast 支持 action。 |
| AC-186 | Electron smoke 增加运行时 a11y 审计（无名按钮/无标签输入/tab aria-selected/dialog aria-modal 等）并输出 a11y 统计；补齐剩余 aria-label/htmlFor；index lang=zh-CN。 |
| AC-187 | CSS 增加 token/color/skeleton/offline/toast-action/field-control 与 content-visibility 长列表优化；验证 test_r61 + 全量测试 + smoke + TDD valid。 |

---

# Spec Revision r62 — 对话页标题格式对齐

| ID | 可观察结果 |
|---|---|
| AC-188 | Chat 页主区域标题“对话”的字体（字号 24px/行高 32px/字重 600/字距 -0.01em/主文本色）与其它菜单 PageHeader 完全一致；窄窗按其它页面同档缩放（22/28、20/26）；验证 test_r62 + 全量 + TDD valid。 |

---

# Spec Revision r63 — 对话内容 Markdown 渲染

| ID | 可观察结果 |
|---|---|
| AC-189 | 对话消息（assistant，含流式 live 与侧栏对话）按 Markdown 渲染：标题、段落、粗体/斜体/删除线、行内代码、围栏代码块（语言标签+复制按钮）、有序/无序/任务列表、引用、表格、分割线、链接/图片；原始 HTML 仅作为文本显示，不执行；链接仅允许 http/https/mailto，外部打开走 openExternal；不引入第三方依赖；CSP img-src 允许 https 图片；验证 test_r63 + vitest + 全量 + smoke + TDD valid。 |

---

# Spec Revision r64 — DeepSeek 工作区侧栏复刻 + 资源库/逐页前端修复

| ID | 可观察结果 |
|---|---|
| AC-190 | 左侧工作区按 DeepSeek Harness 复刻：视图选项（分组方式 按工作区/单列表、排序 最近更新/按名称、归档筛选 隐藏/全部/仅已归档）、会话搜索（含清除/结果/已归档标记）、工作区行展开/折叠+文件夹图标+定宽操作区不遮挡、会话行 role=treeitem+状态点+标题省略+相对时间+悬停快捷置顶/归档/菜单、会话菜单（重命名/置顶/取消置顶/已读未读/分叉/复制 Session ID/移动工作区/归档/取消归档/删除会话）、工作区菜单（新建对话/重命名/管理/归档所有会话/删除工作区）、hover 信息卡（fixed 弹出不被遮挡）、菜单 fixed 弹出不被容器裁切；切换工作区/会话状态；活动会话高亮；会话删除后同步清理当前会话。 |
| AC-191 | 资源库修复：图片卡片高度自适应（不再与文件名/元数据重叠），真实缩略图懒加载（IntersectionObserver + libraryPreview），文件名 2 行截断、目录+大小独立一行，文件列表行高度自适应；tablist/tab 语义、骨架屏、空态引导、根目录路径省略/tooltip；后端库扫描跳过 build/resources/release/coverage/target/__MACOSX。 |
| AC-192 | 逐页修复：全局按钮高度 auto+min-height（解决 Settings 常用设置列表、Library 卡片、卡片内按钮被全局 32px 固定高度挤压/重叠）；Settings 链接行高、侧栏设置选中态、主区底部安全留白；Agents 顶部常驻创建/保存按钮、分区添加禁用、上下移 aria-label；Cron 空详情文案、表单吸底；Chat 失效 session 清理且删除当前会话后回到空态。 |
| AC-193 | Electron smoke 扩展真实数据审计：seed 工作区/会话/图片后检查侧栏 footer 与工作区列表不重叠、hover 信息卡弹出、会话菜单含删除会话、资源库卡片缩略图/文件名/元数据无重叠；a11y 审计在 populated 侧栏通过；验证 test_r64 + 全量 + smoke + TDD valid。 |

## r69 — 上下文管理 v2 Phase 1（事务化与 fail-closed）

- AC-194: compaction 以 compaction/start → compaction(commit) → compaction/end 事务事件执行；commit 为单一投影替换点，携带 compaction_id、base_generation、surface_generation、trigger、shadowed_seqs/shadowed_range。
- AC-195: 摘要期间 session 事件/generation 变化时以 changed 中止，不提交；active compaction 存在时返回 busy，不并发压缩。
- AC-196: 摘要截断或 finish_reason=length、确定性回退（默认）、摘要不小于被选范围时默认 fail-closed，不替换历史；`context_degraded_fallback=true` 时 deterministic/truncated 才可显式降级提交并标记 degraded。
- AC-197: 自动压缩失败发出 compaction_blocked 并停止本回合重复尝试，请求继续；provider overflow 且压缩阻塞时发出 context_overflow_unrecoverable。
- AC-198: 崩溃遗留的未闭合 compaction/start 在打开 session 时可恢复为 compaction/end(error=orphan_start)；旧 compaction/tool_prune 事件继续兼容投影；现有 595 测试全部通过。

## r70 — 上下文管理 v2 Phase 2-5 核心

- AC-199: ContextMeter 统一估算（CJK 分档、envelope 指纹、provider usage 仅同 envelope 复用、分类 breakdown）。
- AC-200: route policy 支持 headroom/output reserve/retain/threshold 公式；模型切换时按目标容量自动触发 compaction 并记录 answered_route 来源。
- AC-201: head/tail 工具裁剪（middle pruned）+ 压缩时归档原始工具输出到 artifacts/<session>/pruned 且 stub 指向 archive/session_search。
- AC-202: cache-aligned 摘要回放会话 system 前缀 + typed 历史 + 最终 checkpoint 指令；图片 offload 纯投影接口。
- AC-203: ContextFactLedger 确定性抽取带 provenance、pinned 校验/回填 Verified facts、预算/冲突；staged_compact 集成 ledger；checkpoint restore 支持 branch/inline 且不重写原始日志；context_report 提供 compaction_timeline/health/fact_ledger/drift_report。
- AC-204: long-horizon eval 脚本 deterministic 运行 10 轮压缩，pinned fact retention >=0.99，618+ 测试全部通过。

## r71 — 上下文管理 v2 加固

- AC-205: loop 启用 ContextMeter/route threshold/retain、ledger 持久化与 provenance、summary_version/parent_id、answered-route 摘要选择。
- AC-206: summary capability tools gate、cache alignment 标注、secret 脱敏、schema 校验 fail-closed、thrash 冷却。
- AC-207: retention/archive index+search、checkpoint redact/prune、boot_id 锁+wait、cache-aware prefix prune、section budgets、image tokens、metrics、CLI restore/list-checkpoints。
- AC-208: 629 tests OK，T140 RED assertion failures only -> GREEN。

## r72 — 上下文管理产品化收尾

- AC-209: 桌面设置上下文管理 tab 展示指标/时间线/检查点并支持分支/原地恢复；/context/checkpoints 与 /context/restore API；路径穿越拒绝。
- AC-210: provider-aware image offload 接入 loop（文本全 offload/视觉预算保留最新/可关闭/事件记录）。
- AC-211: scripts/context_eval.py --live 真实 provider 评测；deepseek-flash rounds=1 通过；密钥不输出。
- AC-212: Python 635 tests OK；桌面 typecheck + vitest 15 OK；live eval 实测通过。

## r73 — 桌面上下文管理页 Smoke 回归

- AC-213: Electron smoke 进入设置→上下文管理，确认 tab 选中、会话选择器存在、上下文指标/压缩时间线/检查点与恢复/上下文报告渲染、无 alert、a11y_issues=0。
- AC-214: smoke 结果包含 settings_context 字段；npm run smoke 实跑 ELECTRON_SMOKE_OK，14 页渲染通过，a11y_issues=0。
