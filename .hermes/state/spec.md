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
