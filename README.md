# fish_harness

A plugin-kernel agent harness platform in pure Python (stdlib only, Python ≥3.10) that synthesizes the architecture of **Hermes Agent**, **OpenAI Codex CLI**, **Claude Code** and **DeepSeek Harness**.

- Research notes on the four systems: `docs/RESEARCH.md`
- Full design (Chinese, mapped to modules): `docs/DESIGN.md`
- Independent review: `docs/REVIEW.md`

## Features

| Area | What you get |
|---|---|
| Kernel | Services + typed event bus (`emit` / `bail` / `serial` / `waterfall` around-middleware) + reversible plugin scopes |
| Sessions | Append-only JSONL logs as single truth, message projection, resume, fork, replay |
| Protocol | `Thread.submit(Op)` / `next_event()` decoupled engine; CLI, JSONL `exec` and JSON-RPC `app-server` share one event stream |
| Loop | Condition-driven turn/step, steering, hooks, auto-compaction, provider error isolation |
| Tools | Segmented pipeline (pre-execute → permission → approval → execute → redact → truncate → post-execute), concurrent read-only round, Codex-style `apply_patch` with anchors + fuzzy matching |
| Safety | `read-only` / `workspace-write` / `danger-full-access`, rule DSL `deny>ask>allow`, path + sensitive-path guard, approval gate, fail-closed Guardian, macOS Seatbelt sandbox |
| Extensions | Hooks (command + in-process, matcher + failure policy), skills (`SKILL.md`, progressive disclosure, `skill_manage`), memory (bounded, frozen snapshot, workspace/agent scopes, TTL/provenance, FTS session search), structured `plan` DAG, compaction, subagents (isolation/worktree/durable jobs/blackboard/roles), MCP + OAuth |
| Config | Layered profiles/bundles (`~/.fish_harness`, project `.fish_harness`), env overrides, OpenAI-compatible provider plus deterministic offline `mock`/`echo` providers |

## 跨平台桌面端（apps/desktop）

默认桌面实现已改为 Hermes 风格的 **Electron + React/TypeScript 渲染层 + 本地 Python HTTP 后端**，面向 macOS / Linux / Windows：

```sh
cd apps/desktop
npm install
npm run build
npm start          # Electron 桌面窗口
npm run smoke      # 隐藏窗口 + 本地后端端到端自检（echo provider）
npm run dist:mac   # macOS dmg / zip（electron-builder）
npm run dist:win   # Windows nsis（electron-builder）
npm run dist:linux # Linux AppImage / deb（electron-builder）
```

SwiftUI macOS legacy 实现已在 r57 完成 Electron 功能迁移后移除；Electron 是唯一桌面主线（迁移清单见 `docs/ELECTRON_MIGRATION.md`）。

## Quick start

```sh
cd ~/fish_harness
./fish doctor                                     # environment report
./fish run "hello" --provider echo --cwd .        # one-shot run (offline echo provider)
./fish exec "hello" --provider echo --cwd .       # JSONL event stream
./fish repl --provider echo --cwd .               # interactive REPL
./fish app-server --provider echo --cwd .         # JSON-RPC over stdio
./fish sessions list
./fish skills list
python3.11 -m unittest discover -s tests -v       # full unittest suite
```

Install as a package (optional):

```sh
python3.11 -m pip install -e .
fish doctor
```

Use a real model (OpenAI-compatible):

```sh
OPENAI_BASE_URL=https://api.example.com/v1 OPENAI_API_KEY=... \
  ./fish run "summarize README.md" --provider openai --model your-model --cwd .
```

## Slash commands (CLI REPL + desktop composer)

One registry (`src/fish_harness/commands.py`, served to the desktop via `GET /api/v1/commands`)
drives `/help`, the CLI REPL and the desktop composer autocomplete (`/` prefix menu):

| Command | Aliases | CLI | Desktop | What it does |
|---|---|---|---|---|
| `/help` | | ✓ | ✓ | 列出当前端可用命令 |
| `/new` | `/reset` | ✓ | ✓ | 新建对话（新会话） |
| `/compact [指令]` | | ✓ | ✓ | 压缩上下文，可带聚焦指令 |
| `/title [标题]` | | ✓ | ✓ | 查看或设置当前会话标题 |
| `/fork` | `/branch` | ✓ | ✓ | 分叉当前会话并切换过去 |
| `/skills [关键词]` | | ✓ | ✓ | 列出或搜索已安装技能 |
| `/model [模型名]` | | ✓ | ✓ | 查看或设置当前模型 |
| `/reasoning [档位]` | | ✓ | ✓ | 查看或设置推理强度（`default`/`none`/`minimal`/`low`/`medium`/`high`/`xhigh`） |
| `/status` | | ✓ | ✓ | 会话、模型、推理、智能体、消息数 |
| `/usage` | | ✓ | ✓ | 上下文占用与历史/提供商用量的报告 |
| `/export` | | ✓ | ✓ | 导出当前会话为 Markdown（CLI 写入当前目录；桌面下载文件） |
| `/side` | | | ✓ | 打开右侧栏“侧栏对话” |
| `/quit` | `/exit` `/q` | ✓ | | 退出 REPL |

未识别的 `/...` 输入照常作为普通消息发送；CLI 中 `/export` 写入当前工作目录，桌面端触发浏览器下载。

## Example: programmatic use

```python
from fish_harness.agent import FishAgent
from fish_harness.providers import MockProvider
from fish_harness.types import ToolCall

agent = FishAgent.create(
    cwd=".",
    provider=MockProvider([
        {"text": "", "tool_calls": [ToolCall("c1", "read_file", {"path": "README.md"})]},
        {"text": "README describes fish_harness."},
    ]),
)
print(agent.run("What is this repo?"))
agent.close()
```


## Platform layer (v0.2)

`fish` now ships the Hermes-equivalent platform surface on top of the agent core:

- Model / config: `fish config show|get|set|unset|path|init`, `fish model show|list|set`,
  `fish provider list|add|remove` (`custom:<name>` providers, `key_env`, `models`,
  `default_model`, `fallback_providers` chain, `${VAR}` / `${env:VAR}` expansion).
- Profiles: `fish profile list|create|use|current|show|delete` — every profile is a full
  isolated home under `<home>/profiles/<name>` (flag > `FISH_PROFILE` > `active_profile` > default).
- Workspaces & partitions: `fish workspace add|list|show|use|current|remove|folder-add|folder-rm|resolve`
  (sqlite `projects.db`, longest-prefix path resolution, folder partitions).
- Agents: `fish agent create|list|show|use|current|update|rm|clear-active`, `--agent` on
  run/exec/repl. Persona (`SOUL.md`), model/provider, skills subset, toolsets, disabled tools,
  permission mode and workspace binding are applied at runtime.
- Conversations: `fish sessions new|list|show|fork|rename|pin|unpin|archive|delete|search|stats`
  (sqlite index, incremental sync, message search, resume through the JSONL log).
- IM gateway: `fish gateway status|routes|adapters|pairs|pair-approve|run` — pluggable adapters
  (memory, filequeue, HTTP webhook), salted-hash pairing codes with TTL/rate-limit, allowlist /
  allow-all / pairing authorization, per-session serial queues, delivery ledger.
- Cron: `fish cron add|list|show|pause|resume|rm|run|tick|logs` — 5-field cron / interval / once; templates, pause/resume/run-now, execution log with `duration_ms`, retry/backoff (`--max-retries`, `--retry-backoff`), dead-letter state (`dead`) and optional `--notify-url` webhook alert
  schedules, jobs.json + executions.db, at-most-once tick, script and agent-prompt jobs.
- Skill hub: `fish skills list|view|search|install|update|uninstall|audit|taps|tap-install` —
  install from local dir / zip / URL SKILL.md / taps with traversal, symlink, size and private-key
  guards; `.hub/lock.json` ledger; `audit` detects tampering.
- Plugins: `fish plugins list|show|enable|disable|install|remove|loaded` — `plugin.yaml`/`plugin.json`
  manifests, `register(ctx)` (tools, hooks, commands, `plugin:<plugin>:<skill>` skills, `on_unload`),
  project + user discovery, reversible unload, `plugin-data/<name>/` state.
- MCP: `fish mcp list|add|test|rm|enable|disable` — config-driven stdio and HTTP servers (protocol
  2025-06-18), `tools.include/exclude`, failure isolation, `mcp__<server>__<tool>` naming with 64-char cap,
  lazy startup with refcounted shared clients across runtimes, redacted stderr logging, resources/prompts
  endpoints and OAuth 2.1 (PKCE authorization-code + refresh/client-credentials) for HTTP servers.
- **DeepSeek Harness design language**：Electron 桌面完整采用 DeepSeek Harness 设计系统（light 默认）——白色主画布、#f9fafb 侧栏 + 蓝紫 wash、DeepSeek 蓝 rgb(65,118,230)、系统字体栈与 SF Mono、4/8/12/16/20/28px 圆角、elevation soft/panel；280px 侧栏（品牌、全宽「新建对话」、导航、工作区浏览器紧贴导航下方）、748px 居中聊天列、28px 圆角输入卡、底部工具行与 32px 圆形发送/添加按钮、扁平消息流与右侧栏；dark 主题使用 DeepSeek dark tokens。只写接口/路径，不落明文密钥。
- **Electron Desktop App** (`apps/desktop`): Electron + React/TypeScript renderer + local Python
  HTTP backend, the only long-term desktop implementation across macOS/Linux/Windows. Sidebar:
  对话 / 智能体 / 连接 / 技能与插件 / 资源库 / 例行任务 + 工作区浏览器 + 固定设置入口；二级页面
  概览 / 会话 / 工作区管理 / 模型与 Providers / 配置 / 网关 / MCP / 设置（配置档案、外观与键位、
  项目信任、诊断）。Chat supports streaming, tool approval, hidden-by-default reasoning
  (`show_reasoning` config toggle), attachments (files/photos/link/folder), slash commands,
  session menu, workspace browser, and a right panel with 概览 / 文件 / 变更 / 终端 / 浏览器 /
  侧栏对话. Native directory/file dialogs via `fishDesktop.selectDirectory` / `selectFiles`.
  `npm run smoke` drives a headless Electron window (backend + renderer + 14 pages + narrow/wide
  layout + config schema). `--smoke` legacy Swift runner is retired. See "Desktop App" below.
- Web console (optional): `fish desktop [--overview] [--host 127.0.0.1] [--port 8765] [--token «redacted-secret» —
  single-page HTML dashboard (titles rendered via textContent) plus JSON API and chat; non-loopback
  binding requires an explicit token (`X-Fish-Token` header or HttpOnly cookie set by `/login`; `?token=` is rejected); app-server gained
  `sessions/list`, `agents/list`, `workspaces/list`, `cron/list`, `skills/list`, `plugins/list`,
  `mcp/list`, `gateway/status`.
- Hardening: delete/uninstall/remove validate names before touching paths; profile delete clears the
  active pointer; MCP `trust` is enforced (`full` / `prompt` approval / `deny`); expired pairing
  codes are pruned; agent toolsets are validated; `--profile` works before or after the subcommand.

## Context management & skill learning

fish_harness keeps one append-only JSONL session log and projects a compacted model view from it (staged context engine, default on in `FishRuntime`). The full capability matrix and historical round notes (r1–r79, context compaction v2, checkpoint/restore, ledger, retention, skill learning) live in [`docs/CHANGELOG.md`](docs/CHANGELOG.md).

- Quick highlights: head/tail protection, tool-output pruning with artifact spill, transactional fail-closed compaction, context ledger + checkpoint/restore, cache-aligned summaries, provider-native image offload, skill library with progressive disclosure and curator.

## Desktop App (Electron — macOS / Linux / Windows)

```
cd apps/desktop
ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ npm install   # mirror only needed in CN networks
npm run typecheck
npm test
npm run build
npm start             # Electron desktop window
npm run smoke         # headless Electron + backend self-check (14 pages, narrow/wide, config schema, chat)
npm run dist:mac      # macOS dmg / zip (electron-builder)
npm run dist:win      # Windows nsis
npm run dist:linux    # Linux AppImage / deb
```

- Python backend remains zero-third-party-deps; Electron renderer is React + TypeScript + Vite.
- Data lives in `~/.fish_harness` (override with `FISH_HARNESS_HOME`); workspace cwd defaults to
  the repo root (override with `FISH_DESKTOP_CWD`).
- Electron main generates `FISH_CONSOLE_TOKEN`, starts
  `python -m fish_harness.desktop_backend --home … --cwd … --port 0`, parses `FISH_CONSOLE_PORT=`
  from stdout, and terminates the backend when the app quits. The renderer talks to the REST API
  at `/api/v1/*` with `X-Fish-Token`.
- Native file/folder dialogs are exposed through `window.fishDesktop.selectDirectory` /
  `selectFiles` / `openExternal` (preload + IPC).
- `npm run smoke` verifies hidden Electron renderer ready, narrow 400px chat-only layout, wide
  primary nav + workspace browser + right tabs (no 轨迹/收件箱/审阅), all 14 pages render, config
  schema contains `show_reasoning` default false, and backend `/overview` + `/chat` work.
- SwiftUI macOS legacy was retired in r57 (`desktop/` and `dist/FishHarness.app` removed).

## Layout

```
fish                      zero-install launcher
src/fish_harness/
  kernel.py               services/events/effects (Cordis-like)
  config.py               layered profiles/bundles
  types.py                Message/ToolCall/Op/Event
  session.py              append-only JSONL session store (projection/fork)
  thread.py               Op/Event queues (UI-agnostic engine seam)
  loop.py                 agent loop (turn/step, steering, compaction, hooks)
  prompt.py               ordered prompt sections + strict variables
  providers.py            mock / echo / OpenAI-compatible
  tools.py                registry + execution pipeline
  builtin_tools.py        read/write/edit/apply_patch/shell/glob/grep
  patch.py                Codex-style apply_patch
  permissions.py          modes, rule DSL, approval, Guardian
  sandbox.py              macOS Seatbelt profile + wrapper
  hooks.py                lifecycle hooks (command + in-process)
  skills.py               SKILL.md library (progressive disclosure)
  memory.py               bounded MEMORY.md/USER.md with frozen snapshot
  compaction.py           prune + summarize
  subagents.py            isolated children, filters, depth, background
  mcp.py                  MCP stdio JSON-RPC client
  app_server.py           JSON-RPC app-server
  agent.py                runtime assembly + FishAgent facade
  cli.py                  `fish` CLI
  context.py              staged context engine (tail budget, pruning, rolling summary, report, window resolver)
  repomap.py              budgeted Python symbol map (ast)
  goals.py                persistent per-session goal/task ledger
  hermes_catalog.py       bundled Hermes provider/model catalog loader + search
  hermes_import.py        import Hermes config.yaml providers/model/env keys
  configschema.py         grouped typed config schema for the desktop Config page
  data/hermes_catalog.json.gz  338 providers / 10248 models (Hermes models.dev snapshot)
  learning.py             skill standards, usage ledger, curator, /learn prompt, learning journal/graph
  desktop_api.py          /api/v1 REST router used by the desktop app
  desktop_backend.py      desktop backend entry (prints FISH_CONSOLE_PORT=)
  commands.py             slash-command registry shared by CLI REPL + desktop composer
  settings.py models.py profiles.py workspaces.py agents.py conversations.py
  gateway.py im.py scheduler.py skillhub.py pluginsys.py webui.py
apps/desktop/             Electron + React/TypeScript desktop (唯一桌面主线; electron-builder mac/win/linux)
tests/                    unittest suite (offline; Swift legacy UI assertions retired in r57)
docs/                     RESEARCH.md, HERMES_STUDY.md, DESIGN.md, REVIEW.md
```

## Security defaults

- Local console/desktop API: `desktop_backend` always generates a high-entropy token when none is provided and enforces `X-Fish-Token` on every request; `ConsoleServer(require_auth=True)` is fail-closed when the token is empty. Host and Origin are restricted to loopback, and POST/PUT/PATCH bodies must be `application/json` (CSRF defense). The Electron main process generates `FISH_CONSOLE_TOKEN` and the renderer sends it on API/SSE requests; `npm run smoke` uses the same auth path.
- Project trust: project-level `.fish_harness/hooks.json` and `.fish_harness/plugins` are not loaded unless the project is explicitly trusted (`POST /api/v1/trusted-projects`, stored 0600 in `<home>/trusted_projects.json`) or the explicit `trust_project_hooks` / `trust_project_plugins` config flag is set.
- Worktree operations are confined to the repository parent directory, branch names are validated, and git arguments use `--`. MCP imports reject sensitive paths and files >1 MB; plugin index URLs reject loopback/private/link-local hosts and redirects; remote pairing claims are rate-limited (5 failures/60s → 429).
- Default permission mode is `workspace-write`; writes outside the workspace are denied.
- Hard guards run before the rule DSL and cannot be overridden by `allow` rules: sensitive paths (`~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.config`, private keys, credentials), workspace escape, read-only mode, destructive shell patterns, and shell commands touching sensitive paths. Shell path checks normalize `~`/`$HOME`/`${HOME}`, literal variable assignments, trivial `$(echo ...)`/backticks, brace expansion and globs resolved against the tool cwd; the macOS Seatbelt profile additionally denies reads of sensitive home directories at the OS level.
- `ask` decisions without an interactive approver are denied (fail-closed); the REPL prompts `Allow? [y/N]`.
- Shell commands run inside a macOS Seatbelt profile (writes restricted, network denied, sensitive home directories unreadable) when `sandbox-exec` is available; on other platforms the gap is reported explicitly and protection is policy-layer only.
- Secrets are redacted before truncation, so a secret split across the truncation boundary cannot leak.
- MCP servers configured under `mcp_servers` start lazily on the first turn (`ensure_mcp_ready`) and share refcounted clients across runtimes with the same server config/cwd/home; subagents return structured results (summary/files/decisions/todos/verification) and background subagents inject them into the parent stream as `subagent_result` events.
- Provider transport: keep-alive connection pool with stale-socket retry, explicit `provider_proxy`/env proxy support, Anthropic prompt-cache breakpoints (`prompt_cache`), Responses `prompt_cache_key`, and Anthropic extended thinking mapping (`thinking_budget_tokens` or `reasoning_effort`). Token meter real-provider acceptance: `python3.11 scripts/token_meter_eval.py` (max error <15%); offline benchmarks: `python3.11 scripts/bench.py --quick`.
## P0/P1 audit closure (r79)

- Fallback provider: model argument forwarding (complete + stream), thread-safe circuit breaker (`fallback_failure_threshold`, `fallback_cooldown_seconds`, `fallback_max_errors`), bounded error log, and no provider switch after partial stream output.
- Context eval: live harness reconstructs the production `[compaction summary]` projection (no re-ingestion of summary markers as user facts) and injects pinned constraints into the summary prompt; `scripts/context_eval.py --live --rounds 2` passes (retention 1.0 on deepseek-flash).
- Interrupt/cancel: loop passes `cancel_event` into provider calls; streaming/non-streaming transport aborts sockets; CLI REPL streams deltas, accepts typed steering while a turn runs, `/cancel|/interrupt|/stop` and Ctrl-C interrupt the turn.
- Durable desktop jobs: `turn_jobs/<id>.json` + `<id>.events.jsonl` journal (5 MB rotation, max 120 jobs), resume of completed jobs after restart, crashed running jobs become `interrupted` + `turn_aborted: crash_recovered` in the session log, cross-process per-session file lock, optional `idempotency_key`.
- Cost/budget: `model_pricing` (glob patterns, cache read/write ratios), per-session cumulative ledger + daily totals, `session_budget_usd` / `daily_budget_usd` / `agent_budgets`, warning/blocking events, `GET /api/v1/costs`; default artifact retention 30 days / 500 MB, checkpoint age 30 days, JSONL rotation for auxiliary logs, session log size warning.
- Prompts: versioned `prompts.py` registry (`prompt_versions()`), per-turn `prompt_built` event + 0600 `prompt_snapshots/<session>/<sha>.json`, `scripts/prompt_eval.py` checks. Core summary/schema switches remain opt-in pending further live evaluation.
- Planning/cron: `PlanStore` + `plan` tool (ids, status, owner, acceptance, `depends_on` DAG, cycle/dependency enforcement, next-ready task, prompt injection); cron retry/backoff/dead-letter/alert webhook.
- Memory/search: SQLite FTS5 trigram search for 3+ char queries with LIKE fallback; workspace/agent scoped memory files; provenance/TTL sidecar metadata (`source`, `session_id`, `ttl_days`); `memory_refresh_policy=compact|turn`.
- Observability: W3C-style `trace_id`/`parent_trace_id` on events and subagent results, `errors.py` taxonomy (code/category/retryable/user_message on error events), `GET /api/v1/metrics` (turns, errors, tools, tokens, cost, latency p50/p95, abort reasons), deterministic `scripts/eval_gate.py` + baseline, optional manual/scheduled `.github/workflows/live-eval.yml`.
- Multi-agent: durable subagent job records + background result outbox delivered on the next parent thread, stale-job recovery, worktree isolation (`isolation: "worktree"` → branch + path in result, workspace permissions/tools re-rooted), reviewer/verifier structured-contract retry with `contract_failed` fail-closed status, shared `agent_bus` blackboard/inbox tool, trace tree fields.
- Business/security: multi-user `auth.py` token store (admin/operator/viewer RBAC for `/api/v1`), `users`/`audit` CLI + admin API, audit JSONL for mutating requests and logins, `connector_request` tool (configured base URL allowlist, stored token injection, SSRF-safe relative paths, write methods disabled by default), Feishu/QQ inbound event parsers + `/webhook/inbound/<platform>` fail-closed endpoint, bidirectional webhook `send_url`, `scripts/supply_chain_check.py` license inventory + signed tree manifest (`--write-manifest --sign` / `--verify`).
- Tests: `tests/test_r79_audit_closure.py` (31 tests); full suite 705 tests OK; E2E core 8/8, CLI 18/18, API 15/15; desktop typecheck + 28 vitest; CI adds eval gate, prompt eval, supply-chain check; live context eval (2 rounds) and token meter eval (max error 9.3%) pass on deepseek-flash.

## Recent rounds (r80+)

r80–r83 的完整记录（核心审计修复、ROI 加固、项目级 skills 管理与软件套件移植、综合加固）已迁至 [`docs/CHANGELOG.md`](docs/CHANGELOG.md#近期轮次r80r83)；r84 起的新轮次在此文件保留摘要。

## r84 — 桌面续传 / 发布流水线 / skills 运营化 / 错误脱敏闭环 / 持久化收尾

- 桌面：`api.ts` 导出 `parseSseFrame`（event/data/id），`streamRunEvents` 消费 SSE `id:` 与事件 seq，断线后从最后游标 `since=<cursor>` 自动续传（最多 3 次，done 帧即停，AbortSignal 生效）；`activeRun(sessionId, signal)` 带取消；`Chat.tsx` 切换/卸载会话时中止 active-run 请求并加 `cancelled` 守卫，避免旧响应覆盖新会话。
- 发布：新增 `scripts/release.py`（`--check` 版本/CHANGELOG/README 一致性；`--bump`/`--version`/`--notes`/`--dry-run`/`--tag`，自动补 `- ` 列表并插入 CHANGELOG 顶部）；CI 增加 `release.py --check`；`scripts/sbom.py` 纳入 `package-lock.json` 传递依赖；README 的 r80–r83 记录迁入 `docs/CHANGELOG.md`（README 仅留摘要与后续轮次）。
- Skills：`verify --strict` 把未登记技能判失败；`sync_pack(..., dry_run=True)` 与 `diff_pack` 输出 added/removed/changed/unchanged 差异（清单封顶 50 条）；registry 记录 `source_path`；`update(name)` 重新同步 pack 或从来源重装 skill（本地 created 拒绝）；`index_text` 超预算时压缩成员清单并标注 `+N more`，不再静默截断。
- 错误：`errors.redact_text` 统一脱敏（sk-、Bearer、api_key/token/secret/password 形式）；loop 的 engine_error/step_error/context_overflow_recovery/context_overflow_unrecoverable 事件全部走脱敏；provider HTTP/传输错误 `raise ... from None`，异常链与 traceback 不再携带原始响应体。
- 持久化：`FISH_SESSION_FSYNC=0` 可关闭每事件 fsync（默认仍开启）；`SessionStore.cleanup_corrupt(max_age_days=30)` 清理过期 `.corrupt` 备份；`latest_for_session` 扫描最近 200 个 job 并按 created_at 选取仍在运行的 job（跳过更新但已终结的记录）。
- 测试：`tests/test_r84_execution.py`（13 项）；全量 780 tests OK；E2E 18/15/8；eval_gate passed；`release.py --check` ok；`manage_skills.py verify --hashes --strict` ok（69 skills）；桌面 typecheck + vitest 29 + smoke 通过。

## r85 — 侧栏对话流式/取消、模块拆分、broad except 收窄、i18n 基础

- 桌面侧栏对话（RightPanel SideChatPane）：从阻塞 `api.chat` 改为 SSE 流式——`startSessionChatStream` 创建 job → `streamRunEvents` 合并 delta 实时渲染 Markdown（含 reasoning），终态/异常后 `runStatus` 兜底并退回轮询；`AbortController` + `stopRef` + `interruptRun(jobId)` 实现停止按钮（保留已生成部分文本）；新开会话/切换父会话/卸载时中止并尽力取消旧 job；支持侧栏内工具审批（`runApproval`）；纯逻辑抽到 `sideChat.ts`（`sideEventText`/`isTerminalStatus`/`sideReplyText`/`sideDeltaText`）。
- 模块拆分（入口保留兼容 re-export）：
  - `desktop_api.py` 2493 → 351 行；新增 `desktop_api_helpers.py`（512，常量+纯函数）与 `desktop_api_routes.py`（1710，各资源 route handler）；入口仅保留 `dispatch`、`_workspaces`、`_cron`、`run_event_stream` 及既有契约字符串。
  - `cli.py` 2121 → 492 行；新增 `cli_helpers.py`（353，参数解析/REPL 辅助）与 `cli_commands.py`（1356，24 个子命令实现）。
  - `loop.py` 1688 → 366 行；新增 `loop_utils.py`（161，配置/中断/超时原语）与三个 mixin：`loop_usage.py`（445 用量/成本/prompt 快照/预算）、`loop_context.py`（296 归档/prune/自动压缩决策/ledger）、`loop_compaction.py`（597 do_compact/摘要路由/checkpoint 失败处理）。
- broad except 收窄：全仓 `except Exception` 328 → 6 处（均带 `# isolation/boundary/defensive/noqa` 理由注释）；369 处改为显式元组（OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError；含 subprocess 的模块追加 `subprocess.SubprocessError`，apply_patch 回滚含 `PatchError`）；新增策略测试：宽泛 except ≤10 且必须带注释，全部源文件可编译。
- i18n 基础：新增 `apps/desktop/src/i18n.ts`（zh-CN/en-US 字典、`translate`/`t`/`setLocale`/`getLocale`/`localeParityGaps`，key 对齐）与 `useLocale.ts` 响应式 hook；设置 → 外观与键位新增语言切换（持久化 `fish.locale`，同步 `<html lang>`）；右侧栏与侧栏对话全部接入 `t()`（默认仍简体中文，英文覆盖核心面板）；英文仅覆盖核心面板，其余页面仍中文，后续按页补齐。
- 测试：`tests/test_r85_execution.py`（7 项：拆分模块可达/入口行数/契约标记/except 策略/侧栏流式与取消/i18n）；新增 vitest `i18n.test.ts` 与 `sideChat.test.ts`；全量 787 tests OK；E2E 18/15/8；eval_gate / prompt_eval / supply_chain --check 通过；release --check ok；桌面 typecheck + vitest 36 + smoke 通过。

## r86 — 真实大模型完整 E2E 验证与两处修复

使用真实 DeepSeek（`deepseek-flash`，key 仅从 `~/.fish_harness/.env`/环境读取，不打印）跑完整链路，暴露并修复两处会在真实使用中触发的缺陷：

- 修复 1（上下文压缩）：`staged_compact` 摘要 prompt 未带长度预算，真实模型按 8 段模板输出 3.5k+ 字符摘要，短会话被 `summary_not_smaller` 拒绝、长会话撞 `max_summary_chars=6000` 被 `summary_truncated` 拒绝。现 `summarize_older_detailed` 接受 `prompt_char_budget`，`staged_compact` 按被压缩区字符数的 45%（下限 300、上限 `max_summary_chars`）给出明确 "Length budget: keep the ENTIRE summary under N characters" 指示（仍保持 fail-closed：超限/摘要不小于原文照样拒绝）。
- 修复 2（会话默认模型）：`POST /sessions` 未传 model 时硬编码写入 `model="echo"`，且 `_apply_session_overrides` 让历史 `echo` 占位覆盖真实配置，导致真实 provider 下新建会话/侧栏对话把 `echo` 发给 DeepSeek 报 HTTP 400。现默认沿用配置的 model/provider；`_apply_session_overrides` 在配置为真实模型时忽略 legacy `echo` 占位（echo 配置的离线/测试场景不受影响）。
- 测试脚本：`deepseek_scenarios_e2e.py` 的 compaction 步骤改为 4 轮对话并严格断言 `ok=true`、`tokens_after < tokens_before`（短会话 fail-closed 已在注释中说明）；新增 `tests/test_r86_live_e2e.py`（4 项：长度预算 prompt、预算受 max_summary_chars 约束、会话默认模型、echo 占位不覆盖真实配置）。

真实模型 E2E 结果（全部通过）：
- `scripts/e2e/deepseek_e2e.py`：真实工具调用写文件 `DEEPSEEK_REAL_E2E_OK` + 认证 `/api/v1/chat` 回复 `DEEPSEEK_HTTP_OK`。
- `scripts/e2e/deepseek_scenarios_e2e.py`：SSE 流式、工具审批允许/拒绝、staged 压缩（1939→1306 tokens、24 条消息、count=1）、错误隔离恢复（错误模型后切回成功）、并发 HTTP 对话，6/6 通过。
- 侧栏对话真实链路（临时探针，不入仓）：`/sessions/{id}/side` 建子会话 → SSE 流式返回 `SIDE_CHAT_STREAM_OK`（18 update 帧）→ 长文生成中途 `/runs/{id}/interrupt` 返回 200 且状态 `aborted`。
- `scripts/token_meter_eval.py`：3 个真实用量用例通过，最大估算误差 9.3%（阈值 15%）。
- `scripts/context_eval.py --live --rounds 2`：2 次压缩、pin 事实保留率 1.0、无退化摘要。
- 离线回归：791 tests OK；CLI 18/18、API 15/15、Core 8/8、backend smoke OK；eval_gate / prompt_eval / supply_chain / release --check 通过；桌面 typecheck + vitest 36 + smoke OK。
