# 四家 Harness 架构研究报告（2026-12）

> 来源：Hermes 本地源码 `/Users/yuwang/.hermes/hermes-agent`；OpenAI Codex CLI 开源仓库及社区架构拆解；Claude Code 官方文档
> （code.claude.com/docs）；DeepSeek Harness SDK 公开文档（github.com/deepseek-ai/deepseek-harness）。

## 1. Hermes Agent（Nous Research，Python）

| 维度 | 实现事实 |
|---|---|
| 循环 | `run_agent.py` 是 `AIAgent` 门面，`agent/conversation_loop.py` 驱动单轮；系统提示在会话内字节稳定，唯一破缓存点是压缩；动态注入走 user 消息/工具结果。 |
| 工具 | `tools/registry.py` 单注册表；`tools/*.py` 导入即 `register()`；`tools/toolsets.py` 按平台启停；`tools/calls.py` 串参数修复→中间件→审批→执行→清洗→钩子；agent 级工具（todo/memory/session_search/delegate）由循环前置拦截。 |
| 技能 | 三级渐进披露 `skills_list → skill_view → skill_view(path)`；`skill_manage` 支持增改/支持文件/linter；curator 只维护自建技能。 |
| 记忆 | `MEMORY.md` 2200 字符 + `USER.md` 1375 字符硬预算；系统提示冻结快照；超限报错要求同批删改+新增；写入过威胁扫描。 |
| 子代理 | 新会话 + 独立 task_id；继承父工具集减去 leaf 禁用项（delegate/clarify/memory/send_message/cron）；`max_spawn_depth`；默认 10 并发；默认后台，完成队列回注。 |
| 网关/Profile | 一个 `AIAgent` 服务 CLI/TUI/Desktop/ACP/gateway；25+ 平台适配器为插件；多 profile 通过 `get_hermes_home()` 上下文绑定；secret scope 失败关闭。 |
| 会话/压缩 | SQLite+FTS5 + `session_search`；压缩以 `parent_session_id` 成谱系；两层压缩（85%/50%）先剪旧结果再摘要、保头尾；`trajectory_compressor` 离线同法。 |
| 插件/钩子 | 目录 + entry point 发现；`ctx` 注册 tools/hooks/CLI/语言包；tool/llm/session 生命周期钩子；可 host 进程隔离。 |
| 审批/安全 | `approval/gate.py` 会话批准/yolo/白名单/拒绝熔断；hardline 阻断；smart 审批用辅助 LLM 防注入；file_safety 纵深防御。 |

**借鉴**：缓存优先的提示稳定性；窄腰核心 + 边缘扩展；冻结记忆 + 硬预算 + 两层压缩 + FTS 回溯；渐进披露技能并允许自管理（带 linter/审批）；多 profile 的 secret 隔离与子代理深度限制。
**代价**：压缩有损且是唯一缓存破坏点；多 profile 单进程 env/全局态易出错；后台子代理不持久化。

## 2. OpenAI Codex CLI（Rust，Apache-2.0）

| 维度 | 实现事实 |
|---|---|
| 分层 | 单个 Rust 二进制（约 97–154 个 crate），npm 仅启动器；TUI 是瘦客户端，引擎在 app-server 之后。 |
| 协议缝 | `Thread.submit(Op)` / `next_event() -> Event` 双队列：Submission Queue 串行接入，Event Queue 广播；TUI、`exec`、IDE、app-server 共用同一事件流；Thread→Turn→Item，`TurnContext` 每轮冻结。 |
| 循环 | `run_turn()` 单循环、条件驱动（无 max_turns 计数上限）；steering 在采样间并入；compaction 多后端（保留 AGENTS.md/环境块）；hook 按 hash 钉信任；中断先写 marker 再 `TurnAborted`。 |
| 工具表 | 仅 shell(`exec_command`) + `apply_patch`（freeform），无内建 read_file/write_file/grep；读走 shell、搜走 rg——因为沙箱必须看到一切；patch 用 `@@` 语义锚点 + 模糊匹配。 |
| 四层安全 | ① execpolicy Starlark `.rules`（`prefix_rule allow\|prompt\|forbidden`，取最严）；② permission profile（fs read/write/deny、network.domains，仅允许收紧）；③ OS 沙箱（macOS Seatbelt 从 `deny default` 起步，Linux bwrap+landlock+seccomp，Windows restricted token）；④ loopback 出口代理（allowlist、逐请求审批）。 |
| 审批 | `ToolOrchestrator`：审批→沙箱→执行→`SandboxDenied` 时去沙箱重试一次；policy：on-request/never（+granular）。 |
| 扩展 | MCP 双向；plugin 聚合 mcp/skill/hooks；skill=SKILL.md；code_mode 用 V8 编排工具。 |
| 多代理 | v2：`spawn_agent`/`send_message`/`wait_agent`/`resume`/`interrupt` + LRU 准入；Guardian(auto_review) 在 fork 会话上出严格 JSON（risk/authorization/allow\|deny/rationale），fail-closed，transcript 视为不可信证据。 |
| 协议 | app-server JSON-RPC（stdio/unix/ws），Rust 单源生成 TS 类型；`exec` 输出 JSONL。 |
| 持久化 | rollout JSONL + SQLite 索引；resume 重建；fork/rollback。 |

**借鉴**：协议缝（多端共引擎、事件流类型单源）；小工具表 + 锚点 patch；沙箱失败升权重试；Guardian fail-closed 自动评审；上下文工程（护缓存、压缩保上下文、中断标记）。
**代价**：crate 数量与多套 compaction/多代理版本维护贵；审批/LLM 评审增延迟且非确定；前缀规则遇 `python -c` 可绕；原生 read_file 会绕开 execpolicy 的哲学约束需明确取舍。

## 3. Claude Code（Anthropic，闭源 + Agent SDK 文档）

| 维度 | 实现事实 |
|---|---|
| 循环 | gather context → take action → verify results，直到无工具调用；可随时打断。 |
| 记忆 | CLAUDE.md 按 managed → user → project → local 由广到窄加载；子目录规则懒加载；auto memory 属上下文非强制。 |
| 压缩 | 接近窗口自动 compact；SDK 发 `compact_boundary`；压缩后重载系统提示、CLAUDE.md、auto memory、技能描述；SessionStart hook 可回注。 |
| Hooks | 生命周期事件矩阵：SessionStart / UserPromptSubmit / PreToolUse / PostToolUse / PostToolUseFailure / PermissionRequest / PermissionDenied / PreCompact / Stop / SubagentStart / SubagentStop；stdin JSON + 退出码决策；支持 command/http/mcp/prompt/agent 五类处理器。 |
| Skills | `SKILL.md` = frontmatter + 正文；启动仅载 name/description，调用才载正文；可被 subagent 预载全文；子代理/技能可内联定义 hooks。 |
| Subagent | 非 fork = 新上下文 + 定义文件（tools 白名单、model、skills）；fork = 继承历史与工具、共享 prompt cache、不可再生 fork；内建 Explore/Plan/general-purpose。 |
| 权限 | 多模式（default/acceptEdits/plan/auto/dontAsk/bypassPermissions）；规则 `deny > ask > allow` 首匹配；裸工具名 deny 移除工具；MCP 工具名 `mcp__<server>__<tool>`；由 harness 强制执行而非提示词。 |
| 扩展 | Slash commands、output styles、plugins、dynamic workflows（脚本编排多子代理）、跨会话消息。 |

**借鉴**：强制与上下文分层（hooks 确定性执行，skills 供模型解读）；渐进披露省 token；fork 复用 prompt cache；权限规则由 harness 执行；compact 后重载关键上下文。
**代价**：懒加载导致上下文难推断；hook 事件多、演进快；闭源实现细节不可审计。

## 4. DeepSeek Harness SDK（dsh，TypeScript，Cordis）

| 维度 | 实现事实 |
|---|---|
| 内核 | **一切皆插件**（含 agent loop）：Cordis context 提供服务 `ctx.<key>`、类型化事件、可逆 effect 注册；卸载即回滚；`inject` 声明依赖。 |
| 事件 | `emit` / `waterfall`（around-middleware，`next()`）/ `parallel` / `serial` / `bail`；`agent/*` 携带活 Agent handle，`session/*` 为持久事实，`tools/*`、`llm/*`、`system-prompt/*`、`fs/*`、`subagent/*` 分域。 |
| Profile/Bundle | profile 是有序层：bundle 列表 + 外部插件 + 用户 `cordis.patch.yml`；bundle 是可被上层 patch 的配置+代码发行格式；patch 按 id 整行替换。 |
| 会话 | 仅追加日志是唯一真相，"model-visible means logged"；`deriveMessages()` 投影历史；attempt 记录失败重试；JSONL 版本化 + migration；fork/resume 同源。 |
| 循环 | turn/step：每次普通 turn 认领一条队列消息，injection 不认领；pre-step / request / stream / tools/* 均为 waterfall，turn-stopping 可终止；`one-send-one-turn`。 |
| 工具管线 | pre-execute → 单调守卫 → execute → projectContent → post-execute → finalizeContent → result；parallel/exclusive 屏障；`tools/pre-execute` 可改写/拒绝。 |
| 隔离 | `ScopeKey = Agent 身份`：每个 agent 拥有 `agent.ctx`，注册覆盖同名全局、仅本 agent 可见、随销毁回滚；subagent 可设 persona/tool filter/maxDepth/delivery/outputSchema。 |
| 提示词 | 有序 `PromptSection`（增量或整段）→ system/message；`{{variable}}` 未解析即失败；`PromptContext` 为缓存安全动态上下文；dsh-system-prompt 拥有身份与人设。 |
| Agent handle | `send()/steer()/inject()/cancel()/whenIdle()`；caller/factory/handle 共担 dispose，所有 owner 等待同一个 awaited disposer。 |
| 压缩 | 可选能力脊：start/summary/end 加锁；摘要以 user/message + replace 落地，可重放。 |

**借鉴**：可替换/可逆/可重放统一于事件溯源；服务+事件+可逆注册的插件内核；作用域化 per-agent 上下文；工具管线中间件分段；订阅式能力事件解耦。
**代价**：概念多、上手门槛高；配置分层与迁移治理成本大；TS/Cordis 生态绑定。

## 5. 综合取舍（fish_harness 的设计输入）

1. **内核**：取 DeepSeek 的「服务 + 事件 + 可逆注册」最小内核；不引入外部框架，Python 标准库实现，保证可离线测试。
2. **协议缝**：取 Codex 的 Op/Event 双队列与 JSON-RPC app-server，CLI / exec JSONL / REPL 共享同一事件流。
3. **循环**：取 Codex 条件驱动 + Claude 的 gather/act/verify + Hermes 的缓存稳定提示与两层压缩。
4. **工具**：取 DeepSeek 分段管线 + Codex 小工具表与锚点 `apply_patch` + Hermes 的工具集启停与输出清洗。
5. **安全**：取 Codex 四层安全思想（规则 DSL → 权限模式 → OS 沙箱 → 网络禁令）+ Claude 的 harness 强制执行 + Codex Guardian fail-closed 自动评审；macOS 真实 Seatbelt，其他平台显式降级。
6. **扩展**：Hooks（Claude 事件矩阵 + Hermes 钩子）、Skills（Hermes 渐进披露 + 可自管理）、Memory（Hermes 硬预算冻结快照）、Subagent（Hermes 深度/工具过滤 + Claude fork 缓存复用 + DeepSeek 作用域隔离）、MCP（stdio JSON-RPC 客户端）。
7. **Profile/Bundle**：DeepSeek 分层 + Hermes 多 profile 隔离（独立 home 目录）。
