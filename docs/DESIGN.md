# fish_harness 设计方案（Design）

> 版本 0.1.0 · 2026-12-18 · 设计与实现同源（本文与 `src/fish_harness/` 一一对应）
> 四家架构研究见 `docs/RESEARCH.md`；独立评审见 `docs/REVIEW.md`。

## 1. 目标与非目标

**目标**：一个可运行、可测试、零第三方运行时依赖（Python ≥3.10 标准库）的 agent harness 平台，在架构层面完整吸收 Hermes、OpenAI Codex CLI、Claude Code、DeepSeek Harness 的核心机制：

| 来源 | 吸收的机制 |
|---|---|
| DeepSeek Harness (Cordis) | 「一切皆插件」的服务/事件/可逆注册内核；事件溯源会话；工具管线分段；`agent.ctx` 作用域隔离；有序 PromptSection；profile/bundle 分层 |
| OpenAI Codex CLI | `Op`/`Event` 双队列与 UI 无关引擎；JSON-RPC app-server；条件驱动 `run_turn`；`apply_patch` 锚点+模糊匹配；四层安全；`ToolOrchestrator` 审批-沙箱-执行；Guardian fail-closed |
| Claude Code | gather→act→verify 循环；hooks 生命周期矩阵；skills 渐进披露；subagent 隔离与工具过滤；权限模式 + `deny>ask>allow` 规则；`compact_boundary` 与压缩后重载 |
| Hermes Agent | 缓存稳定的系统提示；硬预算冻结记忆（MEMORY.md/USER.md）；两层压缩（剪枝+摘要）；`delegate_task` 深度/并发/后台回注；`skill_manage` 自管理技能；多 profile home 隔离 |

**非目标**：GUI/TUI 富界面、IM 网关适配器、远程执行、Linux/Windows 内核沙箱实现、商业模型凭据内置。

## 2. 总体架构

```
┌──────────────────────────── 前端 (frontends) ─────────────────────────────┐
│  CLI `fish run|exec|repl`        JSONL exec            JSON-RPC app-server  │
│         └──────────────┬───────────────┴──────────────────────┬───────────┘
│                        │ submit(Op) / next_event()/notif      │
│                 ┌──────▼───────────────────────────────────────▼─────┐
│                 │ Thread: Op 队列 + Event 队列（UI 无关）            │
│                 └──────┬───────────────────────────────▲───────────┘
│               ops      │                               │ events
│                 ┌──────▼───────────────────────────────┴───────────┐
│                 │ AgentLoop: turn/step, steering, compact, hooks   │
│                 └──┬──────────┬─────────────┬──────────────┬───────┘
│                    │          │             │              │
│          ┌─────────▼──┐ ┌─────▼──────┐ ┌────▼─────┐ ┌──────▼────────┐
│          │ Prompt     │ │ Providers  │ │ Tool     │ │ SessionLog    │
│          │ sections   │ │ mock/echo/ │ │ pipeline │ │ JSONL 事件流  │
│          │ +vars      │ │ openai     │ │ +registry│ │ 投影/分叉     │
│          └────────────┘ └────────────┘ └────┬─────┘ └───────────────┘
│                                             │
│   ┌────────────┬────────────┬───────────────┼─────────────┬─────────────┐
│   │ Permissions│  Sandbox   │ Hooks         │ Skills      │ Memory      │
│   │ 规则/审批  │  Seatbelt  │ 命令+进程内   │ SKILL.md    │ 硬预算冻结  │
│   │ Guardian   │  profile   │ 事件矩阵      │ 渐进披露    │ patch/remove│
│   └────────────┴────────────┴───────────────┴─────────────┴─────────────┘
│   ┌───────────────────────────┬───────────────────────────┬─────────────┐
│   │ Subagents (隔离/深度/后台)│ MCP client (stdio JSONRPC)│ Config      │
│   └───────────────────────────┴───────────────────────────┴─────────────┘
│   ┌──────────────────────────────────────────────────────────────────────┐
│   │ Kernel Context：services + events(emit/bail/serial/waterfall) + effects│
│   └──────────────────────────────────────────────────────────────────────┘
└───────────────────────────────────────────────────────────────────────────┘
```

## 3. 内核（`kernel.py`）

- **Context**：`provide(name, value)` 注册服务并返回 `Disposable`；`require/get/has` 解析（子作用域覆盖同名服务）。
- **事件**：
  - `emit(event, **payload)` 扇出；`bail` 首个非 None 胜出；`serial` 顺序执行；
  - `waterfall(event, value, **payload)` **around-middleware**：`handler(value, nxt, **payload)`，不调用 `nxt()` 即短路（拦截/改写）。
  - 子作用域事件先本地处理，再向父级冒泡（`StopPropagation` 可截断）；父事件不会下发给子作用域——实现 per-agent 隔离。
- **可逆注册**：`Disposable` 幂等；`ctx.plugin(name)` 上下文管理器在退出时回滚该作用域全部注册；`ctx.dispose()` 自底向上释放子作用域与 effect。
- **插件模型**：内置能力全部以「向 Context 注册」的方式装配，无特权内核；新增能力 = 注册工具/事件监听/提示段/服务。

## 4. 会话与协议（`session.py` / `thread.py` / `app_server.py`）

- **仅追加 JSONL 日志**是唯一真相（`"model-visible means logged"`）：`<home>/sessions/<session_id>.jsonl`，事件带单调 `seq` 与 UTC `ts`。
- **事件类型**：`session_created`、`turn_started`、`user_message`、`step_started`、`assistant_message`（含 `tool_calls`）、`tool_result`、`compaction`、`turn_completed`、`turn_aborted`、`steering_queued`、`error`、`thread_stopped`。
- **投影**：`SessionLog.messages()` 由日志投影出模型可见消息；遇到 `compaction` 事件时用摘要 user 消息替换之前历史（摘要后事件继续追加），支持任意时点重放。
- **resume / fork**：`SessionStore.open(id)` 重新读文件重建；`fork(id)` 复制事件到新文件并写 `parent_id`，与原会话完全隔离。
- **Thread（Codex 双队列）**：`submit(Op)` 入队（`UserInput/Steer/Interrupt/Compact/Shutdown`），引擎 `next_op()` 消费；`emit_event()` 同时写日志、推事件队列并广播 `thread/event`。`next_event()` 供任意前端拉取同一事件流。
- **app-server**：行分隔 JSON-RPC 2.0，`initialize`、`thread/start`、`thread/resume`、`thread/submit`、`thread/compact`、`thread/interrupt`、`thread/wait`、`thread/list`、`shutdown`；服务端 `thread/event` 通知推送全部事件。

## 5. 智能体循环（`loop.py`）

- **条件驱动**（无固定步数上限，安全阀 `max_steps=50`，可配）：`turn = 认领一条 UserInput`；`step = 一次模型请求 + 本轮工具执行`。
- 每步开始：消费 `steering`（写入用户消息事件）→ 视 token 预算自动压缩 → 构建消息（稳定 system + 日志投影）。
- 响应无工具调用 → `stop` hook 可改写 `stop_reason=stop_hook` → `turn_completed`；有工具调用 → `run_round`（只读并发、写/副作用串行）→ 每个结果写入 `tool_result` → 继续下一 step。
- 错误隔离：provider 异常 → `error` + `turn_aborted(reason=provider_error)`，线程继续存活。
- 压缩：`_maybe_auto_compact` 按 `context_window * auto_compact_threshold` 触发；`Compact` op 手动触发；均写 `compaction` 边界事件（含摘要、被摘要条数、剪枝工具结果数）。

## 6. 提示装配（`prompt.py`）

- 有序 `PromptSection(name, content, priority)`，按 `(priority, 插入序)` 输出；`{{variable}}` 严格解析，未知变量抛 `PromptError`（DeepSeek 语义）。
- 默认段：`identity(10)`、`environment(20)`、`guidelines(30)`、`memory(40)`、`skills(50)`、`project_instructions(60)`。
- 项目指令按 `FISH.md` → `AGENTS.md` 叠加；内存快照在会话创建时冻结并注入（Hermes 语义）；技能只注入索引（name + description），正文按需 `skill_view`。

## 7. 工具系统（`tools.py` / `builtin_tools.py` / `patch.py`）

- **注册表**：`Tool(name, description, parameters(JSON Schema), handler, toolset, read_only, requires_approval)`；`schemas(toolsets, denied)` 供模型与过滤。
- **管线**：参数必填校验 → `tools/pre-execute` waterfall（可改写/raise `ToolDenied` 拒绝对话）→ 权限判定 → 审批 → 执行（异常转错误结果）→ 密钥脱敏（`sk-*`、`gh*_`、`AKIA*`、`api_key/token/secret/password=...`）→ 截断（`max_output_chars`，头 2/3+尾 1/3+省略标记）→ `tools/post-execute` waterfall → `ToolOutcome`。
- **轮次调度**：`run_round` 对 `read_only` 工具用线程池并发，副作用工具保持串行；结果顺序与调用顺序一致（parallel/exclusive 屏障的轻量实现）。
- **内置工具**：`read_file`（行号）、`write_file`、`edit_file`（唯一匹配）、`apply_patch`、`shell`（经沙箱包装）、`glob`、`grep`。
- **`apply_patch`**：Codex 风格信封 `*** Begin Patch` / `*** Add File` / `*** Update File` / `*** Delete File`；`@@ 锚点` 定位 + 上下文/增删行；先精确匹配（忽略行尾空白），失败后 strip 级模糊匹配；显式 `@@` 锚点必须命中；多重匹配或找不到即 `PatchError`（fail-closed）；路径逃逸拒绝；`Add File` 目标已存在时拒绝覆盖。
- **agent 级工具**：`memory`、`skills_list`、`skill_view`、`skill_manage`、`delegate_task`（按角色与深度过滤）。

## 8. 安全（`permissions.py` / `sandbox.py`）

- **三档模式**：`read-only`（仅只读工具；禁写与 shell）、`workspace-write`（默认；写限于工作区，危险 shell 需审批）、`danger-full-access`。
- **硬守卫（不可被规则覆盖）**：敏感路径（`~/.ssh ~/.aws ~/.gnupg ~/.config` 读与写、`id_rsa/id_ed25519/authorized_keys/credentials/*.pem/*.key/*.p12`）、工作区外写、`read-only` 模式下的写与 shell、破坏性 shell 模式（`mkfs/dd if=/shutdown/reboot/...`）、引用敏感路径的 shell 命令、`apply_patch` 目标路径（逐条解析校验）。shell 命令的敏感路径检测做静态归一化：展开 `~`/`$HOME`/`${HOME}`、字面变量赋值、`$(echo ...)`/反引号简单替换、brace 展开，并对 glob 以工具 cwd 解析展开与模式探测；未解析的动态展开涉及 home/sensitive 时 fail-closed。OS 层（macOS Seatbelt）对敏感家目录追加 `(deny file-read* (subpath ...))`，即使策略层被绕过也无法读取。硬守卫先于规则执行，`allow` 规则无法取消。
- **规则 DSL**：`{"action": allow|ask|deny, "tool": glob, "pattern": glob/前缀}`；优先级 `deny > ask > allow`，同类按声明顺序首匹配；规则只能在硬守卫放行之上细化软基线。
- **默认 shell 策略**：正则识别 `rm` 的分裂/组合标志（`rm -rf`、`rm -r -f`、`rm --recursive --force`）；`sudo/git push/git reset --hard/curl/wget/chmod 777/npm publish` → ask；其余 allow。
- **路径守卫**：真实路径解析后必须位于工作区内（写）；`~/.ssh ~/.aws ~/.gnupg ~/.config` 写与 `id_rsa/id_ed25519/*.pem/*.key` 读一律 deny（即使 danger-full-access）。
- **审批**：`ApprovalGate` 在 `ask` 时调用回调（REPL 用 `make_approval_handler()` 打印动作并提示 `Allow? [y/N]`，默认 N）；run/exec 等非交互路径无回调 → fail-closed 拒绝。
- **Guardian**：`approval_policy="auto"` 时对 `ask` 做规则自动评审，危险模式与未知工具一律 deny（fail-closed）。
- **OS 沙箱**：macOS 用 `/usr/bin/sandbox-exec` + Seatbelt profile：`(deny default)`、`(allow process-exec*)`、`(allow file-read*)`、仅声明目录 `file-write*`、默认无网络（`allow_network` 才放行）；非 macOS 返回 `enforced=False` 并在输出中显式提示「仅策略门」。
- **hook 拦截**：事件矩阵全部触发：`session_start`（创建线程时）、`user_prompt_submit`（轮次开始时，可阻断）、`pre_tool_use` / `post_tool_use`（kernel waterfall，可拒绝或改写参数）、`pre_compact`、`stop`、`subagent_start` / `subagent_stop`。命令 hook 退出码 2 或 `{"decision":"block"}` 阻断；可选 `matcher`（正则字符串匹配 tool/args/text 等负载，或按字段正则映射）过滤触发；失败策略可配：`hook_failure_policy` 全局或每 hook `on_error`（`warn` 默认 / `block` / `ignore`）。
- **输出清洗顺序**：先脱敏（含 `sk-*`、`gh*_`、`AKIA*`、`key=value`、PEM 私钥块 `-----BEGIN ... PRIVATE KEY-----`、孤立 `-----...PRIVATE KEY-----` 行与长 base64 密钥材料行）再截断，避免密钥被截断边界切成两段而绕过脱敏。

## 9. 扩展能力

### 9.1 Hooks（`hooks.py`）
事件矩阵：`session_start`、`user_prompt_submit`、`pre_tool_use`、`post_tool_use`、`pre_compact`、`stop`、`subagent_start`、`subagent_stop`。命令 hook 从配置 `hooks` 与项目 `.fish_harness/hooks.json` 加载：stdin 收 JSON（含 event/cwd 与负载），exit 2 阻断，stdout JSON 支持 `decision/reason/context/modified_args`；进程内 `on(event, fn)` 注册；非零退出仅记录错误不阻断（避免误伤）；hook 异常不拖垮运行。

### 9.2 Skills（`skills.py`）
`SKILL.md` = frontmatter(`name/description/...`) + 正文；根目录解析顺序：项目 `.fish_harness/skills`（遮蔽）→ 用户 `<home>/skills`。渐进披露：`list()` 仅返回 name/description；`get()` 返回正文；`read_file()` 读取 `references/...` 并拒绝路径穿越；`save()/delete()` 管理技能（名称白名单正则）；`index_text()` 截断注入提示。

### 9.3 Memory（`memory.py`）
`<home>/memories/MEMORY.md`（默认 2200 字符）与 `USER.md`（1375 字符）；条目以 `\n§\n` 分隔；`apply(target, operations)` 原子批处理 `add/patch/remove`，最终长度超预算抛 `MemoryBudgetError` 且不落盘；`snapshot()` 首次调用后冻结（会话内稳定、护缓存），`refresh()` 显式刷新；写入用临时文件替换。

### 9.4 Compaction（`compaction.py`）
`estimate_tokens = Σ(max(1, len(content)//4)+4+工具参数)`；`should_compact(tokens, window, threshold)`；`compact(messages, provider, keep_recent)`：先剪枝旧工具结果（>200 字符 → `[pruned tool output]`），再把较早消息交给模型摘要（无 provider/失败时用确定性转录摘要兜底），返回 `CompactionResult(summary, kept, pruned_tool_results, summarized_messages, boundary)`；循环写 `compaction` 事件，投影据此重建上下文。

### 9.5 Subagents（`subagents.py`）
`SubagentManager(runtime)`：
- 深度：`depth = runtime.depth`（动态跟随）；`depth >= max_spawn_depth` 抛 `DepthLimitError`；子运行时 `depth+1`。
- 隔离：子 `Context.child()` 作用域 + 独立会话（`parent_id` 指向父会话）+ 独立 Thread/AgentLoop。
- 工具过滤：`scout`/`reviewer` 仅保留 `read_only` 工具；`tools` 白名单；永远移除 `ask_user`；到达最大深度移除 `delegate_task`。
- 角色人设：`worker` / `scout` / `reviewer` 独立提示段。
- **后台**：`spawn_async` 返回 `BackgroundHandle`（`done()/result(timeout)`）；`delegate(tasks, background)`；子代理末尾的 fenced JSON 会被解析为结构化结果（`summary/files/decisions/todos/verification`），回注同步/后台 `subagent_result` 事件（含结构化字段与 session_id/status）；超时如实标记 `status="timeout"`；`spawn-ledger.jsonl` 记录每次派生（id/goal/role/depth/parent/session/status）。

### 9.6 MCP（`mcp.py` + `mcp_oauth.py`）
行分隔 JSON-RPC 2.0 stdio 客户端（协议 2025-06-18）：`initialize → notifications/initialized → tools/list → tools/call`，并支持 `resources/list|read` 与 `prompts/list|get`；工具命名为 `mcp__<server>__<tool>`；`FishRuntime` 在首个 turn 通过 `ensure_mcp_ready()` 懒注册 MCP 工具（不阻塞运行时构造），`McpManager` 按 (server, spec, cwd, home) 复用带引用计数的共享客户端（最后一个 runtime 关闭时才回收子进程）。stderr 由读线程截断写入脱敏活动日志；HTTP 服务器支持 OAuth 2.1（PKCE 授权码 + refresh_token/client_credentials，令牌存 0600 `mcp_oauth.json`，401 自动刷新重试）。`close_all()` 释放引用。测试内置假 MCP 服务器覆盖真实进程往返、资源/提示词与 stderr 日志。

## 10. 配置与 Profile（`config.py`）

合并顺序（后者覆盖前者）：`DEFAULTS` → home 的 `bundles/*.json`（默认 `core` + 配置列出的）→ `home/config.json` → `profiles/<name>.json` → 项目 `bundles/*.json` → 项目 `.fish_harness/config.json` → 环境变量（`FISH_MODEL`、`FISH_PROVIDER`、`FISH_PERMISSION_MODE`、`FISH_APPROVAL_POLICY`、`FISH_CONTEXT_WINDOW`）。Home 由 `FISH_HARNESS_HOME` 或 `~/.fish_harness` 决定（Hermes 多 profile 隔离思路）。默认配置：`model=mock-model`、`provider=mock`、`context_window=128000`、`auto_compact_threshold=0.8`、`permission_mode=workspace-write`、`approval_policy=on-request`、`max_spawn_depth=3`、`max_output_chars=12000`、`memory_budgets={memory:2200,user:1375}`。

## 11. Provider 与运行时（`providers.py` / `agent.py`）

- `Provider.complete(messages, tools, model) -> ProviderResponse(text, tool_calls, usage)`；
  `MockProvider`（脚本列表或 callable，离线确定性）、`EchoProvider`（冒烟）、`OpenAICompatProvider`（`urllib` 调用 `/chat/completions`，工具转 OpenAI function 格式）。
- `FishRuntime` 装配：kernel、sessions、内置工具、permissions、pipeline、hooks、memory、skills、mcp、扩展工具；把 hooks 注册为 `tools/pre-execute` 与 `tools/post-execute` 中间件。
- `clone()` 为子代理创建共享权限/配置、独立 kernel 作用域与工具子集的新运行时。
- `FishAgent.create(...)` + `run(text)`：同步封装（启动 Thread、提交 `UserInput`、等待 idle、返回最后助手文本）。

## 12. CLI 与前端（`cli.py`）

`fish run|exec|repl|app-server|sessions|skills|doctor|init`；`./fish` 为零安装启动脚本；`--provider/--model/--permission-mode/--cwd/--home/--profile`；`exec` 输出 JSONL 事件（Codex `exec` 风格）；`repl` 支持 `/help /compact /skills /quit`；`app-server` 走 JSON-RPC stdio。

## 13. 关键设计权衡

| 决策 | 选择 | 理由 / 代价 |
|---|---|---|
| 语言与依赖 | Python 3.10+ 标准库 | 与 Hermes 生态一致、零安装、易测；代价：无编译期类型约束、沙箱仅 macOS（其余显式降级） |
| 内核 | 轻量 Cordis 子集 | 保留可逆注册/waterfall/作用域隔离；未做 TS 式类型事件与依赖注入图 |
| 工具表 | 保留 Hermes 细粒度文件工具 + Codex `apply_patch` | 模型友好、权限可按工具名精确判定；代价：read_file 等原生读工具需自行叠加路径/敏感文件守卫（已实现） |
| 安全默认 | fail-closed | 非交互无审批回调即拒绝 `ask`；Guardian 未知工具拒绝 |
| 沙箱 profile | 读放行、写白名单、网络默认关 | 实测 macOS Seatbelt 下窄读白名单会令 `/bin/sh` 崩溃（SIGABRT）；写与网络仍严格受限 |
| 压缩 | 剪枝 + 摘要 + 附录兜底 | 无 provider 也可用；摘要后历史不可逆（符合两家语义），日志保留原文可追溯 |
| 子代理 | 进程内线程 + 独立日志/作用域 | 简单可测；未做跨进程隔离与持久后台队列（Hermes 亦不跨重启） |
| MCP | 同步行协议客户端（2025-06-18）+ HTTP/OAuth | 覆盖 tools/resources/prompts、共享连接池、stderr 日志与 OAuth2.1；流式响应与超时中断仍有限 |

## 14. 测试策略

- `python3.11 -m unittest discover -s tests -v`：241 个用例，离线、零网络，覆盖内核、配置、会话/线程、补丁、权限/沙箱、工具管线、提示、压缩、循环、hooks、skills、memory、subagents、MCP（真实子进程）、app-server（JSON-RPC）、CLI（子进程）以及安全回归（test_fixes.py）。
- 每个任务包在 `.hermes/state/tdd/T1..T5/` 保留 RED（断言失败）与 GREEN（全部通过）的执行记录与源码快照，经 `green_contract_validator` schema v3 校验。
- 独立评审：两名评审者（派生 + 证据审计）与验收/质量判定见 `.hermes/state/reviews/`。

## 15. 演进路线

1. Linux 原生沙箱（bubblewrap + landlock + seccomp）与网络出口代理白名单。
2. MCP 双向（client + server）、resources/prompts、SSE/HTTP 传输。
3. 会话索引（SQLite FTS5）与 `session_search` 回溯。
4. 流式 provider（SSE）+ 增量事件。
5. fork 继承父会话历史的 subagent（Claude fork 模式，复用 prompt cache）。
6. 插件目录发现与 entry-point 加载；profile bundle 生态。
7. 富前端（TUI/Web）复用同一 JSON-RPC 事件流。

---

# v0.2 平台层（Hermes 等价核心能力）

在 v0.1 智能体内核（kernel/config/session/thread/loop/tools/patch/permissions/sandbox/hooks/skills/memory/compaction/subagents/mcp/app_server/cli）之上新增平台层模块，全部纯标准库：

```
settings.py     点路径配置读写 + ${VAR}/${env:VAR} 展开（config.json 原子写）
models.py       ProviderSpec / resolve_provider / FallbackProvider / list_models（custom:<name>）
profiles.py     ProfileManager：profile = 独立 home（profiles/<name>/），flag > FISH_PROFILE > active_profile > default
workspaces.py   WorkspaceStore(sqlite projects.db)：workspaces + workspace_folders + meta；resolve_path 最长前缀；partitions
agents.py       AgentStore(agents/<name>/agent.json + SOUL.md)；apply_agent_to_config / filter_registry / allowed_tool_names
conversations.py ConversationIndex(sessions.db)：conversations + messages + session_files(size:mtime 签名)；sync/search/stats
im.py           Message/SessionSource/build_session_key；BaseAdapter + Memory/FileQueue/Webhook(HTTP)；
                PairingStore（加盐 SHA-256、TTL、5 次限速、constant-time）；Gateway（授权、路由、排队、账本）
scheduler.py    parse_schedule/validate_cron/compute_next_run；CronStore(jobs.json+flock)；Scheduler(tick/executions.db/run_now)
skillhub.py     SkillHub：install(local/zip/url/tap)/update/uninstall/audit；lock.json；taps；safe_zip_extract/copy_local_safe
pluginsys.py    parse_simple_yaml/load_manifest；PluginContext(register_tool/hook/command/skill/on_unload)；PluginManager
mcp.py(扩展)    sanitize_tool_name；HttpMcpClient；McpManager(enabled/include/exclude/errors/test_server/list_servers)
webui.py        ConsoleServer：单页 HTML + JSON API + chat
```

## v0.2 关键流程

### 配置与 Provider 解析
`load_config`: DEFAULTS → home bundles → home config.json（先做 env 展开）→ project bundles/config → env 覆盖。`make_provider(config)`：若 `fallback_providers` 非空则构建 `FallbackProvider(primary, fallback...)`，每个条目按 `config.update(entry)` 合并后解析；`resolve_provider` 支持 mock/echo/openai/openai-compatible/`custom:<name>`/命名 provider，`key_env`/`api_key_env` 只存变量名，缺失 base_url 或未知 provider 抛 ValueError。

### Profile 隔离
`cli._resolve` 用 `profiles.resolve_home(base_home, --profile, env)` 决定 home；所有命令（config/model/agent/sessions/gateway/cron/skills/plugins/mcp/desktop）都基于解析后的 home，因此配置、会话、技能、插件、cron、gateway 状态天然隔离。load_config 保留旧 `profiles/<name>.json` 覆盖兼容。

### 工作区与 Agent
工作区主路径 + folders 构成分区，`resolve_path` 选最长前缀；`partitions()` 输出 primary/folder 角色。`FishRuntime(agent=...)`：加载 AgentSpec → `apply_agent_to_config`（model/provider/permission_mode）→ workspace 覆盖 cwd → 读 SOUL.md 作为 persona（prompt priority 5）→ SkillLibrary 仅暴露 spec.skills → 工具注册后 `filter_registry` 按 toolsets/disabled_tools 过滤（mcp__* 走 mcp toolset）。SessionStore.create 接受 `extra`（source/agent/workspace_id/title/provider）写入 session_created 事件，ConversationIndex 据此索引。

### 对话索引
会话 JSONL 仍是唯一真相；索引只是投影：`sync()` 对每个 `*.jsonl` 计算 `size:mtime_ns` 签名，变化则重投影 conversations 行与 messages 表；手动 title（title_source=manual）与 pinned/archived 不被覆盖。`search` 对 messages.content 做 LIKE（转义 %/_）返回片段；`fork` 调 SessionStore.fork 再索引；`delete` 同时删 JSONL 与索引行。

### IM 网关
消息流：adapter（Memory/FileQueue/Webhook）→ `Gateway.handle_message` → `build_session_key` → 同 key 串行（`_active` 集合；忙则进 `_pending[key]`，处理完顺序排空）→ 授权：allow_all / 白名单(user/chat/*) / 已配对 → allow；有白名单但不匹配 → ignore（静默）；无白名单 → pair（生成 6 位码，只存盐+哈希，TTL 600s，5 次失败锁死）→ 命令 `/new` 清路由、`/help` → runner（默认 FishRuntime echo/mock/providers，按 route 的 session_id 续跑）→ 分块发送（max_message_length）→ `gateway/delivery.jsonl` 记录 id/platform/chat/user/session/text_sha256/status/error/ts。路由持久化 `gateway/sessions.json`（原子替换）。

### 定时任务
`parse_schedule`: 字符串 `every 30m` / `15m` / `every 2 hours` → interval(minutes)；`in 10m` / ISO 时间 → once；5 段 cron（校验范围与步长）；`compute_next_run`: interval=after+分钟, once=run_at(>after), cron 窗口 5 年, cron 从 after+1min 起按天迭代（最多 5 年，覆盖闰年 2 月 29 日；每天内再按 hour/minute 匹配；dom/dow 同时受限用 OR，否则 AND；dow 0/7=周日）。`tick`: flock 非阻塞锁；到期作业先写回 next_run_at（或标记 completed）再执行——崩溃也不会重跑；执行：script → `/bin/sh -c`（60s 超时）；否则 agent prompt → FishRuntime。每次执行写 executions.db、`cron/output/<job>/<exec>.txt`，更新 last_status/error/failure_streak/repeat.completed。`run_now` 忽略调度；`pause/resume` 维护 state 与 next_run。

### 技能库
`install(source)`：fetch 到 `cache/skill-*` 暂存 → `safe_zip_extract`（条目数/总大小/单文件上限、拒绝 abs/../盘符/符号链接）或 `copy_local_safe`（拒绝符号链接、上限）或 HTTP 下载（2MB 上限，zip 或 SKILL.md）→ `_guard_scan`（拒 .env/.pem/.key/.p12 与私钥块）→ frontmatter 取名/校验 → 复制到 skills/<name> → `_hash_tree`（sha256 over sorted relpath+filehash）→ lock.json 记录 source/identifier/install_path/content_hash/files/version。taps：taps.json 存本地目录/索引 JSON 或 HTTP；`search` 合并已安装与所有 tap；`install_from_tap` 解析 `<tap>/index.json` 的 path/url 安装并把 source 记为 `tap:<tap>:<skill>`；`update` 复用 identifier 重装；`audit` 复核 hash 与文件缺失。

### 插件
`discover`: `<home>/plugins/<name>` 与 `<cwd>/.fish_harness/plugins/<name>`（项目覆盖用户）。`enabled`：disabled 中→False；enabled 非空→白名单；否则 True。`load`: 读 manifest（json 或 YAML 子集）→ spec_from_file_location 导入 `__init__.py`（临时加入 sys.path）→ `register(ctx)` → 记录 ledger（tool/hook/command/skill）；异常时 `_rollback` 逆序回收。`PluginContext`：register_tool → ToolRegistry；register_hook 包装 dict→HookResult（pre_tool_use 可 block）；register_command；register_skill 写入 `SkillLibrary.extra["plugin:<p>:<name>"]`；on_unload；data_dir=`plugin-data/<name>`。`unload` 逆序回调 + 回收注册。`install` 复用 safe_zip_extract/copy_local_safe，force 覆盖。

### MCP
`McpManager.register_tools`: 跳过 enabled=False；缺 command/url 记 errors；按 url 选 HttpMcpClient（JSON 或 SSE `data:` 响应，POST JSON-RPC）否则 stdio McpClient；initialize → tools/list → 过滤 include（fnmatch 白名单）/exclude → 注册 `sanitize_tool_name`（`mcp__<server>__<tool>`，非字母数字→`_`，>64 截断为前 55 + `_` + sha256 前 8）与 toolset `mcp-<server>`；异常只记 `errors[server]` 不中断其它服务器。`test_server` 临时连接返回 tools 列表。

### 控制台
`ConsoleServer`：GET `/` 单页 HTML（概览/会话/聊天，无外部资源）；GET `/api/{overview,sessions,agents,workspaces,cron,skills,plugins,mcp,gateway}`；POST `/api/chat`（复用 ConversationIndex + FishRuntime，source=desktop）、`/api/sessions`、`/api/agents`、`/api/workspaces`（201）。app-server 增加对应只读方法，与 console 共用管理器。

### 原生 macOS Desktop App（r3）

- 形态：`desktop/` 下的 SwiftUI + AppKit 源码（`FishHarnessApp.swift` 应用入口/AppModel/后端生命周期/`--smoke`；`Models.swift` Codable 模型与 `JSONValue`；`APIClient.swift` async/await REST 客户端；`Views.swift` Overview/Chat/Sessions/Agents；`Views2.swift` Workspaces/Cron/Skills/Plugins/MCP/Models/Profiles/Gateway/Config），由 `scripts/build_desktop_app.sh` 编译为 `dist/FishHarness.app`（Info.plist：`com.fishharness.desktop`、`LSMinimumSystemVersion 13.0`、`0.2.0`；`AppIcon.icns` 由 `desktop/tools/make_icon.swift` 生成；`Contents/Resources/fish_harness/src` 内嵌后端源码并 `codesign --sign -` 临时签名）。
- 后端连接：AppModel 启动时定位 Python（`FISH_PYTHON` 或 `/opt/homebrew/bin/python3.11` 等候选），以 `PYTHONPATH=<resources>/fish_harness/src` 运行 `-m fish_harness.desktop_backend --home … --cwd … --port 0`，从 stdout 读取 `FISH_CONSOLE_PORT=<port>` 后把 `APIClient.baseURL` 指向 `http://127.0.0.1:<port>/api/v1`；默认 home `~/.fish_harness`（`FISH_HARNESS_HOME`），cwd 默认 `~/fish_harness`（`FISH_DESKTOP_CWD`）。`NSApplication.willTerminateNotification` 时终止子进程。
- API v1：`desktop_api.py` 提供 `/overview`、`/doctor`、`/chat`、`/sessions`（列表/搜索/新建/详情/rename/pin/archive/fork/delete/chat）、`/agents`（CRUD/use/clear-active）、`/workspaces`（CRUD/use/folders/resolve）、`/cron`（CRUD/pause/resume/run/logs）、`/skills`（列表/搜索/install/update/uninstall/audit/taps/tap install）、`/plugins`（列表/详情/install/enable/disable/remove）、`/mcp`（列表/add/enable/disable/test/remove）、`/models`+`/models/set`、`/providers`、`/profiles`（CRUD/use）、`/gateway`+`/gateway/pair-approve`、`/config`+`set/unset`。状态码约定：创建 201、冲突 409、未找到 404、越界/非法 400。审批/拒绝等错误以 `{"error": "..."}` 返回。
- 状态管理：因命令行工具链（仅 CLT）缺少 SwiftUI 宏插件，视图状态统一采用 `ObservableObject` + `@StateObject`/`@Published`（未用 `@State` 宏），`@EnvironmentObject` 共享 `AppModel`；`--smoke` 不初始化 GUI，直接跑后端 + overview + chat 并输出 `SMOKE_OK {json}`。
- 界面：NavigationSplitView 侧栏（Backend 状态灯 + 刷新）+ 13 个功能页；所有写操作后调用 `refreshAll()` 更新概览计数与列表；错误统一顶部 ErrorBanner，操作反馈用 alert。

## v0.2 安全考虑

- 外部来源（zip/目录/URL/插件）统一经过路径穿越、符号链接、条目数/大小上限、私钥/敏感文件名扫描；失败即拒绝，不留半成品目录（暂存目录 finally 清理）。
- 配对码只存加盐 SHA-256，常量时间比较，TTL 与尝试上限；有白名单时对陌生人静默，避免暴露存在性。
- Gateway 路由/账本/定时任务输出均为 home 内数据文件，原子替换写；cron tick 用 flock 防并发双跑；先推进 next_run 再执行保证至多一次。
- Plugin 加载失败自动回滚已注册项；unload 逆序执行并回收工具/hook/命令/技能。
- 配置中的密钥通过 `key_env` 引用，`${VAR}` 未解析时保留字面量而不是猜测。

## v0.2 权衡与后续

- 进程内插件、无每插件虚拟环境、无真实 IM SDK（HTTP/文件/内存适配器可插拔），换取零依赖与可离线测试。
- cron 用逐分钟匹配（最多 366 天），简单可靠；更高频需求可换位运算。
- 搜索为 LIKE 匹配；数据量增长后可加 FTS5。
- 控制台是单一 HTML + JSON API，无 Electron 壳；原生桌面端为 SwiftUI `FishHarness.app`（见上），两者共用同一 `/api` 语义与桌面后端；后续可增加托盘、多主题、自动更新与代码签名/公证。


## v0.2 评审修复（T17）

- 删除操作路径安全：`ConversationIndex.delete` 复用 `SessionStore._path` 校验；`SkillHub.uninstall` 与 `PluginManager.remove` 先按名称正则校验，非法名称返回 False 且不触碰文件系统（CLI 返回非零）。
- `ProfileManager.delete(force=True)` 删除前记录是否活动 profile，删除后清理 `active_profile`，避免后续命令 KeyError。
- 控制台：会话标题改用 DOM `textContent`（移除 innerHTML 注入面）；支持 `token`（`--token` 或 `FISH_CONSOLE_TOKEN`，校验 `X-Fish-Token` 头或 `/login` 签发的 HttpOnly SameSite=Strict 会话 cookie，拒绝 `?token=`）；非回环绑定而无 token 时拒绝启动；`?all=0` 正确视为不包含归档。
- 调度：interval 的 display 不再出现 `every every`；cron 采用日期迭代 + 5 年窗口，合法闰年表达式 `0 0 29 2 *` 可正确落到 2028-02-29。
- MCP trust 强制：`trust=deny` 不注册工具并记录 errors；`trust=prompt`（及未知值，失败关闭）每次调用需经 `ApprovalGate`（无 approver/拒绝则 ToolDenied）；`full` 直通。
- 配对码：生成与校验前清理过期 pending 条目。
- AgentStore 校验 toolset 名（仅 file/shell/skills/memory/agent/mcp）；全局 `--profile` 可写在子命令前（子解析器用 SUPPRESS 保留全局值）。
- 证据链：补录 T10 GREEN 包，T7/T8/T10/T17 GREEN 重新绑定当前测试快照；`tdd.json` 指向 T17（RED 15 个断言失败 → GREEN 241/241）。

## v0.3 对话上下文管理 v2 与技能学习闭环（r4）

### 上下文引擎（context.py）
- `ContextPolicy`（`from_config`）：context_window / auto_compact_threshold / context_tail_ratio（默认 0.25）/ min_tail_messages / prune_tool_min_chars（400）/ prune_keep_recent_tools（2）/ max_summary_chars（6000）/ max_input_chars（24000）/ max_compactions_per_turn（1）。`tail_budget_tokens() = max(64, window * ratio)`。
- `split_tail`：从最新消息向前累计 token 预算；始终保留当前用户请求；若尾部以 tool 消息开头则把其 assistant tool_call 消息一并纳入；summary 消息永远进入 older（滚动摘要头部）。
- `prune_tool_outputs`：对 older 中超过阈值的旧 tool 输出做确定性替换（保留最近 N 条与头部 160 字符），不修改原对象。
- `build_summary_messages`：结构化摘要 system 提示（Goal/Constraints & Preferences/Decisions/Files & Paths/Commands & Results/Errors & Fixes/Open Tasks/Verbatim User Requests；要求区分已验证事实与未验证假设、逐字保留用户请求、合并旧 summary、不臆造）+ user 载荷（旧 summary、压缩转录（截断 max_input_chars）、逐字请求、路径/工具锚点、尾部当前请求、附加指令）。
- `summarize_older`：provider 调用失败或为空时回退 `_deterministic_digest`（当前请求、工具、路径、最近用户请求与上下文）；附加 instructions；`_cap_summary` 截断时保留截断标记与指令后缀。
- `staged_compact`：返回 `CompactionOutcome(summary, tail, summarized_messages, pruned_tool_results, tokens_before, tokens_after, boundary, merged_previous)`；older 为空或仅旧 summary 时 no-op。
- `context_report`：供 `fish context` 与 FishRuntime.context_report 使用，输出 policy、history tokens/messages、prompt sections 字符/token、skills index/memory snapshot 字符数、last_compaction、total_tokens、ratio。

### 会话投影与循环
- `SessionLog.messages()` 的 compaction 事件支持 `tail`（消息 dict 列表，`Message.from_dict` 兼容 OpenAI function 格式与扁平格式）；旧事件无 tail 仍折叠为单条 summary。追加新事件在 tail 之后继续投影。
- `AgentLoop` 在 `context_engine == "staged"` 时调用 `staged_compact`，事件含 `engine="staged"`、`tail`、`tokens_before/after`、`merged_previous`、`instructions`；每 turn 压缩次数受 `max_compactions_per_turn` 限制；`pre_compact`/`post_compact` hooks。未设置 `context_engine` 的直接 AgentLoop 调用保持 legacy `compact()` 行为（既有测试兼容）。
- `config.DEFAULTS` 默认 `context_engine="staged"`，并带 tail ratio、pruning、summary/input 上限、max_compactions 与 curator 配置。

### 会话检索与记忆
- `FishRuntime` 注册 `session_search` 工具（read_only）：`query` 跨会话检索（ConversationIndex.search 命中片段）；`session_id` 读取该会话消息（可选 query 过滤）；均无则返回最近会话列表。
- `FishRuntime.context_report(session_id)`：复用 default_sections 计算分段大小与记忆/技能索引大小，并附带最近 compaction 事件摘要。
- 记忆快照仍在 `create_thread` 时冻结注入；compaction 事件与消息投影不触碰记忆存储。

### 技能学习（learning.py）
- `validate_skill`：名称正则、描述单行 ≤60 字符句号结尾、禁营销词、正文非空。`authoring_guidelines` 与 `build_learn_prompt` 承载 /learn 指令（收集来源、检查既有技能避免重复、references/ 长文、related_skills）。
- `SkillLedger`（`<home>/skills/.usage.json`）：record_save（created_by/session/version/related_skills/时间）、record_use（views/last_used/last_session）、pin、set_state、record_archive；原子写。
- `SkillCurator`：`apply_transitions` 按 last_used/created 闲置天数把被托管技能 active→stale→archived（pinned/archived 跳过；归档移动到 root/.archive/<name>[-ts]，永不删除，ledger 记 archive_path）；`maybe_run` 按 interval_hours（默认 168h）节流并写 `.curator_state.json`；`proposals` 用描述词 Jaccard≥0.6 生成合并建议并写 `.curator_proposals.json`。
- `merge_skills`：把 secondary 正文以 "## Merged from <secondary>" 追加进 primary，更新 related_skills 与元数据，归档 secondary（可恢复）。
- `LearningJournal`：`learning/events.jsonl` 记录 turn（user_text/outcome/tools_used/files_touched/errors/summary/signature）；重复完成且工具数≥3 的工作流生成候选（`learning/candidates.json`，保留 accepted/dismissed 状态）；`accept` 生成规范草稿技能（When to use/Procedure/Files/Pitfalls/Verification）并写 ledger（created_by=learned）；`graph` 产出 skill/memory 节点与 related/词汇重叠边。
- Runtime 接线：`FishRuntime._observe_event` 订阅 `thread/event` 聚合每 turn 的用户文本、工具序列与错误数，turn_completed/aborted 时写 journal 并在存在被托管技能时调用 `curator.maybe_run()`；`skill_view` 记 usage；`skill_manage` 强制规范校验并写 author/version/created_by/related_skills 与 ledger；`learn_with_agent` 运行 /learn 提示。
- CLI：`fish learn <topic> [--from SRC ...] [--dry-run]`；`fish learning list|show|accept|dismiss|graph|journal [--json]`；`fish skills curator|proposals|merge|pin|unpin|state`；`fish context [--session ID] [--json]`。

## v0.4 上下文边界重建与运行时韧性（r5，P0/P1 借鉴落地）

- 窗口与预警：`context.resolve_context_window`（内置模型目录 + `model_context_windows` 覆盖 + `effective_context_window` 上限）；`ContextPolicy.from_config` 使用解析窗口并新增 `min_reduction`；`AgentLoop._check_context_warning` 按 `context_warning_thresholds` 每阈值每线程发一次 `context_warning`。
- `RuntimePromptBuilder`（agent.py）：初始化与 `rebuild()` 组合 `default_sections`（新增 goal/git_status/repo_map 段）；`rebuild` 重读项目指令、重扫技能索引、按 `memory_refresh_on_compact` 刷新记忆快照、抓取 `git_status_snapshot` 与 `build_repo_map`；`render` 每次读取 GoalStore 以反映最新任务清单。`AgentLoop.do_compact` 在压缩后调用 `prompt_builder.rebuild()`。
- `goals.GoalStore`：`<home>/goals/<session>.md`（`# Goal` + `## Tasks` checkbox 列表），`set_goal/add_task/complete_task/state/read`；`goal` 工具（set/add/done/show，toolset agent）写该文件；提示词注入 `## Persistent goal and tasks`。
- `repomap.build_repo_map`：stdlib ast 提取 class/def 签名，按被 import 次数排序，忽略 `.git/node_modules/__pycache__/...`，按 `budget_tokens*4` 字符预算截断；`fish map` CLI。
- 压缩韧性（loop.py）：`Compact.force` 手动强制压缩（tail 预算取 `compact_force_tail_ratio × tokens_before`）；`compact_instructions` 并入每次压缩指令；staged 事件新增 `forgotten_seqs`（older 非摘要消息 seq）、`reduction`、`thrashed`；`compaction_min_reduction` 以下发 `compaction_thrashed` 并令本 turn 停止自动压缩；`summarize_older` provider 异常先半量 `max_input_chars` 重试一次再回退 digest；`is_context_overflow` 命中 provider 报错时发 `context_overflow_recovery`、强制压缩并重试一次（`overflow_recovery_retries`）。
- 审计序列：`Message.seq` 由 SessionLog 投影写入（compaction tail 保留），`to_dict/from_dict` 往返保序。
- 大输出落盘（tools.ToolPipeline.run）：redact 后、truncate 前，成功且超 `artifact_threshold_chars` 的输出写入 `config["artifact_dir"]/<call_id>.txt`，返回 `head + [output saved to path (N chars); use read_file to inspect]`；FishRuntime 设默认 `artifact_dir=<home>/artifacts/<session|adhoc>` 与 spill 默认开启；直接 ToolPipeline 调用无 artifact_dir 时不触发（兼容既有截断测试）。
- CLI/桌面：`fish compact --session --instructions [--json]`、`fish map [--tokens] [--json]`、REPL `/compact [focus]`；desktop `POST /api/v1/sessions/{id}/compact`、`GET /api/v1/context?session=`，Swift `APIClient.compactSession/contextReport` 与 Chat 头部 Compact 按钮。

## v0.5 Hermes Desktop 配置体验与目录/配置导入（r6）

- 目录：`scripts/build_hermes_catalog.py` 读取 Hermes `models_dev_cache.json` + `HERMES_OVERLAYS`，生成 `src/fish_harness/data/hermes_catalog.json.gz`（338 providers / 10248 models；模型保留 name/context/output/tool_call/reasoning/attachment/cost，provider 保留 api/doc/env/transport/auth_type/base_url_env_var/is_aggregator）。`hermes_catalog.py` 提供 `load_catalog/get_provider/provider_models/list_providers/search_catalog`（gzip 懒加载，进程内缓存）。
- 导入：`hermes_import.import_hermes` 支持 PyYAML（缺失时回退内置 mini YAML 子集解析器），归一化 Hermes providers（`base_url`/`api`、`models` dict/list、`key_env`、`default_model`/`model`、`api_mode`/`transport`→fish `chat_completions` 等），映射 `model.default/provider`（`custom:x`→`x`，目录中存在的内置供应商自动生成 provider 条目）与 fallback_providers；仅复制被引用 key 变量到 `<fish_home>/.env`（0600，原子写），摘要仅含 key 名。CLI `fish import-hermes`、API `POST /api/v1/import/hermes`。
- Key 管理：`settings.load_dotenv/parse_dotenv/set_dotenv_value/env_with_dotenv`；`models.resolve_provider` 合并 `<home>/.env`（进程环境优先）；`models.provider_key_status` 返回 `{key_env, configured, source}`；`models.test_provider` GET `{base_url}/models` 并返回 ok/status/models/error；`models.update_provider`、`add_provider` 支持 dict/comma models。
- API：`GET /catalog`、`GET/POST/PUT /providers`（富化 key_status/transport/doc/models_count；POST 支持 api_key→.env；PUT 编辑；`POST /providers/{name}/key`、`POST /providers/{name}/test`）、`GET /config/schema`（分组 schema+raw+effective）、`GET /config` 保持原始 dict、`GET /models` 增加 `active_context_window` 与 `models_by_provider`。`configschema.build_config_schema` 五组共 28 个类型化字段（number/bool/select/textarea/text），含 default/value/modified。
- Desktop SwiftUI：ModelsView 重构为 import banner + Active model 卡片（模型建议/Provider 选择/context window） + Provider 卡片（transport/base_url/default/模型数/key 状态徽标 + SecureField 保存 key + Test/Edit/Remove） + Add/Edit provider 表单（api_mode picker、comma models、可选 api_key） + Hermes catalog 搜索卡片（provider 行 Use in form/Edit，model 行 Use model）；ConfigView 重构为搜索框 + 分组类型化表单（ConfigFieldRow：Toggle/Picker/TextEditor/TextField + Save/Reset-to-default + modified 徽标） + 折叠 Raw 编辑器与 doctor 诊断。

## v0.6 模型列表完整导入、切换与模型 CRUD（r7）

- 导入合并：`hermes_import.import_hermes` 对目录已知 provider 合并 declared models + catalog models（去重；默认模型保留），返回 `models_imported` 总数。
- provider 模型同步：`models.fetch_provider_models`（复用 `test_provider` GET /models，合并 added 并写回 config；失败返回 ok:false 不改配置）；`POST /providers/{name}/sync-models`。
- 模型管理函数（models.py）：`set_active_model(add_if_missing=True)`、`add_provider_model`、`add_provider_models`（bulk 去重）、`rename_provider_model(old,new,context_window)`（同步 default_model/active model/model_context_windows，重命名 context override 跟随）、`remove_provider_model`（回落 default_model/active、清理 override）。API 路由：`POST /providers/{name}/models`（单/批量）、`PUT/DELETE /providers/{name}/models/{model}`、`POST /providers/{name}/sync-models`、`POST /models/set` 返回 `added_model`。
- `/models` 的 `models_by_provider` 每项附 `name/context/output/reasoning/tool_call/source=configured/configured=true`，`context` 应用 `model_context_windows` 覆盖。
- Desktop SwiftUI：ModelsView Active model 卡片（Provider Picker、模型过滤菜单、自由输入缺失模型、元信息行）+ Provider 展开模型管理器（Use/Edit(new id + context override)/Delete/Add model/Sync with message）+ catalog 行 Add/Add all models/Use model（自动补入）；ConfigView 顶部新增 Active model 切换卡片（Provider Picker + 过滤菜单 + 自定义模型 + Set active）。

## v0.7 会话级模型/推理强度（r8）

- 会话日志：`session_settings` 事件（model/provider/reasoning_effort），`SessionLog.settings()` 合并 session_created+最新 settings；fork 复制生效设置；`ConversationIndex` 新增 `reasoning_effort` 列（PRAGMA 检查+ALTER 迁移旧库），`_project` 合并 settings 事件，`create(reasoning_effort=)`，`update_settings` 校验 effort 枚举。
- Provider：`OpenAICompatProvider(reasoning_effort=)` 仅在非空时向 chat/completions payload 加 `reasoning_effort`；`build_single_provider` 从 config 取 `reasoning_effort`；loop 的 `model=self.config["model"]` 使会话模型覆盖生效。
- API（desktop_api）：`REASONING_EFFORTS=("",none,minimal,low,medium,high,xhigh)`；`_validate_provider_choice`（builtin 或已配置 provider，支持 custom: 前缀）；`_overrides_from_body` / `_apply_session_overrides`；`POST /sessions/{id}/settings`（400 校验/404 未知会话）；`POST /chat`、`POST /sessions/{id}/chat` 接受并持久化覆盖；`POST /sessions` 支持 model/provider/reasoning_effort；compact 使用会话覆盖；全局 config 不被会话切换修改。
- Desktop SwiftUI：AppModel 新增 chatModel/chatProvider/chatReasoningEffort、chatProviderNames、chatModelOptions(for:)、setChatModel/setChatReasoningEffort（有会话即 POST settings，无会话作为下一条 /chat 参数）；openSession 读取会话设置；newChat 重置默认；Chat 头部新增 Model 分组菜单（provider › model · ctx，当前✓，Reset to global default）与 Reasoning 菜单（Default/none/minimal/low/medium/high/xhigh）。

## v0.8 中文界面本地化（r9）

- SwiftUI 全部用户可见文本中文化：AppSection 侧栏标题、CommandMenu（前往/应用）、PageHeader/Button/Label/TextField/SecureField/Picker/Toggle/GroupBox/DisclosureGroup/Menu/alert/.help、StatCard/KeyValueRow 键、状态徽标（默认/当前/密钥已设置/缺少密钥/已修改等）、空状态、提示 toast、客户端错误消息（后端尚未就绪/响应无效/解析响应失败）与 APIError 校验提示。
- 技术标识保留：api_mode（chat_completions/codex_responses/anthropic_messages）、base_url/key_env/default_model/模型与提供商 ID、MCP、URL、cron 表达式。
- 推理强度显示中文标签（默认/关闭/最低/低/中/高/最高），发送 API 仍使用原始 effort token；provider auth_type/trust 等徽标映射中文（OAuth 设备码/聚合器/完全信任等）；cron 状态映射中文。
- 后端 `configschema.py` 五组 28 项 schema 的 title/description/field label/description 全部中文；`Info.plist` 增加 `CFBundleDevelopmentRegion=zh_CN` 与 `CFBundleLocalizations=[zh_CN]`，版权字符串中文化。
- 回归测试 `tests/test_r9_localization.py`：侧栏与关键页面中文、禁用旧英文 UI 短语清单、Config schema 全部 label/description 含 CJK、技术 token 保留。

## v0.9 参考 Hermes Desktop 的壳与对话前端（r10）

- 实际运行 Hermes Desktop（Electron zh-CN）并用 AX 树核对其布局：左侧品牌头+搜索+主导航（对话/智能体/连接/资源库/例行任务/收件箱）+对话列表+底部设置；对话底部卡片 composer（附件/输入/模型 chip popup/听写/更多/发送）；右侧 Overview 面板；底部状态栏；设置首页分组卡片。
- fish 新增 `desktop/ShellViews.swift`：ContentView（NavigationSplitView + 非主页面返回设置条 + 全局 StatusBarView）、SidebarView（ShellSidebarState：品牌头/搜索过滤/主/会话列表/底部设置与后端状态）、SettingsHomeView（SettingsHomeState：搜索/横幅/三组卡片）、ChatView（ChatShellState：顶栏工具条、hero 空状态+建议提示、消息区 maxWidth 820、卡片 composer、模型 chip popover、推理 chip、更多菜单、圆形发送、附件 NSOpenPanel）、ModelPickerPopover（ModelPickerState：搜索模型/所有提供商筛选/按提供商分组模型行含推理徽标与上下文/自定义模型/设为全局默认）、RightOverviewPanel（可隐藏）、StatusBarView。
- Views.swift 移除旧 ContentView/SidebarView/ChatView 定义（保留 Overview/Sessions/Agents 等页面与 MessageBubble）；FishHarnessApp 新增 `AppSection.settings`（独立 case 行）与前往菜单快捷键；build_desktop_app.sh 编译 ShellViews.swift。
- 功能兼容：会话打开/新建/压缩、模型与推理持久化（setChatModel/setChatReasoningEffort/updateSessionSettings）、工作区/智能体选择、客户端全局默认模型设置。

## v0.10 字体尺度对齐 Hermes Desktop（r11）

- 依据 Hermes `src/app/redesign/tokens/type.css`：body/ui/section/settings-row 14px、meta/caption/chip 12px、composer 15px、compact 13px、页面标题 display-xl（fish 取 30pt 适配窗口）、侧栏品牌 20pt。
- 新增 `FishFont`（Models.swift）：display 30 semibold、title 20 semibold、section 14 semibold、body 14、ui 14、compact 13、meta 12、metaBold 12 semibold、composer 15、mono 12。
- ShellViews/Views/Views2 全部移除 macOS 默认短文样式（caption/caption2/callout/headline/title2/title3/body）与 9–10pt 文本字号：侧栏导航/设置行/描述 14、会话标题 14/时间 12、composer 输入 15、模型与推理 chip 13、消息气泡 14、设置与页面标题 30、分组标题 14 semibold、品牌 20、状态栏/meta 12、模型 ID mono 12。
- tests/test_r11_typography.py 5 项校验 token、关键视图字号与无旧小字号残留；总计 353 测试。

## v0.11 Hermes Desktop 逐页面对齐 + composer “+” 附件（r12）

- Composer “+” 菜单（ShellViews）：文件和照片/链接/文件夹；ComposerAttachment(kind,label,value) chips 可移除；链接 sheet 校验 http/https；AppModel.composedText 生成 @image/@file/@folder/@link 引用随消息发送；ChatShellState 管理 sheet。
- 新页面 HermesPages.swift：ConnectionsView（MCP+模型提供商+推荐连接+AI 账户卡）、MarketView（插件/技能 tab、搜索、Git 安装、启用开关、更新/卸载）、LibraryView（全部/图片/文件/链接、搜索、图片网格、文件表、链接列表、访达显示）、InboxView（例行任务结果、未读错误、搜索、打开例行任务）。
- 后端 desktop_api：`_library`（工作区文件/图片扫描 + 会话日志链接提取）、`_inbox`（Cron 运行结果与 unread 错误数），dispatch 注册 library/inbox。
- 导航：AppSection + connections/market/library/inbox；primarySidebarSections 与 Hermes 一致；设置首页补充新页面入口。
- 智能体页：Hermes 页头说明、搜索、创建智能体、从文件导入智能体（md/json 人设）、此设备标签、AI 账户与密钥卡。
- 例行任务页：Hermes 标题/说明、已计划/已暂停/已结束分组、新建例行任务。
- 测试：test_r12_hermes_parity.py 11 项 + 全量 364。

## v0.12 “技能与插件”页面与 Git 安装（r13）

- 更名：AppSection.market、侧栏、设置行、PageHeader 统一为“技能与插件”；MarketView 去掉 tab 切换与市场语言，改为“已安装技能”+“已安装插件”双分区（搜索/计数/空状态）。
- 安装：类型分段（技能/插件）+ Git 地址输入 + 从 Git 安装技能/插件 + 从文件夹/zip 安装技能/插件；技能卡更新/卸载；插件卡启用开关/移除。
- git_source.py：is_git_source（git+/git@/file:///.git/GitHub 等/`#ref`）、clone_git_source（--depth 1、ref fetch+checkout、校验 URL 不以 - 开头、超时、错误摘要、移除 .git）。
- SkillHub._fetch / PluginManager.install 接入 git 克隆；技能 update 可从原 Git 源重克隆。
- 测试：test_r13_skills_plugins.py 8 项（git 源识别、技能/插件 git 安装与更新、API git 安装、UI 更名/已安装列表/安装控件/无市场语言）；全量 372。

## v0.13 会话上下文管理与恢复验证（r14）

- 验证：自动压缩、手动 compact、context_report、重启后 summary+tail 重建、会话设置保留、fork 历史复制、AppServer thread/resume 跨 runtime。
- 修复：SessionStore.open 容错截断/损坏 JSONL（保留 .jsonl.corrupt、原子重写有效事件、全损坏不重写），恢复后 seq 继续单调，ConversationIndex 可重新索引。
- 测试：tests/test_r14_context_recovery.py 6 项；全量 378。

## v0.14 长上下文 Cursor 类机制验证（r15）

- 实测大输出落盘+指针+read_file 回查；长上下文自动 staged compaction 触发旧输出裁剪（716→364 tokens，pruned=1）；摘要 prompt/fallback 摘要保留 artifact 绝对路径；压缩后模型请求与投影携带路径；repo map 在压缩边界重建。
- 修复：`prune_tool_outputs` 裁剪桩保留 `saved:` artifact 路径；`collect_paths` 识别绝对路径/`~/` 路径。
- 测试：tests/test_r15_cursor_long_context.py 3 项；全量 381。

## v0.15 智能体分区与 Hermes 风格创建（r16）

- AgentStore 分区模型：sections.json 有序持久化、CRUD/排序/删除回未分类、保留名校验；AgentSpec 新字段 display_name/section_id/avatar_color/mcp_servers/plugins；API 端点与能力过滤。
- 桌面 AgentsView 重构为 Hermes Agents 目录（分区折叠/菜单/移动、未分类、卡片菜单、所有智能体与 AI 账户卡片）。
- AgentsEditor.swift：Hermes 风格创建/编辑弹层（头像预览/色板、slugify、高级折叠、常规/能力 tabs、技能/工具/MCP/插件清单、创建空配置、错误与 busy 状态）。
- 测试：tests/test_r16_agent_sections_create.py 7 项；全量 388；AX 实测分区分组与弹层。

## v0.16 连接菜单：应用与消息平台连接（r17）

- 新增 `connections.py`：Hermes 应用目录（9 类 106 应用）+ `ConnectionStore`（本地多账户、0600 凭据、别名唯一化、重命名/断开）；`MessagingStore`（11 平台字段/状态/配置、0600 凭据、启用切换、配对批准/撤销）；PairingStore 扩展 request_id/user_name/approve_user/list_approved。
- desktop_api `/connections/apps*` 与 `/connections/messaging*` 路由；敏感字段不回显。
- 桌面新增 ConnectionsViews.swift：连接页 `应用`/`消息平台` 双 tab、Apps 目录/分类/搜索/筛选/已连接/推荐/查看全部/连接 sheet、Messaging 列表/搜索/状态筛选/已设置未设置/平台配置 sheet/配对管理；HermesPages 的 ConnectionsView 改为入口 wrapper。
- 测试：tests/test_r17_connections_apps_messaging.py 8 项；全量 396；桌面重建 + AX 实测。

## v0.17 微信连接：扫码登录与 iLink 文本收发（r18）

- 新增 `weixin.py`：iLink QR start/status、WeixinAdapter（getupdates / sendmessage / context_token / sync buf 0600）；`MessagingStore` 微信平台字段、`start_weixin_qr`/`poll_weixin_qr` 自动保存与启用、Weixin 账号文件 0600；desktop_api QR 路由；企业微信目录。
- 桌面 ConnectionsViews：微信 sheet `微信扫码登录`（CoreImage QRCodeView、刷新、浏览器打开、状态轮询、关闭取消）；Models/APIClient QR 类型与方法；build 链接 CoreImage。
- 测试：test_r18_wechat_connection.py 5 项 + mock iLink 服务器；全量 401；真实 iLink 二维码端点与 App 显示实测。

## v0.18 对话菜单与会话侧栏（r19）

- 后端：ConversationIndex 新增 unread/color/workspace/export_markdown 与迁移；desktop_api unread/color/workspace/export 路由；rename 允许空标题。
- 桌面：SessionMenuViews.swift（SessionSidebarState、SessionMenuContent、ChatSessionSidebar、SessionSidebarRow、颜色面板、年龄/标题 helper）；ShellViews ChatView 集成侧栏/顶部会话操作/重命名与删除 alert；AppModel archivedSessions、unread/color/workspace/export/fork/copy/terminal；Models/APIClient 对应字段与方法。
- 测试：test_r19_chat_menu.py 4 项；全量 405；桌面重建 + AX 实测会话侧栏。

## v0.20 移除全局左侧栏会话历史（r21）

- 回滚 r20：恢复 ChatView 会话侧栏（ChatSessionSidebar/SessionSidebarRow、显示/隐藏会话列表、r19 UI 测试与文档）。
- ShellViews SidebarView 删除“对话”分组：Divider、`Text("对话")` 头、新建对话 +、chatWorkspace 工作区选择器、ForEach(visibleSessions) 会话列表及 visibleSessions 属性；保留 primarySidebarSections 导航、搜索、设置与后端状态。
- 测试：tests/test_r21_remove_global_sidebar_history.py 2 项；全量 407；桌面重建 + AX 实测。

## v0.21 右侧工作区面板、命令面板与 Composer 增强（r22）

- 后端：desktop_api `_workspace_panel` 实现 /workspace/files|file|changes|diff（路径约束、忽略隐藏/跳过目录、文本/图片/二进制、git status/diff、截断）。
- 桌面：新增 WorkspacePanelViews.swift（RightOverviewPanel 概览/文件/变更）、CommandPaletteView.swift（⌘K 搜索动作/页面/设置深链/会话）、ComposerExtras.swift（SlashCommandMenu/AtFileMenu）；ShellViews 集成 slash/@/拖拽；Models/APIClient/AppModel 新字段与方法。
- 测试：tests/test_r22_workspace_palette_composer.py 5 项；全量 412；桌面重建 + AX 实测。

## v0.22 流式对话、工具卡片、审批与停止（r23）

- providers.py：complete_stream（SSE 解析 content/reasoning/tool_calls/usage；fallback）。
- loop.py：stream_responses → assistant_delta/reasoning_delta。
- stream_jobs.py：TurnJobManager（后台 turn、事件捕获、审批阻塞/决定、interrupt/steer、状态与索引刷新）。
- desktop_api.py：/sessions/{id}/chat/stream、/runs/{id} 及 approvals/interrupt/steer 路由。
- 桌面：Models/APIClient/AppModel 流式轮询与审批/停止；Views MessageBubble 工具卡片/思考/正在生成；ComposerExtras ApprovalCard/ToolCallCard；ShellViews 审批卡与停止按钮。
- 测试：tests/test_r23_streaming_tools_approval.py 6 项；全量 418；实测 echo 流式对话。

## v0.23 SSE 直连流式对话（r23b）

- webui.py：GET /api/v1/runs/{id}/stream 直写 SSE（update/done/keepalive，逐帧 flush，Connection: close）。
- desktop_api.py：run_event_stream 生成器 + TurnJobManager.wait/run_signature 变化检测。
- APIClient.swift：streamRunEvents AsyncThrowingStream + URLSession.bytes.lines 解析（event/data 边界 flush）。
- FishHarnessApp.swift：sendChat for-await SSE，删除 120ms 轮询；未终止显示流式连接已中断。
- 测试：test_r23_sse_stream.py 3 项；全量 421；echo SSE 实测通过。

## v0.24 持久终端、Composer steer、外观与键位（r24）

- terminals.py：PTY TerminalManager（白名单 shell、cwd 限制、200k 缓冲、增量 cursor、close_all）；desktop_api /terminals 路由。
- WorkspacePanelViews 终端 tab；AppModel terminal 状态/轮询/输入/中断/重启/关闭；APIClient terminal 方法。
- Composer steer：AppModel.steerChat / ShellViews 排队发送/提示。
- AppearanceSettingsView：AppearanceStore（UserDefaults 持久化、主题/字号/界面模式/命令面板快捷键）、FishFont 动态缩放、AppSection .appearance、preferredColorScheme、动态 ⌘K/⌘P。
- 测试：tests/test_r24_terminal_steer_appearance.py 4 项；全量 425；AX 实测终端。

## v0.25 例行任务模板/日志详情 + 资源库搜索/预览（r25）

- routines.py：6 个模板与 create_from_template；desktop_api /cron/templates、/cron/from-template。
- scheduler.py：logs duration_ms 与单条日志 log(job_id, execution_id)；desktop_api /cron/{id}/logs/{eid}。
- desktop：Views2 CronView 模板卡片与日志展开详情；Models CronTemplate/CronLog.duration_ms/APIClient cronTemplates/createCronFromTemplate/cronLogDetail。
- library：q 搜索、路径仅工作区相对、/library/preview（文本/图片/binary/截断）；HermesPages 预览 sheet 与匹配计数。
- 测试：tests/test_r25_routines_library.py 4 项；全量 429；TDD valid。

## v0.26 MCP 工具集/过滤/活动日志（r26）

- mcp_logs.py：JSONL 日志 append/recent、4000 条上限、敏感值脱敏。
- mcp.py：McpManager(log_store)、tool_call 日志、list_servers tool_filter、server_tools 工具集发现（allowed 标记）。
- desktop_api /mcp/{name}/tools GET/POST、/mcp/logs、POST /mcp tools_include/exclude；agent.py 注入 McpLogStore。
- desktop：Models McpToolFilter/McpToolInfo/McpServerTools/McpLogEntry；APIClient mcpLogs/mcpTools/updateMcpTools；AppModel mcpLogs；MCPView 工具集/过滤编辑/最近活动。
- 测试：tests/test_r26_mcp_tools_logs.py 3 项；全量 432；TDD valid。

## v0.27 技能详情与 Git/URL 安装（r27）

- skillhub.py：skill_detail（SKILL.md/文件/安装元数据）、skill_file。
- desktop_api：GET /skills/{name}、/skills/{name}/file?path=；GET /skills 合并 installed 元数据。
- desktop：Models SkillDetail/SkillFileEntry/SkillFilePreview/SkillEntry.install_source；APIClient skillDetail/skillFile；SkillsView Git/URL/路径安装 + 详情按钮 + SkillDetailSheet（文件清单/查看/返回/截断）。
- 测试：tests/test_r27_skills_detail.py 2 项；全量 434；TDD valid。

## v0.28 多终端分页（r28）

- Models TerminalTab；AppModel terminalTabs/activeTerminalId/terminalPollKey/addTerminal/selectTerminalTab/closeTerminalTab/pollTerminalTabsOnce；兼容 terminalId/Output/Cursor/Alive 计算属性。
- WorkspacePanelViews 终端标签条（新建/切换/右键关闭/存活点）+ 全标签轮询 .task(id: terminalPollKey)；空态提示。
- 测试：tests/test_r28_terminal_tabs.py 3 项；全量 437；TDD valid；AX 实测多标签。

## v0.29 终端标签拖拽/分屏/重命名（r29）

- TerminalTab.input + AppModel terminalInput(for:)/setTerminalInput/sendTerminalInput(tabId:) 支持左右分屏独立输入。
- AppModel moveTerminalTab（拖拽重排）、terminalSplit/splitTerminalId/toggleTerminalSplit/assignSplitTerminal（分屏状态与关闭/重启清理）、renameTerminalId/renameDraft/begin/commit/cancelTerminalRename（重命名）。
- WorkspacePanelViews 标签 .draggable/.dropDestination、内联重命名条、分屏按钮、terminalColumn 左右 pane（独立输出/输入/Menu/关闭右侧）、右键重命名。
- 测试：tests/test_r29_terminal_tabs_extras.py 2 项 + r24/r28 断言更新；全量 439；TDD valid；AX 实测分屏/重命名。

## v0.30 响应式布局与双向滚动（r30）

- Views.swift：AdaptiveScrollView（GeometryReader + 双向 ScrollView + minWidth 视口）、ResponsiveBar（ViewThatFits 回退横向滚动）、PageHeader 自适应（纵向回退 + trailing 横向滚动）、KeyValueRow 长值横向滚动。
- 页面/Sheet：全部主要页面 ScrollView -> AdaptiveScrollView；关键工具栏/固定宽行 -> ResponsiveBar。
- ChatView：顶栏拆两行 + ResponsiveBar；会话侧栏 150–256、右侧面板 200–320 随宽度缩放；Composer 拆输入行/chips 行；状态栏 ResponsiveBar。
- 终端面板：输出双向滚动、右侧 tab 条横向滚动、终端头部/重命名条 ResponsiveBar、分屏 ViewThatFits 窄宽改上下布局。
- FishHarnessApp：min 920×620 + windowResizability(.contentMinSize)；ComposerExtras ToolCallCard 参数/结果滚动。
- 测试：tests/test_r30_responsive_layout.py 3 项 + r22 更新；全量 442；TDD valid；AX 实测 85/100/125% 字体与 920×700 窗口。

## v0.31 右侧边栏拖拽与终端 UTF-8（r31）

- AppearanceSettingsView：AppearanceStore 新增 rightPanelWidth（默认 320，200–760，持久化 fish.layout.rightPanelWidth，resetDefaults 复位）。
- ShellViews：ChatView 注入 appearance；rightPanelResizeHandle（10pt 命中区、3×36 指示条、hover 变色+Cursor、DragGesture 起点宽度、动态 maxRightWidth/min main 200、clamp、右键恢复默认、help/accessibility）；右侧面板 .frame(width: rightWidth)。
- terminals.py：TerminalTextFilter（跨块 ANSI CSI/OSC/ESC 过滤、C0 过滤、退格、CRLF、孤立 CR 行覆盖）；ensure_utf8_locale；incremental UTF-8 decoder + EOF flush；完整写循环；读线程 fd 安全与 TypeError 捕获。
- 测试：test_r31 6 项 + r22/r30 更新；全量 448；TDD valid；AX+CGEvent 拖拽实测与中文终端实测。

## v0.32 隐藏标题与直接终端（r32）

- FishHarnessApp：AppDelegate window.titleVisibility=.hidden / titlebarAppearsTransparent / title=""；ShellViews ContentView .navigationTitle("")；保留 SidebarView 品牌区。
- TerminalSurfaceView.swift：TerminalKeyEncoder（控制键/方向/功能键/Ctrl/Option/Shift）；TerminalKeyTextView: NSTextView（keyDown 捕获、paste、点击聚焦、焦点回调）；TerminalSurfaceRepresentable（NSScrollView + 只读可选中 NSTextView、等宽字体、自动滚底、占位提示）；TerminalSurface（@StateObject TerminalFocusState）。
- WorkspacePanelViews：terminalColumn 使用 TerminalSurface(onSend: model.sendTerminalKeys)；GeometryReader 计算 cols/rows 调 resizeTerminal；删除底部 TextField/发送按钮/terminalInputBinding。
- FishHarnessApp：AppModel sendTerminalKeys 按 tab 链式写入 + 轮询；resizeTerminal；轮询 100ms；close/restart 取消写入任务。
- terminals.py：TerminalTextFilter 连续 \r 合并处理，\r\r\n 保留命令行回显；普通 \r 行覆盖仍保留。
- 测试：test_r32 4 项 + r24/r28/r29/r30 更新；全量 453；TDD valid。

## v0.33 对话标题对齐（r33）

- ShellViews ChatView：拆出 chatTitleBlock / chatHeaderActions；标题 Menu 使用 FishFont.display + bold；工作区/智能体菜单放入副标题行；topBar 用 ViewThatFits + 18/12 内边距 + 横向滚动兜底，与 PageHeader 对齐；保留全部会话操作按钮。
- 测试：test_r33 3 项 + r30 更新；全量 456；TDD valid；AX 实测标题位置与高度同其它页面 PageHeader。

## v0.34 端到端测试（r34）

- scripts/e2e/{cli_e2e,api_e2e,core_e2e}.py：隔离临时 home/work，真实子进程、HTTP/SSE、工具/权限/审批/压缩/子代理/MCP。
- 修复：cli.py cmd_workspace resolve 使用 arg or name or "."；FishHarnessApp CommandGroup(replacing: .appSettings) 绑定设置…⌘,。
- 测试：tests/test_r34_e2e_regressions.py 3 项；全量 459；报告 docs/E2E_REPORT_R34.md。

## v0.35 窗口最小宽度（r35）

- FishHarnessApp：内容 `.frame(minWidth: 1200, minHeight: 620)`；窗口最小宽度保证对话主列+两侧栏可同时容纳。
- ShellViews ChatView：`let centerMinWidth: CGFloat = 380`；主列 `.frame(minWidth: centerMinWidth, ...)`；`maxRightWidth` 使用 `geo.size.width - leftWidth - centerMinWidth - handleWidth`；composer TextField 增加 `.layoutPriority(1)`。
- 测试：test_r35 2 项 + r30 更新；全量 461；AX 实测最小 1200，输入框 252px@1200。

## v0.36 技能在线编辑/全文搜索 + 资源库语义搜索（r36）

- skillhub.py: create_skill/save_skill/_register_local/_search_skill_content；legacy search 扩展为名称/描述/全文；lock 哈希编辑后同步。
- desktop_api.py: POST /skills、PUT /skills/{name}；_semantic_terms/_semantic_score/_term_in_text + _library semantic ranking（score/match/snippet）。
- CLI: skills create/edit（--description/--body/--from-file）；Swift: createSkill/updateSkillContent；Views2 新建技能 sheet、详情编辑/保存修改、全文搜索占位文案。
- 测试：tests/test_r36_skills_library.py 7 项；全量 468。

## v0.37 终端持久化/ANSI/IME（r37）

- terminals.py: max_sessions()（默认 16、env 1–64）；TerminalTextFilter(preserve_sgr)；TerminalSession 双流 plain/styled；snapshot(since, styled_since) 返回 styled/styled_cursor；desktop_api 透传 styled_since。
- Swift: Models TerminalTab styled/styledCursor + TerminalLayoutEntry/State；APIClient styledSince；AppModel save/restoreTerminalLayoutIfNeeded（fish.layout.terminalLayout）；WorkspacePanelViews 传 styled；TerminalSurfaceView AnsiTextRenderer SGR 解析 + NSAttributedString；TerminalKeyTextView IME NSTextInputClient 回调。
- 测试：tests/test_r37_terminal_persistence_ansi_ime.py 6 项；全量 474；AX 恢复布局实测。

## v0.38 Telegram 适配器 + 进程内像素快照 + 外部 E2E（r38）

- im.py TelegramAdapter（getUpdates/sendMessage/错误返回）；cli gateway run kind=telegram。
- FishHarnessApp AppDelegate FISH_SNAPSHOT_PATH 进程内 PNG 快照；scripts/e2e/desktop_snapshot_e2e.py + png_diff.swift + docs/e2e_baseline/desktop_chat.png。
- scripts/e2e/mcp_external_e2e.py（npx server-everything 13 tools PASS）；live_openai_e2e.py（真实外网 403 记录）；E2E_REPORT 更新边界闭环。
- 测试：tests/test_r38_telegram_snapshot_external.py 3 项；全量 477。

## v0.39 第一波（r39）

- desktop_api: COMPOSER_MODES/_apply_composer_mode/_expand_references；/chat 与 session chat 接受 mode；POST /sessions/archive-all；GET/POST /plugins/builtin（默认+范围校验+config 持久化）。
- Swift: AppModel composerMode/inputHistory/recall/composerTokenEstimate/pluginReferences/sessionReferences/builtinPlugins；APIClient mode/archiveAllSessions/builtinPlugins/saveBuiltinPlugins；ComposerExtras ComposerModeCatalog/ComposerHistoryKeyMonitor；ShellViews 模式/访问/ token/引用；SessionMenuViews 分组/排序/归档全部；PluginsView 内置配置表单；CronView 搜索/筛选/推荐。
- 测试 tests/test_r39_* 7 项；全量 484。

## v0.40 第二波（r40）

- desktop_api: _build_trajectory/_event_to_dict；GET /sessions/{id}/trajectory、/compaction；POST /sessions/{id}/side（fork+重命名）。
- Swift: BrowserPanelView（WebKit）；WorkspacePanelViews 浏览器/侧栏对话/轨迹 pane、分屏/全屏、dropDestination、压缩摘要；AppModel side*/trajectory/openSideChat/openSessionInRightPanel/sendSideMessage/loadTrajectory/rightPanelFullScreen；/side slash；会话行 draggable；APIClient 三个接口；build 链接 WebKit。
- 测试 tests/test_r40_* 4 项；全量 488。

## v0.41 第三波（r41）

- wave3_api.py: worktrees/reviews/connectors/creator/mcp_import/plugin indexes+discover+install；desktop_api 路由集成。
- im.py FeishuAdapter/QQAdapter；ReviewWorktreeViews.swift + AppSection.reviews；PluginsView 发现/连接器/创造模式；APIClient/Models 扩展；build 加入新文件。
- 测试 tests/test_r41_* 7 项；全量 495。

## v0.42 第四波（r42）

- wave4_api.py: cua（默认 opt-in、per-app 权限、dry-run/helper gate）、voice（STT/TTS 命令钩子、开关）、remote（一次性配对码、设备 token hash、列表/撤销）；desktop_api 路由。
- Swift: Models CUA/Voice/Remote；APIClient 12 个方法；PluginsView 自动电脑操作与语音配置；GatewayView 远程连接；测试 tests/test_r42_* 5 项；全量 500。

## v0.43 P0/P1 安全与交付加固（r43）

- 控制面：ConsoleServer require_auth/token/Host/Origin/JSON Content-Type；desktop_backend 强制随机 token；Swift APIClient X-Fish-Token 与 FISH_CONSOLE_TOKEN；Smoke 认证。
- 信任：trust.py + /trusted-projects；HookRunner allow_project_hooks（FishRuntime 依据 trust）；PluginManager 项目插件目录按 trust 过滤。
- 边界：worktree 路径/branch 限制与 `--`；MCP 导入敏感路径/大小/JSON；插件索引私网 SSRF/重定向；remote pair 5/60s 限流。
- 交付：版本 0.2.0、LICENSE、CI、FISH_EMBED_PYTHON 自包含运行时；真实 DeepSeek E2E 脚本与报告。

## v0.44 下一阶段优先级（r44）

- CUA：cua_helper.swift（TCC check + CGEvent act）+ 构建编译进 Resources/bin + App 注入 FISH_CUA_NATIVE_HELPER + wave4 执行/审计。
- 语音：provider=openai 的 /audio/transcriptions multipart 与 /audio/speech 保存音频；config 不回显 key。
- 远程：/remote/client/status|messages 使用 X-Fish-Device-Token 设备认证，撤销 403，消息持久化。
- OAuth：/connectors/{id}/oauth/start|callback 一次性 state、token 交换、0600 token 文件、enabled+connected。

## v0.45 桌面拆模块 + Swift XCTest + 签名公证（r45）

- desktop/Core: FishDesktopCore SwiftPM 包 + DesktopLogic 纯逻辑；AppModel/SessionMenuViews 复用；XCTest 用例 5 个 + 本地无 XCTest 时 SelfTestMain 回退。
- AppEntry.swift 拆分 FishHarnessApp/SmokeRunner/Launcher（AppDelegate 与快照保留）。
- sign_notarize.sh + entitlements + Info.plist usage + RELEASE_SIGNING.md；preflight 如实报告缺证书/凭据。

## v0.46 真实 DeepSeek 多场景 + 桌面新能力 UI 闭环 + AX/截图（r46）

- deepseek_scenarios_e2e：流式 SSE、审批 allow/deny、staged 压缩、无效模型恢复、并发 HTTP。
- 桌面：CUA 权限/helper 状态、语音 openai provider 配置、ConnectorOAuthSheet、远程消息拉取、FISH_INITIAL_SECTION。
- desktop_pages_snapshot_e2e：AX 进程/窗口 + 2400x1508 PNG 校验，4 页面 PASS；ci_local.sh 本地 CI 等价通过。

## v0.47 跨平台桌面重构（Electron + React，r47）

- 新默认桌面：apps/desktop Electron main/preload/backend.mjs + React/TS/Vite renderer；本地 desktop_backend token/port 协议；--smoke。
- 跨平台 Python 运行时解析：FISH_PYTHON / Resources/python(mac/linux) / python.exe(win) / PATH；Windows taskkill；PYTHONPATH backend/src。
- electron-builder mac dmg/zip、win nsis、linux AppImage/deb；stage-backend + FISH_EMBED_PYTHON；CI desktop matrix。
- Legacy SwiftUI 保留 macOS legacy。

## v0.48 窄窗对齐 Hermes（r48）

- Electron minWidth 400 / minHeight 620；below wide (<1024px) sidebar sheet，chat-only stage，--chat-min-width 28rem；reveal/scrim；默认对话页；smoke 实测 400 宽布局。

## v0.49 Swift legacy 窄窗同步（r49）

- 旧 `dist/FishHarness.app` 也可拖至 400×620：below 1024px 隐藏侧栏/会话列表/右侧面板，仅对话区 + 浮层导航按钮；已重建并视觉验证 400px 快照。

## v0.51 左侧工作区浏览器（r51）

- Sidebar WorkspaceBrowserSection：workspace 折叠/展开/计数/当前高亮；会话按 workspace_id 分组 + 未分组；添加目录、重命名/删除工作区；会话菜单（重命名/分叉/已读未读/置顶/复制 ID/移动工作区/归档/删除）。
- AppModel/APIClient/后端：createSession workspace_id、createSession(in:)、moveSession、renameWorkspace PUT、会话 workspace cwd。

## v0.54 思考过程默认隐藏（r54）

- config DEFAULTS 新增 show_reasoning=false；configschema 模型分组增加“显示思考过程” bool 字段。
- MessageBubble 增加 showReasoning 默认 false；ChatView 传入 model.showReasoning = configValues["show_reasoning"] ?? false；所有模型默认只显示最终结果，配置开启后显示 reasoning。

## v0.55 侧栏精简（r55）

- RightOverviewPanel tabs 移除 trajectory/轨迹；trajectoryPane 与 loadTrajectory 触发移除（API/Model 保留）。
- primarySidebarSections 移除 .inbox；CronView 新增“任务 / 运行结果”切换（CronViewState.pane），嵌入 InboxView(embedded: true) 并支持点击结果回选任务；InboxView 支持 embedded/onSelect。

## v0.57 Electron 单主线（r57）

- Electron + React 页面拆分：App/Chat/RightPanel/ui/pages/{Agents,Workspaces,Cron,Market,Mcp,Connections,Gateway,Models,Config,Library,Settings}。
- 原生 dialog IPC（selectDirectory/selectFiles/openExternal）；SSE streamRunEvents + abort + polling fallback；配置 schema 驱动。
- Swift legacy（desktop/、Core、build/test/sign 脚本、dist/FishHarness.app）删除；详见 docs/ELECTRON_MIGRATION.md。

## v0.58 Hermes Desktop 视觉风格与工作区位置（r58）

- 引入 Hermes Desktop 设计令牌：--portal-raw-navy #0b0b24 / --portal-raw-blue #0000f2 / ink 阶梯 / hairline / 3-4-6-8-9-15px 圆角；打包 Oswald、Mona Sans、JetBrains Mono（OFL）。
- 侧栏/主区按 Hermes workspace frame 重做：navy canvas、圆角 frame、扁平卡片、mono signal captions、状态条 chips、Hermes 风格 composer/右侧栏/菜单/徽章；App 使用 SVG NavIcon。
- 修复工作区位置：primary-nav flex: 0 0 auto，workspace-browser flex: 1 1 auto 且列表自身滚动，设置固定在底部；smoke 断言 workspaceGap=8px。

## v0.59 Electron 完整采用 DeepSeek Harness 设计风格（r59）

- 设计令牌：--dsw-*（DeepSeek raw/alias/specific tokens）light 默认 + dark 覆盖；移除 Hermes 令牌与打包字体，改用系统字体栈 + SF Mono。
- 布局：280px 侧栏（品牌 / 新建对话 / 搜索 / 主导航 / 工作区浏览器紧贴导航下方 / 设置与后端状态），隐藏重复 chat-sessions 列，748px 居中聊天列与 764px 28px 圆角 composer，底部单行工具行（+、模式、工作区、智能体、模型、推理、圆形发送），右侧栏默认隐藏、按需打开（blue underline tabs）。
- 组件：16px 圆角卡片、8px 控件、DeepSeek 蓝状态/选中、elevation soft/panel、消息流与用户气泡、代码块与审批卡；浅色/深色均按 DeepSeek tokens。
- 验证：npm typecheck / vitest 9 / smoke（默认 light、右侧栏可打开、窄窗）通过；Python 548 tests OK（94 skipped）；TDD valid。

## v0.60 Apple HIG UX 整改（r60）

- P0：全量替换 Electron 不支持的 `window.prompt`（13 处）为可访问 `PromptDialog`（role=dialog / aria-modal / aria-labelledby / aria-describedby / 焦点陷阱 / Esc / Enter / label htmlFor / 字段校验）；`confirmDanger` 改为异步经 preload + IPC 调用原生 `dialog.showMessageBox`（取消默认按钮、destructive 标签）；25 处调用全部 await。
- 对比度：light tertiary/caption/business-text 调整为 ≥4.5:1；状态栏与侧栏后端状态 12px；增加 `--dsw-alias-state-business-text`；`prefers-contrast: more`。
- 可访问性：导航 `aria-current`/`aria-label`，消息 `role=log` + `aria-live`，审批 `role=alert`，toast/status live region；右侧栏/设置/技能与插件/例行任务/终端 tablist+tab+aria-selected；palette dialog；图标按钮与核心输入 aria-label；ErrorBoundary。
- macOS 原生壳：hiddenInset 标题栏 + trafficLightPosition + 拖拽区；backgroundColor 跟随 nativeTheme；窗口 bounds 持久化 `window-state.json`；自定义菜单（关于/设置…⌘,/新建对话⌘N/新建窗口/显示隐藏侧栏⌘B/帮助）；`app.setAboutPanelOptions`；菜单事件经 `fish:menu` 接到渲染层；⌘B 支持宽屏侧栏折叠。
- 信息架构：设置“设置首页”→概览并移除开发诊断/架构说明（运行环境进诊断）；Agents 去除重复顶部新建按钮、0 智能体禁用“清除当前”、表单吸底操作栏；Market 首次空态 CTA、批量操作空数据禁用、索引源表单移入卡片体并加标签；Cron 新建任务主按钮、空态 CTA、下次运行预览、调度 aria-describedby；侧栏工作区空态 CTA；0 计数隐藏；状态栏术语本地化（按需审批/工作区可写）。
- 主题：外观支持 跟随系统 / 浅色 / 深色。
- 记录：`docs/UX_REMEDIATION_R60.md`。仍属后续：完整 i18n、所有页面表单 Token/ColorWell、路由懒加载、axe-core/VoiceOver 自动化与人工验收。

## v0.61 剩余 UX 优化收尾（r61）

- 控件：`TokenField`（可增删 token、粘贴/逗号拆分、键盘 Backspace/Enter、aria-label、移除按钮 aria-label）替换 Agents 技能/禁用工具/MCP/插件逗号输入；`ColorWell`（原生 color input + 色值 + 预设 swatches）替换头像颜色方块。
- 性能：除 Chat 外的 13 个页面改 `React.lazy` + `Suspense`（构建产出独立 chunk，主 chunk 从 ~294KB 降到 ~215KB raw）；Sessions/Agents/Market/Cron 骨架屏 `Skeleton`；Sessions 搜索 `useDeferredValue`；列表行使用 CSS `content-visibility: auto` 跳过屏外渲染。
- 反馈：后端离线横幅 `offline-banner`（自动重试 + 立即重试）；toast 支持撤销按钮；Sessions 归档/置顶支持 Undo（“撤销”）。
- 可访问性：补齐页面输入/选择器 aria-label（运行时审计全覆盖）；Electron smoke 增加 `a11yAudit`：对 chat 与 14 个页面逐一检查可见按钮/输入的可访问名称、tab aria-selected、dialog aria-modal、图片 alt、正 tabindex；当前全部 `issueCount=0`。
- 图标：生成 `build/icon.png / icon.icns / icon.ico / icons/*`，electron-builder 配置三平台图标，开发态 macOS Dock 设置图标。
- 仍需外部条件/人工：Developer ID 签名与公证（需 Apple 凭据）、自动更新服务端（需发布渠道）、完整英文等多语言翻译（产品文案 pass）、VoiceOver 实机人工听测。

## v0.63 对话 Markdown 渲染（r63）

- 新增零第三方依赖安全渲染器：`markdown-core.ts`（纯解析 AST：标题1-6、段落、围栏代码块+语言、有序/无序/任务列表、引用、GFM 表格与对齐、分割线、行内粗体/斜体/删除线/行内代码/链接/图片/换行/转义）与 `Markdown.tsx`（React 元素渲染，不使用 dangerouslySetInnerHTML）。
- 安全：原始 HTML 只作为文本转义显示；URL 仅允许 http/https/mailto，拒绝 javascript:/data:；外部链接经 preload openExternal 打开（target=_blank + rel=noopener noreferrer）；图片仅 http/https；CSP img-src 增加 https:。
- 体验：围栏代码块带语言标签与“复制/已复制”按钮；表格横向滚动；任务列表使用 ☑/☐；侧栏对话同步渲染；CSS 使用 dsw 令牌适配浅深色。
- 验证：`markdown-core.test.ts` 6 项；npm typecheck/vitest 15、smoke；Python 564 tests OK（skipped 94）；TDD valid。

## v0.64 DeepSeek 工作区侧栏复刻 + 全站前端问题审计与修复（r64）

### 工作区侧栏（WorkspaceBrowser.tsx，按 DeepSeek Harness 复刻）
- 分区头部：视图选项（分组方式 按工作区/单列表、排序 最近更新/按名称、筛选 隐藏已归档/全部对话（显示已归档）/仅已归档，localStorage 持久化）+ 添加工作区。
- 会话搜索：搜索会话名称（标题/ID/工作区/归档状态），清除按钮，结果行显示标题+工作区+已归档/已置顶；已归档不可直接打开；空结果提示。
- 工作区行：展开/折叠按钮、打开/关闭文件夹图标、名称省略、会话计数、定宽操作区（新建会话+菜单），操作区 flex 不挤压标题；右击/菜单打开固定定位 popover（不被侧栏 overflow 裁切）。
- 会话行：role=treeitem、aria-selected、状态点/未读点/归档图标、标题省略、已置顶图标、相对时间、悬停快捷置顶/归档/菜单（focus-within 同样可见）。
- 会话菜单：重命名、置顶/取消置顶、标为已读/未读、分叉会话、复制 Session ID、移动到工作区、归档/取消归档、删除会话（二次确认，删除当前会话同步清理活动会话与 localStorage）；置顶/归档支持撤销 toast。
- 工作区菜单：新建对话、重命名工作区、在工作区设置中管理、归档所有会话、删除工作区。
- 悬停信息卡：650ms 延迟 fixed 弹出（工作区：名称/路径/创建时间/会话数；会话：标题/工作区/更新时间/状态），pointer-events:none，不被容器或状态栏遮挡。
- 活动会话：App 维护 activeSessionId，Chat onSessionChange 同步；sidebar 高亮；删除/失效会话自动回到空态。
- 失效 session 修复：Chat 加载 unknown session 时清 localStorage + 清 error + 返回新对话，不再显示红色错误条。

### 资源库（Library.tsx）
- 根因：全局 button 固定 height:32px 导致 image-card / settings-link 等内容溢出重叠；资源库图片卡片高度塌陷、文件名/目录/大小叠在一起。
- 图片卡片：真实缩略图懒加载（IntersectionObserver + libraryPreview，传相对路径修复预览 400），缩略图 4:3、object-fit:cover，文件名 2 行 clamp，目录+大小独立单行省略，卡片 height:auto，网格对齐。
- 文件/链接列表行 height:auto、min-height；tablist/tab/aria-selected；骨架屏；空态文案与引导；根目录路径中间省略 + title 全路径。
- 后端 _LIBRARY_SKIP_DIRS 增加 build/resources/release/coverage/target/__MACOSX/.next/.nuxt/.cache/.turbo，避免 SDK/构建图标污染用户资源库。

### 全局与逐页修复
- 全局 button: min-height:32px; height:auto（修复 Settings 常用设置列表重叠、Library/卡片内按钮被固定高度挤压）；.main 底部留白 56px；设置侧栏 entry[aria-current] 高亮；settings-link min-height:44px。
- Agents：表单卡片头部常驻创建/保存按钮；分区添加空值禁用；上移/下移 aria-label。
- Cron：无任务时任务详情提示“创建任务后在此查看详情。”；创建操作栏 form-actions。
- 全站逐页截图审计（chat/sessions/agents/connections/market/library/cron/workspaces/mcp/gateway/models/config/settings）并修复系统性按钮高度/底部安全区问题。

### 运行时审计（Electron smoke）
- seed Smoke Workspace + 两个会话 + smoke.png 后运行：
  - checkSidebarLayout：sidebar footer 可见且不与 workspace-list 重叠（footerOverlap=false）。
  - checkWorkspaceMenu：hover 信息卡出现；会话菜单包含“删除会话”；Escape 关闭 popover。
  - checkLibraryLayout：卡片存在、缩略图加载、缩略图/文件名/目录大小几何无重叠、卡片之间无重叠。
  - 全页面 a11y issueCount=0。

## v0.65 对话推理强度完整 7 档（r65）

- Chat 输入区“推理强度”下拉展示后端 `REASONING_EFFORTS` 全部 7 个取值的中文标签：默认（""）、关闭（none）、最低（minimal）、低（low）、中（medium）、高（high）、最高（xhigh）；会话持久化与 provider payload 仍透传原始 token。

## v0.66 上下文管理对齐 Hermes（r66）

- 真实 token 统计：`context_accounting.py` 解析 OpenAI/Anthropic usage（prompt/completion/total/cached），provider usage 锚定 + 新增消息正增量；每会话持久化到 `<home>/context_usage/<session>.json`（0600）；`build_messages`/自动压缩/警告使用真实计数，字符估算仅回退。
- 类型化摘要输入：`build_typed_summary_messages` 保留真实 user/assistant/tool 角色并修复 tool_call/tool 配对，工具输出不能伪造 `[USER]:` 进入摘要指令（`typed_summary_input` 默认开启）；旧 `build_summary_messages` 保留兼容。
- 摘要路由韧性：`context_resilience.py` 的 `SummaryRouter` 支持单路由超时（daemon worker）、备用路由回退、refusal/empty/overflow/auth/quota 分类、context overflow 减半重试、超时冷却与确定性固定（timeout streak 后不再卡死）；尝试遥测写入 `compaction.summary_attempts`。
- 恢复指针与归档：裁剪旧工具输出时保留 `session_search(session_id=..., role_filter='tool', detail='full')` 指针；`session_search` 支持读取原始 append-only 事件（包括已被压缩/裁剪遗忘的 tool_result）、`role_filter` 与 `detail=full`。
- 技能安全：旧 `skill_view` 正文不被裁剪；摘要中写入 `Skill Safety Rule` 要求重新 `skill_view` 加载。
- 工具后裁剪（post-tool prune-only）：`tool_prune` 事件以 overlay 方式把旧工具输出替换为 stub，不重写原始事件；原始内容仍可通过 session_search 恢复；触发后重置 usage anchor。
- 空闲压缩（idle compaction）：`idle_compaction_seconds > 0` 且会话空闲超过阈值、token 达到约半阈值时，下回合前先压缩，事件带 `auto_reason="idle"`。
- 检查点与锁：`context_checkpoint.py` 压缩前写入带 checksum 的 0600 检查点（默认保留 20 份）；`context_checkpoint_required` 时写入失败 fail-closed 发出 `compaction_failed`；`CompressionLock` 每会话互斥并回收 stale lock，冲突发出 `compaction_skipped reason=locked`。
- 上下文报告：`context_report` 增加分类统计（system/skills/memory/project/git/repo_map/goal/tools/history）、`threshold_tokens`、`remaining_tokens`、`usage`、`tokens_source`；runtime 报告读取持久化 usage 与工具 schema。
- 配置：`config.py`/`configschema.py` 增加上述开关并在 Config 页可调。
- 新测试：tests/test_r66_context_hermes_parity.py（17 tests）。

## v0.67 @ 上下文引用展开（r67）

- `context_refs.py`：支持 `@file:`、`@folder:`、`@image:`、`@link:` 行级引用展开为有界上下文块，保留原始引用行。
- 安全边界：文件/目录/图片限定在工作区根内；拒绝 `.env`、`.ssh/.aws/.gnupg`、`*.pem/*.key`、credentials/secrets/token 等敏感路径；二进制/非 UTF-8 跳过；单引用与总预算截断；`@link:` 仅允许 http/https、拒绝 loopback/私网/本地域名并在 DNS 解析阶段 fail-closed；不内联图片 base64。
- AgentLoop 在模型调用前展开并发出 `context_references` 事件（记录 references/skipped）；`context_references` 可配置开关。
- 新测试：tests/test_r67_context_refs.py（4 tests）。

## v0.69 上下文管理 v2 Phase 1（r69，事务化与 fail-closed）

- 事务事件：`compaction/start` → `compaction`（单一提交事件，兼容旧事件名）→ `compaction/end`；start 只持有锁并记录 base_generation/base_seq/owner；commit 携带 compaction_id、trigger、base_generation、surface_generation、shadowed_seqs、shadowed_range、start_seq、degraded 等；end 记录 success/error。
- `SessionLog.surface_generation()`：统计 surface 替换事件（compaction/tool_prune/checkpoint/restore）；`compaction/start|end` 不改变投影和 generation。
- 崩溃恢复：`SessionLog.active_compaction_start()` 检测未闭合 start；`SessionLog.recover_orphan_compaction()` 在 `SessionStore.open` 时对 dead/missing owner 的 start 追加 `compaction/end(error=orphan_start)`，不删除/改写历史；当前进程 active start 视为 busy。
- Fail-closed：默认 `context_degraded_fallback=false`；摘要截断（max chars/finish_reason=length）、确定性回退、未缩小（tokens_after >= tokens_before）、摘要期间 surface/seq/generation 变化（changed）、无安全范围均拒绝提交；摘要期间变化返回 compaction_blocked changed 并 end(error=changed)。
- 显式降级：`context_degraded_fallback=true` 允许 truncated/deterministic 摘要提交，但 commit 标记 degraded/degraded_reason。
- 恢复阶梯：自动压缩被阻塞时发 `compaction_blocked` 并在本 turn 锁存不重复尝试（下一 turn 重置）；provider overflow 且压缩阻塞时发 `context_overflow_unrecoverable` 并返回明确的 turn_aborted/provider_error，不循环重试。
- Provider：`ProviderResponse.finish_reason` 支持（mock/dict/OpenAI complete+stream），用于 length/max_tokens 截断判定。
- 配置：DEFAULTS/configschema 新增 `context_degraded_fallback`（默认 false）及中文说明。
- 兼容：旧 `compaction`/`tool_prune` 日志与投影继续工作；CLI/Desktop 旧 API 返回字段保持。
- 测试：tests/test_r69_context_transaction.py（12 tests）+ 更新 r15/r5 中依赖默认确定性回退的旧测试（显式 context_degraded_fallback=true / 为 overflow 测试提供可压缩历史）。

## v0.70 上下文管理 v2 Phase 2-5 核心（r70）

- Phase 2 ContextMeter / route policy / threshold 公式 / model_switch compaction / answered route 来源。
- Phase 3 cache-aligned 摘要、head/tail pruner、工具输出归档、context_images offload 投影。
- Phase 4 ContextFactLedger/DriftGuard、staged_compact ledger 回填、checkpoint restore branch/inline、compaction timeline/health report。
- Phase 5 scripts/context_eval.py 长程 deterministic eval；618 tests。

## v0.71 上下文管理 v2 加固（r71）

- meter/route/catalog 接入 loop、ledger 持久化+provenance、answered-route 摘要路由、summary capability/cache 标注、摘要脱敏+schema 校验、thrash 冷却、cache-aware prune、archive index/retention、checkpoint 脱敏+保留、boot_id 锁、section 预算、图片 token 计量、metrics、CLI restore/list-checkpoints、session_search archived。

## v0.72 上下文管理产品化收尾（r72）

- 桌面“设置 → 上下文管理”：指标、压缩时间线、检查点列表、分支/原地恢复；后端 checkpoints/restore API 含路径穿越校验。
- live 长程评测 `scripts/context_eval.py --live`（deepseek-flash rounds=1 通过，密钥不输出）。
- provider-aware 图片 offload 接入 loop（文本 provider 全 offload，视觉 provider 预算保留最新，事件 image_offload）。

## v0.73 桌面上下文管理页 Smoke 回归（r73）

- Electron smoke 点击设置→上下文管理，校验会话选择、指标、时间线、检查点/报告渲染及 a11y=0；结果暴露 settings_context。

## v0.79 审计 P0/P1 收口（r79）

- FallbackProvider：转发 model（complete/stream）、线程安全电路熔断（failure_threshold/cooldown/max_errors）、部分流式输出后不跨 provider 拼接；build_provider_chain 读取配置。
- context_eval live：摘要消息以 `[compaction summary]` 前缀重建（与 SessionLog 投影一致），pinned constraints 以 prompt_instructions 注入摘要提示词但不进入 `[instructions]` 标记/截断预算；live rounds=2 retention=1.0。
- 取消：AgentLoop 把 cancel_event 传入 provider complete/complete_stream；HttpTransport 提供 abort/start_cancel_watch 关闭 socket；CLI REPL 流式输出、运行中输入=steer、/cancel|/stop 与 Ctrl-C=interrupt、审批通过 stdin 分发器处理。
- 持久任务：TurnJobManager 写 `<home>/turn_jobs/<id>.json` + events jsonl（5MB 轮转、最多120条）、重启后加载已完成任务、running 任务恢复为 interrupted 并追加 turn_aborted(crash_recovered)、跨进程 turn_locks 文件锁、idempotency_key、SSE 继续按 seq 游标。
- 成本与配额：costs.py 定价表（globs，cache 读写比例）、会话/每日账本、session/daily/agent 预算与 warn/block 事件、`/api/v1/costs`；默认 artifact 30 天/500MB、checkpoint 30 天、辅助 JSONL 轮转、session log 大小告警。
- 提示词：prompts.py 版本化模板（identity/guidelines/summary/pinned/subagent contract），每 turn 持久化 prompt_built + 0600 快照；scripts/prompt_eval.py。
- 规划与调度：planner.py 结构化任务 DAG（依赖/状态/owner/acceptance/next ready，tool `plan`，提示词注入）；cron max_retries/backoff/dead/dead_at/notify_url 死信 HTTP 告警。
- 记忆与检索：FTS5 trigram（>=3 字，短查询回退 LIKE）；MemoryStore workspace/agent 作用域与 meta.json 溯源/TTL；memory_refresh_policy。
- 可观测：tracing trace_id/parent_trace_id（Thread 事件与子代理结果）；errors.py 错误分类；metrics 聚合与 `/api/v1/metrics`；eval_gate baseline；live-eval workflow。
- 多代理：子代理 durable job + 背景结果 outbox 下次父线程投递、stale 恢复、worktree 隔离（权限/工具 root 重绑）、reviewer contract 重试与 contract_failed、agent_bus 黑板/收件箱、trace 字段。
- 业务安全：auth.py 多用户 token（admin/operator/viewer RBAC）、audit.jsonl、CLI users/audit、/api/v1/users|audit；connector_request（白名单 base_url、token 注入、相对路径、默认禁写）；Feishu/QQ 入站解析 + /webhook/inbound/<platform>；webhook send_url 双向；supply_chain_check.py 许可清单与签名 manifest。
- 测试：tests/test_r79_audit_closure.py 31 项；全量 705 通过；E2E 全通过；live eval/token eval 实测通过。

## v0.80 核心审计 P0/P1 修复（r80）

- 安全：`auth.authorize` 与 `desktop_api.dispatch` 在角色检查前统一解码/规范化路径（防 `%75sers` 绕过）；`_ADMIN_WRITE_PREFIXES` 扩展至 mcp/cron/trusted/import/connections/webhooks/gateway；未信任项目配置忽略 connector_endpoints/connector_write_enabled/trust_project_*；connector_request 拒绝重定向；console cookie 密钥改为 home 下 0600 随机持久密钥；入站 webhook 支持 Feishu header.token 与 QQ Bearer。
- 引擎/协作：`Thread.next_op` 忽略空唤醒；`kernel.emit` 逐监听器隔离异常；`Thread.stop` 置 interrupt 以取消在飞 provider；cancel watch 在响应关闭后退出；`SessionLog.messages` 投影 subagent_result；`delegate_task` 暴露 timeout/fork/isolation/require_structured 且有界后台线程池；FallbackProvider 按回退 provider 自身模型名请求。
- 调度/成本/评测/CI：desktop_backend 启动 cron 周期 tick 线程；agent 模式 cron 超时/中止判失败；`notify_url` 走 `validate_outbound_url`；成本账本跨进程文件锁 + 唯一临时文件名；recall.recovery 改为真实关键词检索并加负对照；CI desktop matrix 增加 macos-latest 使 Electron smoke 生效。
- 桌面：`streamRunEvents` 客户端按 seq 合并增量帧；运行中输入改为 steer；`/cancel|/interrupt|/stop` 在输入框直接生效。
- 测试：`tests/test_r80_audit_fixes.py` 17 项；全量 722 tests OK；E2E/E2E 桌面 smoke 全绿。
- r80 补丁：Anthropic base_url 缺路径时自动补 /v1；tool_result 事件带 duration_ms；turn job 记录 trace_id 且 journal 只写持久事件（delta 仅内存供 SSE）；legacy /api/chat 与 /compact 使用跨进程 turn lock + runtime_cache；app_server thread/resume 复用活跃线程；`context_degraded_fallback_on_overflow` 可选开启溢出降级摘要；`injected_plan_max_chars` 限制 plan/goal 注入；Feishu 入站配置 encrypt_key 时校验 X-Lark-Signature 并显式拒绝加密体。测试 724。

## v0.81 ROI 八项（r81）

- 记忆：`MemoryStore.apply` 全程 file lock（并发不丢条目）；记忆/元数据 0600 + 唯一临时文件；分隔符 `\n§\n` 转义防伪造条目。
- SQLite：`configure_sqlite()` 对 sessions.db / projects.db / executions.db 启用 WAL + busy_timeout=5000 + synchronous=NORMAL。
- MCP：默认 trust 由 full 改为 prompt（需审批），未知值 fail-closed 为 prompt。
- Guardian/规则：安全命令按整词匹配（`ls` 不再放行 `lsof`），拒绝重定向与 `find -exec/-delete`；规则 pattern 需精确或边界匹配（目录前缀以 `/` 结尾）。
- 敏感路径：`is_sensitive_path` 覆盖 `/etc/shadow|gshadow|sudoers`（含 /private 别名）与任意层级的敏感目录；read_file/grep 同等检查并跳过敏感文件。
- Prompt 快照：每次实际构建/重建 hash 变化即记录（压缩重建、goal/plan 变化），不再只在回合开始。
- Plan/goal：按文件 mtime+size 缓存（步内 prompt 稳定），两者共用 `injected_plan_max_chars` 预算。
- Benchmark：`scripts/external_bench.py` + 5 个外部风格任务数据集，`external_baseline.json`（deepseek-flash 1.0，阈值 0.8）纳入 eval_gate（存在性、数据 hash、pass@1）；Electron smoke 新增真实流式 run + SSE 帧消费断言。
- 测试：`tests/test_r81_roi.py` 13 项；全量 737 测试通过。

## v0.82 项目级 Skill 管理（r82）

- 目录：`<project>/skills/` 作为项目级技能库（`<skill>/SKILL.md` 或 `<pack>/<skill>/SKILL.md`），配 `registry.json`（来源/版本/sha256）、`INDEX.md`、`README.md`、`.hub/lock.json`。
- 管理：`ProjectSkillManager`（skill_manager.py）提供 create/install/remove/sync_pack/verify/index；install 复用 SkillHub 安全检查；`scripts/manage_skills.py` 与 `fish skills --project ...` 为命令行入口。
- 运行时：SkillLibrary 根顺序 cwd/skills → cwd/.fish_harness/skills → home/skills；项目 skills 存在时 save 默认落项目目录；SkillHub.library() 优先级修正并与运行时一致，支持 skills_root。
- 迁移：`skills/software-development/` 为 Hermes `~/.hermes/skills/software-development`（v3.13.4）移植，567 文件 / 69 技能，排除 .git/.hermes/.state；tree sha256 记入 registry。
- 测试 748。

## v0.83 综合加固（r83）

- Skills：verify --hashes、eval_gate 技能校验、index_text 按 pack 分组全量可见。
- 持久化：仅撕裂尾修复（完整旧行不破坏）、fsync、orphan 恢复与 append 同锁、Thread.stop end-seed 幂等、磁盘 job 缓存 mtime/status 刷新、崩溃恢复事件落盘。
- 工具：cd 跟踪的敏感路径检测、原子写、apply_patch 回滚、read_file/shell 输出上限、shell 超时杀进程组、hooks 失败策略/matcher 错误/timeout 容错。
- 错误：approval_policy auto/never、requires_approval 生效、loop error 统一分类+脱敏、provider 错误脱敏、SSE error 帧抛错、mcp_error 事件。
- 多 Agent：子代理继承 instructions/memory/skills/goal+plan；reviewer 工具集扩展；worktree 可选清理；agent_bus 文件锁+inbox 身份约束。
- 模型：max_tokens 全 api_mode、Retry-After ≤60s、use_model_catalog 默认 True、Hermes transport_unsupported 标记。
- 桌面/发布：SSE id/retry + active-run 重附着；CI skills verify + SBOM；scripts/sbom.py；README 拆分 docs/CHANGELOG.md。
- 测试 767。

## v0.84 桌面续传与发布/skills/错误闭环（r84）

- 桌面：parseSseFrame；SSE id/seq 游标断线续传（最多 3 次）；activeRun AbortSignal + 会话切换竞态守卫。
- 发布：scripts/release.py（check/bump/prepare/tag）；CI release check；SBOM 传递依赖；README r80–r83 迁入 docs/CHANGELOG.md。
- Skills：verify --strict；diff_pack / sync-pack --dry-run；registry source_path + update；index_text 预算压缩 + "+N more"。
- 错误：redact_text（Bearer/api_key/token/secret/password）；loop 全错误事件脱敏；provider 错误 from None 断链。
- 持久化：FISH_SESSION_FSYNC 开关；cleanup_corrupt；latest_for_session 扫 200 job 选运行中。
- 测试 780。

## v0.85 侧栏流式与架构拆分（r85）

- 右侧栏侧栏对话改为 SSE 流式 + 停止/取消 + 审批（纯逻辑 sideChat.ts）。
- desktop_api/cli/loop 拆分：helpers/routes、helpers/commands、utils+3 mixins；入口保留 re-export 与既有契约字符串。
- broad except：328→6（带注释边界），其余改显式元组 + 策略测试。
- i18n：zh-CN/en-US 字典 + useLocale + Settings 语言切换 + 侧栏对话接入 t()。
- 测试 787。

## v0.86 真实大模型 E2E 修复（r86）

- staged 压缩摘要 prompt 增加按被压缩内容比例计算的长度预算（≤max_summary_chars、下限 300），保持 fail-closed。
- POST /sessions 默认使用配置 model/provider；legacy "echo" 占位不再覆盖真实配置。
- deepseek_scenarios_e2e compaction 步骤加长到 4 轮并断言 tokens 减少；新增 tests/test_r86_live_e2e.py。
- 真模型 deepseek-flash 全链路 E2E 通过；离线 791 tests。
