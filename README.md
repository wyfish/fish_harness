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

## r80 — core audit P0/P1 fixes

- Security: RBAC authorization now decodes/normalizes the request path (`%75sers` == `users`) before role checks in both `auth.authorize` and `desktop_api.dispatch`; operator writes restricted to admin-only prefixes (`mcp`, `cron`, `trusted`, `import`, `connections`, `webhooks`, `gateway`, ...); untrusted project config can no longer set `connector_endpoints`/`connector_write_enabled`/`trust_project_*`; connector HTTP calls refuse redirects (no token forwarding); console session cookies use a persisted random 0600 secret instead of a hard-coded fallback; `/webhook/inbound` accepts Feishu `header.token` and QQ `Authorization: Bearer`.
- Reliability: `Thread.next_op` no longer exits the engine on spurious wakeups; `kernel.emit` isolates listener exceptions; `Thread.stop()` interrupts in-flight provider calls; cancel-watch threads exit when the response closes; background subagent results are projected into model-visible messages; `delegate_task` exposes per-task `timeout`/`fork`/`isolation`/`require_structured` with a bounded background pool; fallback chains use each provider's own model; `pid_alive` uses Windows-safe `OpenProcess`; `TurnJobManager` only marks a foreign running job interrupted when its owner PID is dead.
- Cron/costs/evals/CI: desktop backend runs a periodic cron ticker (was manual-only); agent-mode cron reports timeout/aborted turns as errors; dead-letter `notify_url` validated against private/link-local hosts; cost ledger writes use a cross-process file lock + unique temp names; recall recovery eval performs real keyword search over raw events with a negative control; desktop matrix adds macOS so the Electron smoke actually runs.
- Desktop: SSE event stream merges incremental frames client-side (streaming text no longer overwritten per frame); typing while busy steers instead of being dropped; `/cancel|/interrupt|/stop` handled in the desktop composer.
- Tests: `tests/test_r80_audit_fixes.py` (17 tests); full suite 722 tests OK; E2E core 8/8, CLI 18/18, API 15/15; desktop typecheck + 28 vitest + smoke.
- r80 follow-up: Anthropic base URLs without a path get `/v1` appended; tool_result events carry `duration_ms`; durable jobs persist `trace_id` and only journal persistent events (deltas stay in-memory for SSE); legacy `/api/chat` + `/compact` take the cross-process turn lock and share the runtime cache; app-server `thread/resume` reuses a live thread instead of spawning a duplicate; `context_degraded_fallback_on_overflow` opt-in lets overflow recovery use a deterministic digest; plan/goal prompt injection is capped by `injected_plan_max_chars`; Feishu inbound verifies `X-Lark-Signature` when `encrypt_key` is configured and rejects encrypted payloads explicitly. Tests: 724.

## r81 — ROI 八项加固

- Memory: `MemoryStore.apply` serialized with a file lock (concurrent sessions no longer lose entries); memory/meta files written 0600 with unique temp names; entry separator `\n§\n` escaped so content cannot forge entries.
- SQLite: `configure_sqlite()` enables WAL + `busy_timeout=5000` + `synchronous=NORMAL` on sessions.db, projects.db and cron executions.db.
- MCP trust: default trust is now `prompt` (approval-required) instead of `full`; unknown values fail closed to `prompt`.
- Guardian: safe-command allowlist matches whole command tokens (no more `ls` matching `lsof`), rejects shell redirection and `find -exec/-delete`; permission rule patterns require exact token/dir-prefix boundaries.
- Sensitive paths: `is_sensitive_path` now covers `/etc/shadow|gshadow|sudoers` (incl. macOS `/private` alias) and sensitive directory components anywhere; `read_file`/`grep` enforce the same checks and skip sensitive files.
- Prompt snapshots: recorded on every actual prompt build when the rendered hash changes (after compaction rebuild, goal/plan change), not only at turn start.
- Plan/goal: reads memoized by file mtime/size (stable prompt across steps) and share the `injected_plan_max_chars` budget.
- Benchmarks: `scripts/external_bench.py` + `scripts/bench_tasks/external_smoke.jsonl` (5 tool-use tasks) with `scripts/external_baseline.json` (deepseek-flash pass@1 = 1.0, min 0.8); `eval_gate.py` verifies baseline presence, dataset hash and pass rate. Desktop Electron smoke now also starts a streaming run, consumes SSE `event: update`/`done` frames and asserts completion.
- Tests: `tests/test_r81_roi.py` (13 tests); full suite 737 tests OK.

## r82 — 项目级 skills 管理机制 + Hermes 软件开发技能套件移植

- 新增项目根目录 `skills/`（Hermes 兼容 SKILL.md 格式）：独立技能 `skills/<name>/SKILL.md`、技能包 `skills/<pack>/<skill>/SKILL.md`、`registry.json`（pack/skill 来源、版本、sha256、文件数）、`INDEX.md`（自动生成索引）、`README.md`（约定与命令）、`.hub/lock.json`（安装账本）。
- 新增 `src/fish_harness/skill_manager.py`（`ProjectSkillManager`）：list / create / install（本地目录、zip、git URL、http(s) zip 或 SKILL.md，复用 SkillHub 防穿越/符号链接/私钥/大小校验）/ remove（包根与包内技能需 force）/ sync_pack（排除 .git/.hermes/.state 等）/ verify（name/description/重名/敏感文件/注册表一致性）/ index。
- 新增 CLI：`scripts/manage_skills.py`；`fish skills --project <action>` 也支持 list/create/install/uninstall/audit/verify/index。
- 运行时集成：`SkillLibrary` 根顺序 `<cwd>/skills` → `<cwd>/.fish_harness/skills` → `<home>/skills`（项目遮蔽用户）；项目 `skills/` 存在时 `save()` 默认写入项目目录；`SkillHub.library()` 优先级同步对齐并支持 `skills_root` 指向项目目录。
- 移植：`skills/software-development/`（来自 `~/.hermes/skills/software-development`，v3.13.4，567 文件，69 个技能，tree sha256 `c3fd0720…`），含全部子技能、`references/`、`workflow-shared-references/`、`scripts/`、文档；排除 `.git`/`.hermes`/`.state`。
- 测试：`tests/test_r82_skill_management.py`（11 项）；全量 748 tests OK；`manage_skills.py verify` ok=true（69 skills）。

## r83 — 综合加固（skills 校验/持久化/工具安全/错误语义/多 Agent/模型层/桌面/发布）

- Skills：`verify --hashes` 校验 registry sha256 与 pack tree sha256；eval_gate 内置 `skills.project_verify`；`SkillLibrary.index_text` 按 pack 分组列出全部子技能（69 技能不再被 2000 字符截断）。
- 持久化：`SessionLog.open` 在损坏且无有效事件时也修复（仅末尾无换行撕裂时截断，完整旧格式行保留不误删），修复写入 fsync；orphan compaction 恢复与 append 同锁原子执行；`Thread.stop` 只写一次 end-seed；磁盘加载的 turn job 缓存按 mtime/status 刷新，崩溃恢复事件落盘。
- 工具安全：`shell_touches_sensitive` 跟踪 `cd` 切换工作目录（拦截 `cd ~ && cat .ss?/id_rsa`）；`write_file`/`edit_file` 原子写 + fsync；`apply_patch` 失败回滚全部已改文件；`read_file`/`shell` 输出上限（read_file_max_chars=200k, shell_max_output_chars=100k）；shell 超时杀进程组；hooks in-process 异常遵守 failure policy、非法 matcher 记入 matcher_errors、timeout 容错限幅。
- 错误语义：`approval_policy` 支持 on-request/auto/never（never 拒绝 ask）；`Tool.requires_approval` 生效；loop 的 error 事件统一走 `classify_error`（含 retryable/user_message，技术字段脱敏）；provider 错误体/请求失败消息脱敏；SSE 错误帧（chat/responses/anthropic）显式抛错；MCP 启动失败通过 `mcp_error` 事件可见。
- 多 Agent/协作：子代理继承项目指令/记忆/技能索引/父会话 goal+plan；reviewer 可用 shell/plan/goal/agent_bus，scout 可用 plan/goal/agent_bus；worktree 可选清理（`cleanup_worktree` / `subagent_cleanup_worktree`）；agent_bus 跨进程文件锁 + inbox 仅限本人身份。
- 模型层：max_tokens 对 chat/responses 生效（responses 用 max_output_tokens）；Retry-After 上限 60s；`use_model_catalog` 默认 True（运行时 context window 读取模型目录）；Hermes 未知 transport 标记 `transport_unsupported`。
- 桌面：SSE 帧带 `retry: 1000` 与 `id: <seq>`；新增 `GET /api/v1/sessions/{id}/active-run`，刷新/切换会话自动重附着运行中的流。
- 发布：CI 增加 skills verify --hashes 与 SBOM 步骤；新增 `scripts/sbom.py`（CycloneDX 1.5，Python+Node 直接依赖）；README 巨型历史章节拆至 `docs/CHANGELOG.md`（README 978→295 行）。
- 测试：`tests/test_r83_execution.py`（19 项）；全量 767 tests OK；E2E 18/15/8；eval_gate passed（含 skills.project_verify）；桌面 typecheck/vitest 28/smoke 通过。
