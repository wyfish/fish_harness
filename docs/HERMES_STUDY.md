> 历史研究文档：其中 Swift/desktop/ 映射记录为当时阶段；r57 起 Swift 实现已删除，当前桌面为 Electron（见 docs/CROSS_PLATFORM_DESKTOP.md 与 docs/ELECTRON_MIGRATION.md）。

# Hermes Agent 深度研究与 fish_harness 映射（第二阶段）

本文件记录对真实安装的 Hermes Agent（`~/.hermes/hermes-agent` 与运行态 `~/.hermes`）源码级调研的结论，以及 fish_harness 第二阶段（v0.2）逐项实现的等价物与取舍。

## 1. Hermes 全貌

Hermes 是「单机 Agent 运行时 + 多平台 IM 网关 + 单文件配置 + 插件/技能/MCP 扩展 + Electron 桌面壳」的个人 AI 平台。

- 入口：`cli.py`（REPL/TUI，多个 CLI mixin 组合）+ `hermes_cli/main.py::_build_cli_parser()`；约 72 个顶层子命令组（chat/model/config/profile/gateway/cron/sessions/skills/plugins/mcp/desktop/doctor…），每组一个 `subcommands/<name>.py::build_<name>_parser(subparsers, cmd_handler)`，handler 注入、顺序稳定、插件可插入新命令。
- 配置：`$HERMES_HOME/config.yaml`（单文件 + 叠加）：`DEFAULT_CONFIG` → 用户 config.yaml → `${VAR}`/`${env:VAR}` 展开 → 托管 overlay → 运行期 env 投影（`_mirror_config_to_env`）。读取带文件签名缓存与 last-known-good 备份。
- 模型/Provider：`model{default,provider,api_mode}` + `providers{<name>{base_url,key_env,default_model,models,api_mode,…}}`，`custom:<name>` 语法；`fallback_providers` 失败兜底；`resolve_runtime_provider()` 用生成器阶梯逐级短路；`key_env` 只存变量名，密钥在 `.env`。
- Profile：`~/.hermes/profiles/<name>/` 是一个完整 HERMES_HOME；`-p/--profile` 在 argparse 前预扫描决定 home；粘性 `active_profile` 文件；新建是快照克隆而非继承。
- 会话：`state.db`（SQLite WAL）的 `sessions`（id/source/parent_session_id/model/cwd/title/pinned/archived/session_key/chat_id/thread_id/profile_name/project_id/last_activity_at…）+ `messages`（role/content/tool_calls/active/compacted/message_uid…）+ FTS5/trigram 搜索；`sessions/*.jsonl` 快照；压缩/分叉以 `parent_session_id` 串 lineage；`session_search` 五形态（DISCOVERY/SCROLL/SEARCH-IN-SESSION/READ/BROWSE），hidden/demoted source 分级。
- IM 网关：`gateway/platforms/base.py::BasePlatformAdapter`（connect/disconnect/send + 可选媒体/交互方法），入站转 `MessageEvent` + `SessionSource`，`build_session_key()` 生成 `<agent>:<platform>:<chat_type>[:scope][:chat_id][:thread][:user]`；`PlatformEntry` 声明式注册；`SessionStore` 维护 key→session；`PairingStore` 存加盐哈希配对码（TTL/限速/常量时间比较）；三级授权（白名单 → allow_all → 配对码，有白名单时陌生人静默）；每会话串行、跨会话并发（`_active_sessions` + pending FIFO + 旁路命令）；`delivery_ledger` 状态机；`gateway.pid/lock/sock/state.json` 文件化控制面。
- 桌面：`apps/desktop` 是 Electron + TS/React，后端统一 `hermes serve`（HTTP + WebSocket JSON-RPC）；desktop-plugins 是单文件 ESM 区域贡献；`ui-preferences.json`/`desktop.json` 存 UI 配置。
- 定时任务：`cron/jobs.json`（定义 + next_run_at）+ `cron/executions.db`（每次执行/事故）；schedule 支持 cron/interval/once 与自然语言；网关内 ticker 约 60s，tick 全局锁 + 先推进 `next_run_at` 再执行（至多一次）；`deliver` 支持 origin/local/platform:chat 组合；`no_agent` 脚本模式；失败重试/熔断。
- Agent/子代理：`AIAgent` 构造参数白名单；人格三层 `SOUL.md` / `AGENTS.md`（+CLAUDE.md/.hermes.md）/ 技能索引；`delegate_task` 的 tasks[] 含 goal/context/output_schema/images；`_delegate_depth`/max_spawn_depth/max_concurrent_children；子代理工具集取交集并硬禁 delegate/kanban/cronjob/memory 等；后台委托持久 ledger + 完成后回注父会话。
- 工作区/项目/看板：`projects.db`（projects/project_folders/project_meta/discovered_repos，最长前缀匹配 `project_for_path`）；`kanban.db` 任务状态机与租约（claim_lock/claim_expires/心跳/CAS/单写者派发）。
- 技能：`<skills>/[category/]<skill>/SKILL.md`（frontmatter 容错解析） + references/templates/assets/scripts；分层优先级 project > profile create_dir > external；`skills_list → skill_view → linked_files` 三级渐进披露；`skills` CLI 支持 install/search/update/uninstall/audit/tap；`.hub/lock.json` 安装账本（source/hash/files）；`skills_guard` 静态扫描；技能束 bundles。
- 插件：`plugin.yaml` v1/v2 manifest（name/version/kind/provides_hooks/provides_tools/requires_env/requires_plugins…）；`register(ctx)` 上下文（register_tool/hook/command/cli_command/skill/platform/system_prompt_section/on_unload）；hooks 白名单 `VALID_HOOKS`，pre_tool_call 阻断 fail-closed；`plugins.enabled/disabled` 白名单；插件注册账本可逆卸载；`plugin-data/<name>/` 数据目录与代码分离；无每插件 venv（依赖装宿主环境或 host 隔离进程）。
- MCP：config 顶层 `mcp_servers`（command/args/env 或 url/headers + enabled/timeout/trust/tools.include/exclude）；stdio/sse/streamable HTTP 传输；工具名 `mcp__<server>__<tool>`（非字母数字换 `_`，>64 截断加 8 位 hash），toolset `mcp-<server>`；失败关闭的 trust 策略；`hermes mcp add/remove/list/test/enable/disable`。
- 工具注册：`ToolRegistry` 模块 import 时注册；toolsets 分组 + 平台映射 + 插件/MCP 动态扩展；deferral（tool_search/describe/call）懒加载；审批 `approvals.mode/command_allowlist`。

## 2. fish_harness v0.2 映射表

| Hermes 能力 | fish_harness 实现 | 说明 / 取舍 |
|---|---|---|
| `hermes config get/set/unset/show/path` | `settings.py` + `fish config …` | JSON 配置单文件，点路径读写、`${VAR}`/`${env:VAR}` 展开、原子写 |
| `model/provider` 与 custom provider | `models.py` + `fish model/provider …` | `custom:<name>` / 命名 provider、`key_env`、`default_model`、`fallback_providers` 链（`FallbackProvider` 记录 used_index/errors） |
| Profile = 独立 HERMES_HOME | `profiles.py` + `fish profile …` | `profiles/<name>/` 完整 home，flag > FISH_PROFILE > active_profile > default，clone/clone-skills、活动 profile 不可删 |
| `projects.db` 工作区 | `workspaces.py` + `fish workspace …` | SQLite：workspaces + workspace_folders + meta；最长前缀 `resolve_path`；`partitions()` 把主目录与附加目录作为分区 |
| Agent 定义 / SOUL.md | `agents.py` + `fish agent …` | `agents/<name>/agent.json` + `SOUL.md`；model/provider/skills/toolsets/disabled_tools/permission_mode/workspace 绑定；运行时 `AgentSpec` 生效（人格段落、技能子集、工具过滤、cwd 跟随工作区） |
| state.db 会话索引 | `conversations.py` + `fish sessions …` | SQLite 索引（title/source/agent/workspace/parent/pinned/archived/message_count）+ messages 表；sync 增量（size:mtime 签名）；rename/pin/archive/delete/fork/search/stats；resume 走 JSONL 真相 |
| IM Gateway（适配器/配对/路由/账本） | `im.py` + `fish gateway …` | Message/SessionSource/build_session_key；BaseAdapter + Memory/FileQueue/Webhook(HTTP) 三种内置适配器；PairingStore（加盐 SHA-256、TTL、5 次限速、constant-time）；白名单/allow_all/pairing 三级授权（有白名单陌生人静默）；SessionRouter（key→session 持久化）；同 key 忙则排队并顺序排空；delivery.jsonl 账本；`/new` `/help` 命令 |
| cron jobs/executions/tick | `scheduler.py` + `fish cron …` | jobs.json 原子写 + flock；5 段 cron / interval / once 解析与 next_run；tick 文件锁 + 先推进 next_run 再执行；repeat/失败计数/暂停/恢复/立即执行/日志；脚本模式与 agent prompt 模式；输出落盘 `cron/output/<job>/<exec>.txt` |
| skills 分层与外部安装 | `skillhub.py` + `skills.py` + `fish skills …` | 扫描支持 category 子目录；install 支持本地目录/zip/URL SKILL.md/tap 引用；路径穿越、符号链接、数量/大小上限、私钥/敏感文件扫描；`.hub/lock.json`（source/hash/files）支撑 update/uninstall/audit；taps 索引（本地/HTTP）搜索与安装 |
| plugins manifest + ctx + 卸载 | `pluginsys.py` + `fish plugins …` | plugin.json/plugin.yaml（内置简易 YAML 子集解析）；用户/项目目录发现（项目覆盖用户）；enabled 白名单/disabled；ctx.register_tool/hook/command/skill/on_unload；失败回滚；逆序卸载回收；plugin-data 与代码分离；install（目录/zip 安全解包）/remove/enable/disable |
| MCP config 与工具命名 | `mcp.py` 扩展 + `fish mcp …` | config mcp_servers 驱动；stdio + HTTP(JSON/SSE 响应) 客户端；include/exclude fnmatch；enabled；失败隔离到 `errors`；`sanitize_tool_name`（清洗 + 64 截断 hash8）；`test_server`；toolset `mcp-<server>` |
| 上下文压缩（head/tail、工具摘要、滚动 summary） | `context.py` + `loop.py` staged 引擎 | 尾部 token 预算 + 工具输出确定性裁剪 + 结构化摘要（Verbatim/路径锚点/已验证 vs 未验证/旧 summary 合并）+ 失败回退 digest + 截断保留指令；compaction 事件保存 tail 与前后 token；每 turn 压缩限次与 post_compact hook；legacy 模式保留兼容 |
| 会话检索 session_search | `session_search` 工具 + ConversationIndex | 跨会话 LIKE 搜索命中片段 / 会话内读取或过滤 / 最近会话列表；只返回用户与助手消息摘要 |
| 技能使用计量与生命周期 | `learning.py` SkillLedger + SkillCurator + `fish skills curator/pin/state/merge` | `.usage.json` 记录 views/created_by/session/version/related_skills/pinned/state；闲置 14d→stale、30d→archived（移动 .archive 可恢复，永不删除）；pinned 豁免；描述相似度合并建议 + merge 归档 secondary；间隔节流（默认 168h） |
| /learn 与技能作者规范 | `learning.py` build_learn_prompt/validate_skill + `fish learn` | 名称/描述 ≤60 字符单行句号结尾/禁营销词/正文非空硬校验；skill_manage 写 author/version/related_skills 与 provenance；/learn 提示收集来源、避免重复、references/ 长文 |
| 学习积累（学习图谱/候选） | `LearningJournal` + `fish learning` | events.jsonl 记录每 turn 工具序列/结果/错误；重复工作流→候选→accept 生成草稿技能；graph 输出 skill/memory 节点与 related/词汇重叠边（对应 Hermes learning_graph 的零依赖简化版） |
| Desktop（Electron + serve） | `desktop/` SwiftUI app + `desktop_api.py` + `desktop_backend.py` | 原生 macOS 应用 `FishHarness.app`（SwiftUI/AppKit，非网页）：侧栏 Chat/Sessions/Agents/Workspaces/Cron/Skills/Plugins/MCP/Models/Profiles/Gateway/Overview/Config；启动时拉起随包内嵌的 Python 后端（`-m fish_harness.desktop_backend --port 0`，读取 `FISH_CONSOLE_PORT=`），经回环 `/api/v1/*` REST 操作全部资源；`--smoke` 无头端到端自检；`fish desktop` 网页控制台保留为可选 |

## 3. 有意保留的差异

1. **运行时零依赖**：Hermes 用 PyYAML/SQLite FTS5/croniter/平台 SDK；fish_harness 全标准库，无真实 IM SDK（适配器可插拔，内置离线/HTTP 适配器），cron 解析自实现，搜索用 LIKE 而非 FTS5。
2. **桌面形态**：Hermes 是 Electron + WebSocket JSON-RPC；fish_harness 是原生 SwiftUI/AppKit 应用（`dist/FishHarness.app`）+ 内嵌 Python 后端通过回环 HTTP JSON API 通信，另有 `fish desktop` 网页控制台与 stdio app-server 作为可选前端；桌面壳当前未实现系统托盘、多主题与 Electron 式插件区域贡献。
3. **插件隔离**：Hermes 支持 host 进程隔离与 pip 依赖管理；fish_harness 进程内加载、要求插件只用标准库，换来极简部署。
4. **Agent 定义**：Hermes 以 profile + SOUL + 配置组合表达角色；fish_harness 增加显式 AgentStore（可多 agent 共用同一 home，并可绑定工作区/工具集/技能子集），profile 与 agent 正交。
5. **技能安装来源**：fish_harness 支持本地目录/zip/URL SKILL.md/tap（Hermes 支持更多在线 hub 适配器）；安全扫描覆盖路径/链接/大小/私钥，但非完整 AST 审计。
6. **学习自动化边界**：Hermes 的 curator 可选分叉辅助 LLM 合并/整理技能；fish_harness 默认只做确定性生命周期转换、合并建议与候选草稿（accept 才落盘），不自动删除或自动覆盖用户技能，LLM 只用于压缩摘要与 /learn 回合。

## 4. 其它主流 Harness 的上下文实践借鉴（r5）

| 来源 | 实践 | fish_harness 落地 |
|---|---|---|
| Codex | 90%/95% 双阈值、多触发点、压缩后重建初始上下文（AGENTS.md 从磁盘重读）、按 token 预算保留最近用户消息 | `resolve_context_window` + `effective_context_window`；`RuntimePromptBuilder.rebuild` 在压缩边界重读 AGENTS/FISH、技能索引、memory、git status；`context_warning_thresholds` |
| Claude Code | /compact focus 与 Compact Instructions；压缩后重载 CLAUDE.md/auto memory/skill 描述/git/plan/最近文件；thrashing 报错停止 | `/compact [focus]`、`compact_instructions`、`fish compact --instructions`、desktop Compact 按钮；`memory_refresh_on_compact`；`compaction_min_reduction` → `compaction_thrashed` |
| Cursor | 大工具输出落盘为文件+指针；摘要引用历史文件可回查；文件签名压缩；动态上下文发现 | `spill_tool_outputs` 落盘到 `artifacts/<session>/<call>.txt` + head 指针；裁剪桩保留 `saved: <artifact>` 路径且 `collect_paths` 识别绝对路径，摘要可引用 artifact 回查；`session_search` 可回查 JSONL；`repo_map` 签名地图并在压缩边界重建；无独立按文件签名压缩开关 |
| Cline | 90% 有效输入触发 + 手动压缩 + 可配有效窗口；Focus Chain todo 跨压缩保留 | `compact_force_tail_ratio` 手动压缩；`effective_context_window`；`goal` 工具 + GoalStore 持久任务清单 |
| Aider | tree-sitter 符号地图 + 图排序 + `--map-tokens` 预算 | `repomap.build_repo_map`（stdlib ast 版：import 入度排序 + 预算截断）+ `fish map` + `repo_map_tokens` 提示段 |
| OpenHands | head/tail/中间压缩、condensation 事件记录 forgotten ids、溢出请求触发压缩、可插拔 pipeline | compaction 事件 `forgotten_seqs` + `Message.seq` 审计；provider 溢出自动强制压缩重试(`context_overflow_recovery`)；`ContextPolicy`/`staged_compact` 可扩展 |

## 5. Hermes Desktop 设置页与 Provider/Model 目录导入（r6）

| Hermes Desktop 设置能力 | fish_harness 落地 |
|---|---|
| Settings 首页分组 + 搜索 + 类型化配置项（模型/Providers/Keys/Config 子页） | `configschema.py` 五组 28 个字段 + `/config/schema`；SwiftUI ConfigView 搜索/分组/Toggle/Picker/TextEditor/TextField + 单项 Reset + Raw 高级编辑 |
| Models 统一页（默认模型、provider 连接、fallback、模型选择） | ModelsView Active model 卡片 + 模型建议菜单 + Effective context window；`/models` 增加 models_by_provider |
| Providers 页（按 provider 分组、key 状态、自定义 endpoint 编辑/测试/删除） | Provider 卡片（transport/base_url/default/模型数/key 状态徽标）+ Add/Edit 表单 + Test（GET /models）+ Remove；`PUT /providers/{name}`、`POST /providers/{name}/key` |
| Keys/凭证页（只显示存在状态，密钥写 .env） | `settings` dotenv 助手 + `provider_key_status` + SecureField 保存到 home/.env（0600，不回显） |
| 内置模型/供应商目录（models.dev 快照 + overlays） | 生成并打包 `data/hermes_catalog.json.gz`（338 providers / 10248 models）+ `/catalog` 搜索 + 表单/模型一键使用 |
| 用户配置迁移（providers/model/keys） | `fish import-hermes` / `POST /import/hermes`：解析 Hermes config.yaml，写 fish providers/model/fallback，并仅复制被引用 key 名对应值到 fish .env（摘要不含密钥） |

## 6. 模型列表与切换（r7 补全）

- Hermes 可选模型来自 provider config 声明 + models.dev 目录 + provider `/models` 动态列表；r7 在导入时合并目录模型（deepseek 4、zai 21），为自定义/代理 provider 提供 `sync-models`（GET /models）补全，并在桌面 Models 页提供 provider 级模型管理（Use/Edit/Delete/Add/Sync）与 Active model 切换（含缺失模型自动补录），对应 Hermes Models 页的模型选择与 provider endpoint 编辑体验。

## 7. Chat 窗口模型与推理强度选择（r8）

- Hermes Desktop 在对话窗口提供模型选择（按 provider 分组）与推理强度（reasoning effort）选择，并随会话持久化。fish_harness 等价实现：会话日志 `session_settings` 事件 + SQLite 镜像 + `/sessions/{id}/settings` API；Chat 头部 Model/Reasoning 两个菜单（当前选中打勾、无会话时作用于下一条消息）；请求 payload 仅在用户选择后发送 `reasoning_effort`。

## 8. 中文界面（r9）

- 参考 Hermes Desktop 的设置页信息架构，并将 fish_harness 桌面端全部 UI 文案、配置 schema 标签/描述、提示与校验消息中文化（侧栏、菜单、Models/Providers/Config/Chat 等），保留技术标识（api_mode/base_url/key_env/模型 ID 等）；Info.plist 声明 zh_CN 开发区域。

## 9. Hermes Desktop 前端结构与 fish 对应（r10）

| Hermes Desktop 实际界面（AX 观察） | fish Desktop 落地（ShellViews.swift） |
|---|---|
| 侧栏品牌 Hermes Agent + 搜索；导航 对话/智能体/连接/资源库/例行任务/收件箱；底部 设置 | 品牌 Fish Harness Agent + 搜索；主导航 对话/智能体/连接(MCP)/资源库(技能)/例行任务/收件箱(会话)；底部 设置 + 后端状态 |
| 侧栏“对话”分区：新建对话 + 工作区 combo + 会话列表 | 对话分区：＋新建对话、工作区菜单、最近会话列表（当前高亮） |
| 对话顶部会话标签/面板切换；底部卡片 composer：附件、输入框、模型 chip 弹出模型选择器（搜索模型、所有提供商筛选、按提供商分组模型+推理标记）、更多、发送 | 顶栏会话/工作区/智能体/压缩/右侧栏；卡片 composer：附件文件选择、multiline 输入、模型 chip→ModelPickerPopover（搜索模型/所有提供商/分组+推理徽标/自定义模型/设为全局默认）、推理 chip、更多、圆形发送 |
| 右侧 Overview 面板（项目/Routines/项目文件） | RightOverviewPanel（项目+模型/上下文、当前会话、例行任务、项目快捷） |
| 底部状态栏（工作区/RAM/审批/版本） | StatusBarView（工作区/审批策略/权限模式/模型/版本/设置） |
| 设置首页：标题+说明+搜索设置+横幅“这些设置适用于所有智能体”+分组卡片（模型/外观/计算机/帮助） | SettingsHomeView：标题+说明+搜索设置+横幅（知道了/前往智能体）+三组卡片：你的模型、智能体与工作区、数据与工作区 |

## 10. Hermes Desktop 排版令牌与 fish 映射（r11）

来源：`/Users/yuwang/.hermes/hermes-agent/apps/desktop/src/app/redesign/tokens/type.css`。

| Hermes CSS token | 值 | 用途 | fish FishFont |
|---|---|---|---|
| `--portal-type-display-xl-size` | 2.5rem = 40px | 页面 H1/标题 | `display` 30pt（窗口适配） |
| `--portal-type-display-sm-size` | 1.25rem = 20px | 品牌字标 | 侧栏品牌 20 semibold |
| `--portal-type-section-size` | 0.875rem = 14px | 分组/区块标题 | `section` 14 semibold |
| `--portal-type-body-size` / `--portal-type-ui-size` | 0.875rem = 14px | 正文/UI/侧栏/设置行与描述 | `body` / `ui` 14 |
| `--portal-type-meta-size` / `--portal-type-caption-size` / `--portal-type-chip-size` | 0.75rem = 12px | meta/时间/计数/状态栏 | `meta` 12、`metaBold` 12 semibold |
| `--portal-type-composer-size` | 0.9375rem = 15px | composer 输入 | `composer` 15 |
| `--portal-type-compact-size` | 0.8125rem = 13px | composer 子行/胶囊 | `compact` 13 |
| `--portal-type-keycap-size` | 0.6875rem = 11px | 键帽 | 推理徽标 11 |

## 11. Hermes Desktop 逐页面对齐清单（r12）

| Hermes Desktop 页面 | AX/源码核对要点 | Fish 落地 |
|---|---|---|
| 对话 | 卡片 composer；“+”菜单：文件和照片/链接（高级模式加文件夹）；图片为 image 附件、其他为 @file 引用；链接对话框；粘贴提示 | composer + 菜单（文件和照片…/链接…/文件夹…）、附件 chips、@image/@file/@folder/@link 引用、链接 sheet |
| 智能体 | 页头说明 + 搜索 + 添加分区/从文件导入智能体…/创建智能体；列表名称+此设备；AI 账户与密钥 + 设置入口 | AgentsView 增加 Hermes 说明、搜索、创建智能体、从文件导入、此设备、AI 账户与密钥卡 |
| 连接 | 已连接 + 推荐应用分类 + 模型提供商 + 账户密钥说明 | ConnectionsView：MCP/提供商已连接卡 + 推荐连接 + AI 账户与密钥 |
| Hermes Market（Fish 更名“技能与插件”） | 插件/技能 tab（计数）、搜索插件、从 Git 安装、筛选/排序、插件卡开关 | MarketView：**不改名保留市场**，Fish 无市场概念 → 页面名“技能与插件”，同时列出已安装技能+已安装插件（搜索/计数/空状态），支持从 Git/文件夹/zip 安装技能与插件，启用/更新/卸载 |
| 资源库 | 全部/图片/文件/链接；图片卡（文件名/来源/时间）；文件表（名称/路径/对话/时间） | LibraryView + GET /api/v1/library（工作区图片/文件扫描 + 会话链接提取）；访达显示/复制/打开 |
| 例行任务 | 说明 + 新建例行任务；已计划/已暂停/已结束分组 | CronView 改为例行任务页头、三组分组、新建例行任务 |
| 收件箱 | 例行任务结果列表、刷新、未读、打开 | InboxView + GET /api/v1/inbox；错误未读徽标、搜索、打开例行任务 |
| 设置首页 | 搜索 + 横幅 + 分组卡片 | 既有 SettingsHomeView，新增连接/Hermes 市场/资源库/收件箱入口 |

## 12. r13 更名与 Git 安装

- “Hermes 市场” → “技能与插件”（Fish 无市场概念）。
- 已安装技能与已安装插件同页双分区展示（搜索、计数、空状态）。
- 安装来源：Git 仓库（git+/git@/file:///.git/GitHub/GitLab/Gitee，支持 #ref 浅克隆）、本地文件夹、zip。
- 后端：git_source.py 共用克隆逻辑；SkillHub/PluginManager 接入；API 无需新路径。

## 13. r16 智能体分区与创建智能体对齐

- 参考 Hermes `app/agent-settings/directory.tsx`、`directory-copy.ts`、`plugins/hermes-bots/create-dialog.tsx`、`user-sections.ts`、`user-sections-ui.tsx`、i18n zh。
- 分区：`添加分区`、`分区名称`、`创建分区`、`重命名分区`、`未分类`、`移动到分区`、`新建分区…`、`移出分区`、重命名/上移/下移/删除；成员在 agent.section_id，删除回未分类。
- 创建：`新建智能体`、拥有独立记忆/技能/聊天的具名队友描述、头像预览/自动/色板、名称与 @标识、显示名称、描述（这个机器人应该帮你做什么？）、高级折叠、常规（从配置档案克隆、模型/提供商继承、SOUL.md、共享密钥、创建空配置）/能力（技能、工具、MCP、插件 + 筛选），底部取消/创建智能体。
- Fish 本机无远端连接/多机器概念：创建位置选择器省略（单机）；密钥共享固定为全局共享；插件清单过滤其工具而非创建后安装；其余字段、校验、文案与流程对齐。

## 14. r17 连接菜单：应用连接与消息平台连接

- 参考 Hermes `app/capabilities/connectors/redesign/connections-view.tsx`、`connections-directory.tsx`、`connections-copy-intl.ts`、`taxonomy.ts`；`app/messaging/index.tsx`、`portal-list.tsx`、`portal-view.tsx`、`sheets.tsx`、`platform-copy.ts`；平台插件 `dashboard_env_vars`/`required_env` 与 i18n zh。
- 应用：连接页 `应用` tab，9 类 106 应用（来自 Hermes taxonomy），目录/搜索/类别状态筛选/已连接/推荐连接/分类分区与查看全部/应用 sheet 多账户/连接管理/断开确认；Fish 以本地 token 凭据账户落地（无 Hermes 云端 OAuth 托管）。
- 消息平台：`消息平台` tab，11 平台（Telegram/Discord/Slack/Matrix/Signal/Mattermost/WhatsApp/BlueBubbles/Email/SMS/Webhook），字段分组（必填/可选/高级/已保存/清除）、启用状态与状态徽章、配对请求批准/已批准撤销；配置 0600 存储；Fish 网关适配器保持 memory/filequeue/webhook，其余平台配置已就绪待适配器。

## 15. r18 微信连接（Weixin / WeCom）

- 参考 Hermes 官方 weixin 插件协议：iLink Bot API `get_bot_qrcode`、`get_qrcode_status`（wait/scaned/scaned_but_redirect/expired/confirmed）、`getupdates`、`sendmessage`、`context_token` 回显、sync 游标；环境变量 `WEIXIN_ACCOUNT_ID/TOKEN/BASE_URL/DM_POLICY/ALLOWED_USERS/HOME_CHANNEL/ALLOW_ALL_USERS/GROUP_POLICY`。
- 官方说明：扫码登录连接 iLink 机器人身份（...@im.bot），普通微信群通常无法邀请；私聊最稳定；媒体走加密 CDN（Fish 暂仅文本）。
- 企业微信（WeCom）目录含 AI Bot `WECOM_BOT_ID/SECRET`、允许用户、WebSocket、默认会话与自建应用回调高级字段。
- Fish 桌面端在平台 sheet 提供原生 CoreImage 二维码展示与扫码状态轮询；真实 iLink 获取二维码与等待状态已实测。

## 16. r19 对话菜单（会话侧栏 + 会话操作菜单）

- 参考 Hermes `session-actions-menu.tsx` / `session-row.tsx` / zh `sidebar.row` 文案：菜单顺序 `在终端中打开`、`重命名…`、置顶、未读、外观色板、复制 ID、分支、导出、移动到项目（Fish 映射到工作区）、归档、删除确认。
- 会话侧栏：搜索、筛选（全部/已置顶/未读/已归档）、分区、空态、未读点、颜色条、年龄、agent 标签、kebab + 右键菜单、重命名/删除弹窗。
- Fish 单窗口单机模型：Hermes 的新标签页/新窗口/分屏菜单在 Fish 中不适用（未伪造），终端打开在本机 cwd 启动 Terminal；项目映射为 Fish 工作区。

## 17. r21 回滚 r20 并移除全局左侧栏的会话历史

- 用户要求保留对话页左侧会话历史（r19 ChatView 会话侧栏），只移除全局左侧导航栏（对话/智能体/连接…）下方的“对话”历史块（新建对话 +/工作区选择器/visibleSessions 列表）。r20 的移除已回滚。

## 18. r22 借鉴 Hermes 桌面端的右侧工作区面板/命令面板/Composer 增强

- 参考 Hermes `right-sidebar/{files,review,terminal}`、`command-palette/`、`chat/composer/`：Fish 先实现只读文件树+文本/图片预览、git 变更/diff 面板、⌘K 命令面板（页面/设置深链/会话/动作）、Composer 斜杠命令/@ 引用/拖拽附件。
- 尚未实现：流式/工具卡片/审批、持久终端、Review churn/ship、Browser/HTML 预览、语音、队列/steer。

## 19. r23 借鉴 Hermes 桌面端的流式对话/工具卡片/审批

- 参考 Hermes `chat/composer` 的流式/停止/队列、工具调用展示、`shell/approval-mode-menu` 的审批交互：Fish 用后台 turn job + 轮询事件实现流式文本、推理、工具卡片、审批允许/拒绝、中断停止。
- 尚未实现：消息队列/steer UI（后端有 /steer；UI 仍为单条发送）、持久终端、Review churn/ship、Browser 预览。

## 20. r23b SSE 直连

- 桌面端不再轮询 /runs/{id}，改为 GET /api/v1/runs/{id}/stream SSE 直读（URLSession.bytes），事件帧 update/done/keepalive；后续工具卡片/审批/流式文本更新全部由 SSE push 驱动。

## 21. r24 借鉴 Hermes 的持久终端/队列/外观键位

- 参考 Hermes `right-sidebar/terminal/`：Fish 右侧面板新增持久 PTY 终端（多实例管理保留在 manager，当前 UI 单会话 + 重启/关闭/中断/清空/增量输出）。
- 参考 Hermes Composer 队列/steer 与 settings appearance/keybinds：Fish 增加生成中 steer 排队，以及主题/字号/界面模式/命令面板快捷键设置页。
- 尚未实现：多终端 tab/侧栏列表、终端 resize 拖拽、完整键位自定义（目前仅命令面板快捷键可选）、Routines/资源库/MCP 升级、多窗口/语音。

## 22. r25 例行任务模板/日志详情与资源库搜索预览

- 参考 Hermes Routines 模板与运行记录详情：Fish 例行任务页新增内置模板卡片与完整日志展开；后端提供模板列表/模板创建和单条执行详情。
- 参考 Hermes 资源库搜索与预览：Fish 资源库后端支持 q 搜索与安全预览（工作区相对路径），桌面端提供预览 sheet 与匹配计数；同时收紧路径边界（避免读取工作区外目录）。
- 尚未实现：模板自定义保存/编辑、日志分页、资源库语义搜索/缩略图缓存、多窗口/语音、MCP 工具集与日志、完整键位自定义。

## 23. r26 MCP 工具集与活动日志

- 参考 Hermes MCP 管理的工具集/日志视图：Fish MCP 页面现在可按服务器发现全部工具、显示过滤结果（允许/已过滤），可编辑 include/exclude 并保存，底部展示最近 MCP 活动（添加/测试/工具发现/工具调用/过滤更新）。
- 日志做密钥脱敏；运行时工具调用由 FishRuntime 注入 McpLogStore 记录。
- 尚未实现：MCP 日志分页/导出、OAuth 认证流程、远程 HTTP MCP 真实 E2E、服务器编辑（仅添加/删除/启停/过滤）。

## 24. r27 技能详情与 Git 安装入口

- 参考 Hermes 技能 progressive disclosure（SKILL.md → linked references/scripts）：Fish 技能页新增详情 sheet，展示元数据、SKILL.md 与文件清单，并可查看关联文件（200 KB 截断、路径越界保护）。
- 工具栏补齐 Git URL/本地路径直接安装入口（后端原本支持 Git/URL/zip/目录，UI 之前只有文件夹/zip 选择）。
- 尚未实现：技能在线搜索 Tap 深度过滤、技能编辑/新建、插件市场、技能文件全文搜索、多终端 tabs、完整键位自定义。

## 25. r28 多终端分页

- 参考 Hermes 多终端标签：Fish 终端面板新增横向标签条、每标签独立 PTY 会话与增量输出、新建/切换/关闭（右键或顶部关闭当前）、重启保留标题；所有标签并行轮询，后台仍由 TerminalManager 管理多会话。
- 尚未实现：标签拖拽排序/重命名、分屏、终端搜索、终端历史持久化跨重启、最大 8 会话的 UI 提示。

## 26. r29 终端拖拽/分屏/重命名

- 参考 Hermes 终端交互：标签支持拖拽排序；支持左右并排分屏显示两个独立会话（各自输出/输入与选择菜单）；标签支持重命名（铅笔按钮/右键菜单 + 内联编辑条）。
- 尚未实现：分屏拖拽调整比例与上下分屏、标签拖拽时的插入位置高亮、跨应用重启恢复标签/分屏布局、标签重命名持久化。

## 27. r30 响应式布局与双向滚动

- 参考 Hermes 桌面在窗口缩放/大字号下的自适应：页头自动堆叠、工具栏横向滚动、页面内容双向滚动、聊天气泡与分栏按宽度缩放、终端分屏在窄宽自动上下布局。
- 窗口最小 920×620；在 100%/85%/125% 字体缩放下逐页切换无窗口尺寸漂移。
- 尚未实现：分栏拖拽比例、响应式字体自动缩放（字体只按设置缩放）、表格列自适应隐藏、触控板手势缩放。

## 28. r31 右侧边栏拖拽与终端 UTF-8

- 参考 Hermes 桌面可拖拽分栏：右侧边栏分割条支持左右拖拽、悬停光标/高亮、动态 clamp、宽度持久化与右键恢复默认。
- 终端可读性：增量 UTF-8 解码修复中文分块乱码；强制 UTF-8 locale；ANSI/控制码过滤与 CR 行覆盖，中文输入/输出清晰。
- 尚未实现：终端彩色 ANSI 渲染（当前转纯文本）、分栏比例拖拽动画/双击复位手势、终端搜索/历史持久化。

## 29. r32 隐藏标题与直接终端

- 对齐 Hermes 桌面隐藏标题栏：macOS 窗口 title 隐藏/透明/空字符串 + SwiftUI navigationTitle("")；左侧品牌保留。
- 右侧终端直接输入：NSTextView 交互式终端面板、完整键位映射（Enter/Backspace/Tab/Esc/方向/Page/Home/End/F 键/Ctrl-C 等）、粘贴、自动滚底、PTY resize；移除底部输入框与发送按钮。
- 尚未实现：完整 ANSI 彩色/光标定位渲染（当前输出为清洗后的纯文本）、输入法逐字组合（可粘贴中文）、全屏 TUI（vim/top 等）原生渲染、终端会话跨重启恢复。

## 30. r33 对话页标题对齐

- 其它页面主区域标题使用 PageHeader（FishFont.display 30pt bold + 18/12 padding + ViewThatFits）；对话页标题统一为同字号/字重/内边距和位置，标题菜单保留切换会话；工作区/智能体菜单作为副标题行。
- 未做额外交互变化，仅视觉与布局对齐。

## 31. r34 端到端测试

- 对整套平台做隔离 E2E：CLI/平台命令、Desktop HTTP API + SSE、核心工具/权限/审批/压缩/子代理/MCP、原生桌面 AX 页面与交互；详见 docs/E2E_REPORT_R34.md。
