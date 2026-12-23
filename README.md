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

fish_harness keeps one append-only JSONL session log and projects a compacted
model view from it (staged context engine, default on in `FishRuntime`):

- **Head / tail protection** — the current user request and the most recent
  messages stay verbatim inside a token budget (`context_tail_ratio`, default
  25% of `context_window`); the tail never starts with an orphan tool result.
- **Tool-output pruning** — older long tool outputs are replaced with
  deterministic stubs before summarization (`prune_tool_min_chars`,
  `prune_keep_recent_tools`).
- **Rolling structured summary** — the middle is summarized by the compaction
  provider (or the active provider) with sections Goal / Constraints /
  Decisions / Files & Paths / Commands & Results / Errors & Fixes / Open Tasks /
  Verbatim User Requests, path+tool anchors, verified-vs-unverified labelling,
  and the previous summary merged forward (`merged_previous`). Provider failure
  falls back to a deterministic digest; `max_summary_chars` caps the output.
- **Compaction event** stores `summary`, `tail` (message dicts), `tokens_before`,
  `tokens_after`, `summarized_messages`, `pruned_tool_results`, `engine`; the
  session log stays the single truth and replay/fork work unchanged (legacy
  events without `tail` still project to a single summary message).
- **Loop guard** — at most `max_compactions_per_turn` (default 1) compactions per
  turn; `pre_compact`/`post_compact` hooks fire.
- **Memory** — `MEMORY.md`/`USER.md` snapshot is frozen at session start and
  injected as a stable prompt section; the compaction prompt never drops it.
- **Session retrieval** — `session_search` agent tool searches past sessions
  (cross-session hits with snippets), reads/filters one session, or lists
  recent sessions; `fish context [--session ID] [--json]` reports policy,
  history tokens, prompt sections, skills-index/memory sizes and last compaction.

Skills accumulate through an explicit learning loop:

- **Usage ledger** `~/.fish_harness/skills/.usage.json` records views, creation
  source (`agent` / `learn` / `learned` / `user`), source session, version,
  related skills, pinned flag and lifecycle state; `skill_view` updates usage.
- **Authoring standards** — `skill_manage` validates name, a single-sentence
  description ≤ 60 chars ending with a period, no marketing words, non-empty
  body; it writes `author: fish_harness`, `version`, `related_skills` metadata.
- **`fish learn "<topic>" [--from SOURCE ...] [--dry-run]`** runs the `/learn`
  prompt: gather sources with tools, then author or update one skill via
  `skill_manage` (references/ for long material).
- **Curator** — `SkillCurator` ages managed skills active → stale (14d) →
  archived (30d), pinnable, never deletes (moves to `skills/.archive/<name>`),
  suggests duplicate merges (`skills/curator_proposals.json`) and merges skills
  (`fish skills merge <primary> <secondary>`). Commands: `fish skills curator
  [--force] [--json]`, `fish skills pin|unpin <name>`, `fish skills state
  [--json]`. Runs opportunistically (`maybe_run`) after turns when managed
  skills exist.
- **Learning journal** `~/.fish_harness/learning/events.jsonl` records each turn
  (tools used, outcome, errors); repeated completed tool workflows become
  candidates (`learning/candidates.json`); `fish learning list|show|accept|
  dismiss|graph|journal` inspects them, `accept` drafts a skill from the
  candidate, and `graph` returns skill + memory nodes with related/overlap edges.

### Context resilience (r5)

Borrowed from Codex / Claude Code / Cursor / Cline / Aider / OpenHands:

- **Window resolution** — `resolve_context_window(config, model)` looks up a
  built-in model catalog (`gpt-4o`, `gpt-4.1`, `claude-sonnet/opus/haiku`,
  `gemini-2.5-*`, `deepseek-*`), honours user `model_context_windows` overrides
  and caps everything with `effective_context_window` so 1M-window models can
  compact early. `context_warning_thresholds` (default 0.7/0.9) emit
  `context_warning` events once per threshold.
- **Boundary rebuild** — `RuntimePromptBuilder` caches prompt sections between
  compactions and `rebuild()`s them from disk at every compaction boundary:
  AGENTS.md/FISH.md re-read, skills index re-scanned, memory snapshot reloaded
  (`memory_refresh_on_compact`), fresh `git status --short --branch` snapshot
  (`include_git_status`), budgeted repository symbol map (`repo_map_tokens`,
  `repomap.build_repo_map`).
- **Persistent goal ledger** — `goal` agent tool (`set`/`add`/`done`/`show`)
  stores `goals/<session_id>.md`; the section is injected on every render and
  survives compaction (Cline Focus Chain style).
- **Manual compaction** — `fish compact --session ID [--instructions "focus…"]`,
  REPL `/compact [focus]`, desktop `Compact` button / `POST /sessions/{id}/compact`;
  `compact_instructions` config is appended to every compaction prompt.
- **Thrash guard & recovery** — if a compaction reduces estimated tokens by less
  than `compaction_min_reduction` (default 0.10), a `compaction_thrashed` event
  is emitted and the turn stops compacting; summary provider errors retry once
  with half the input before the deterministic fallback; provider
  context-overflow errors trigger a forced compaction and one retry
  (`overflow_recovery_retries`); compaction events record `forgotten_seqs`,
  `reduction` and `thrashed` for audit.
- **Large output artifacts** — successful tool outputs above
  `artifact_threshold_chars` (8000) are written to
  `~/.fish_harness/artifacts/<session>/<call_id>.txt`; the model receives the
  head (`artifact_head_chars`) plus a pointer to read the full file with
  `read_file` (Cursor-style), while `max_output_chars` truncation still applies
  afterwards.
- **Diagnostics** — `fish map [--tokens N] [--json]`, `fish context --json`
  (now includes resolved window, min_reduction, goal/git/map sections),
  desktop `GET /api/v1/context?session=ID`.

### Desktop config & Hermes import (r6)

- **Bundled Hermes catalog** — `src/fish_harness/data/hermes_catalog.json.gz`
  (generated by `scripts/build_hermes_catalog.py` from Hermes'
  `models_dev_cache.json` + `HERMES_OVERLAYS`): 338 providers / 10248 models
  with `name / api / doc / env / transport / auth_type / context / output /
  reasoning / tool_call`. Search API `GET /api/v1/catalog?query=&provider=`;
  CLI `fish catalog "<query>" [--provider P] [--json]`.
- **Import Hermes provider config** — `fish import-hermes [--from ~/.hermes]
  [--no-keys] [--json]` or `POST /api/v1/import/hermes` reads Hermes
  `config.yaml` (providers, dict/list models, `api`/`base_url`, `key_env`,
  `default_model`, `api_mode`/`transport`, `model.default/provider`, fallback
  providers) and copies only the referenced API-key variables from
  `~/.hermes/.env` into `<fish_home>/.env` (mode 0600). The summary lists key
  names only — values are never returned. Idempotent.
- **Provider & key management** — provider keys resolve from process env or
  `<fish_home>/.env`; `GET /api/v1/providers` enriches entries with
  `key_status` (`configured/source/key_env`), `transport`, `doc`,
  `models_count`; `POST /providers/{name}/key` stores a key in `.env`;
  `POST /providers/{name}/test` probes `GET {base_url}/models` (offline-safe
  `{ok:false,error}`); `PUT /providers/{name}` edits a provider; `POST
  /providers` accepts `api_key`, comma-string models or dict models.
- **Typed config schema** — `GET /api/v1/config/schema` returns grouped fields
  (`Model & Context`, `Compaction`, `Memory & Skills`, `Tools & Safety`,
  `Agent & Delegation`) with `type` (`text|number|bool|select|textarea`),
  `default`, effective `value`, `modified` flag and `effective` summary
  (resolved `context_window`). `GET /api/v1/config` remains the raw home dict.
- **Desktop pages (SwiftUI)** — Models & Providers page rebuilt after Hermes
  Desktop: active-model card with suggestions, provider cards (transport,
  base_url, default model, model count, key status badge, inline SecureField
  key save, Test/Edit/Remove), Add/Edit provider form, Hermes catalog search
  with "Use in form"/"Use model", one-click Import from Hermes banner. Config
  page rebuilt as searchable grouped typed form (Toggle/TextField/Number/
  Picker/TextEditor + per-field Save/Reset-to-default, advanced raw editor and
  doctor diagnostics).
- Tests: `tests/test_r6_desktop_config.py` (11) — total 326.

### Model list import, switching and model management (r7)

- **Full model lists on import** — `fish import-hermes` now merges declared
  Hermes config models with the bundled catalog models for catalog-known
  providers (e.g. deepseek 1 → 4, zai 2 → 21); unknown/custom providers keep
  their declared models and report `models_imported`.
- **Sync provider models** — `POST /api/v1/providers/{name}/sync-models`
  (`models.fetch_provider_models`) calls the provider's `GET {base_url}/models`
  and merges new ids into the provider's model list (offline-safe report).
- **Model CRUD & switching** —
  - `POST /providers/{name}/models` adds a model (`{"model": "id"}`) or bulk
    merges (`{"models": ["a","b"]}`) skipping duplicates.
  - `PUT /providers/{name}/models/{model}` renames a model and optionally sets
    `context_window` (stored in `model_context_windows`, used by
    `resolve_context_window`); follows `default_model` and the active model.
  - `DELETE /providers/{name}/models/{model}` removes it, drops its context
    override and falls back `default_model`/active model.
  - `POST /models/set` accepts `add_if_missing` (default true) so switching to
    a typed, not-yet-listed model appends it to the provider.
  - `GET /models` `models_by_provider` entries carry `name/context/output/
    reasoning/tool_call/source/configured` metadata (context overrides applied).
- **Desktop UI** — Models & Providers page: Active model card now has a
  provider Picker, filterable model chooser menu, free-text model id
  ("missing model allowed" → auto-add) and context/source line; each provider
  row expands to a model manager (per-model Use/Edit/Delete with optional
  context override, Add model input, Sync from /models with result message);
  Hermes catalog card can "Add"/"Add all models" to a configured provider and
  "Use model" auto-adds then activates. Config page also hosts a compact
  Active model switcher (provider Picker + filterable chooser + custom model +
  Set active) above the grouped schema form.
- Tests: `tests/test_r7_models.py` (7) — total 333.

### Per-conversation model & reasoning effort (r8)

- **Session settings in the event log** — chat sessions now persist per-session
  `model`, `provider`, `reasoning_effort` via `session_settings` events in the
  session JSONL; `SessionLog.settings()` merges the latest settings,
  `ConversationIndex` mirrors `reasoning_effort` into SQLite (auto-migrates old
  DBs), `fork()` copies the effective settings, and re-sync rebuilds them.
- **API** — `POST /api/v1/sessions/{id}/settings` accepts
  `model` / `provider` / `reasoning_effort` (`""`, `none`, `minimal`, `low`,
  `medium`, `high`, `xhigh`; invalid values 400, unknown provider 400, unknown
  session 404) and returns the updated session row. `POST /chat` and
  `POST /sessions/{id}/chat` also accept these fields (new chats store them;
  existing chats update settings first), `POST /sessions` accepts them at
  creation, `GET /sessions/{id}` returns `session.reasoning_effort`, and
  `POST /sessions/{id}/compact` uses the session's model/provider.
- **Request payload** — `OpenAICompatProvider(..., reasoning_effort=...)` adds
  `reasoning_effort` to the `/chat/completions` payload only when set; the
  session's model overrides the provider default model per turn. Global
  `config.json` model/provider are not mutated by per-session switches.
- **Desktop Chat window (Hermes-style)** — the Chat header now has a
  **Model** menu grouped by provider (`provider › model · ctx N`, current one
  ticked, plus "Reset to global default") and a **Reasoning** menu
  (`Default (provider)`, none/minimal/low/medium/high/xhigh, current ticked).
  Selecting updates the open session through the settings endpoint; with no
  session yet it applies to the next message via `POST /chat`. Opening a
  session loads its model/provider/reasoning into the header; New chat resets
  to the global defaults.
- Tests: `tests/test_r8_chat_model.py` (5) — total 338.

### Chinese Desktop UI (r9)

The native macOS desktop app is fully localized to Chinese (`zh_CN`):
sidebar sections (`对话 / 概览 / 会话 / 智能体 / 工作区 / 定时任务 / 技能 / 插件 /
MCP / 模型 / 配置档案 / 网关 / 配置`), command menus (`前往` / `应用`), every page
header/subtitle, buttons, form labels/placeholders, badges, toasts, validation
alerts (e.g. 模型与提供商、当前模型切换、从 Hermes 导入、原始配置与诊断、运行诊断),
and the backend config schema labels/descriptions (`GET /config/schema` groups:
模型与上下文 / 上下文压缩 / 记忆与技能 / 工具与安全 / 智能体与委派). Technical
identifiers (`chat_completions`, `base_url`, `key_env`, model/provider ids,
API Key, MCP, URL) stay as-is. `Info.plist` declares `CFBundleDevelopmentRegion`
`zh_CN`. Localization is guarded by `tests/test_r9_localization.py`.
- Tests: `tests/test_r9_localization.py` (5) — total 343.

### Hermes-Desktop-referenced shell & chat frontend (r10)

After inspecting the running Hermes Desktop app (AX layout of its Electron frontend),
the fish Desktop shell was restructured to follow the same information architecture:

- **Sidebar** (`ShellViews.swift`): brand header (`Fish Harness Agent`) with search
  toggle, primary nav `对话 / 智能体 / 连接 / 资源库 / 例行任务 / 收件箱` (mapped to
  Chat / Agents / MCP / Skills / Cron / Sessions), a `对话` section with
  `＋新建对话`, workspace menu and recent session rows, plus bottom `设置` row
  and backend status/refresh.
- **Settings Home** (`AppSection.settings`): full-page grouped cards mirroring
  Hermes Settings — `你的模型`（模型与提供商 / 配置）, `智能体与工作区`（智能体 /
  技能 / 插件 / MCP 服务 / 网关 / 定时任务）, `数据与工作区`（配置档案 / 工作区 /
  会话与历史 / 概览）; search field `搜索设置`, dismissible "这些设置适用于所有智能体"
  banner with "前往智能体"; non-primary pages show a `返回设置` back bar.
- **Chat**: compact top bar (session menu, new chat, workspace menu, agent menu,
  compact, right-panel toggle); hero empty state ("有什么可以帮你的？" + suggestion
  chips); centered message column; card-style composer with attachment picker,
  multiline `给 Fish 发消息…` input, **model chip** (`模型 · provider: model`) opening
  `ModelPickerPopover` (search `搜索模型`, `所有提供商` filter, provider-grouped model
  rows with `推理` badge / context / checkmark, custom model id, set global default),
  **reasoning chip** (`推理 · 默认/关闭/最低/低/中/高/最高`), more-options menu and
  circular send button.
- **Right Overview panel** (toggleable): 项目/模型/上下文窗口, 当前会话, 例行任务,
  项目 shortcuts. **Global status bar**: workspace, approval policy/permission
  mode, active model, version, settings button.
- Build script now compiles `desktop/ShellViews.swift`; tests:
  `tests/test_r10_shell.py` (5) — total 348.

### 排版尺度对齐 Hermes Desktop（r11）

桌面端字体整体放大到 Hermes Desktop 的设计令牌（`src/app/redesign/tokens/type.css`）：

| 角色 | Hermes token | fish `FishFont` |
|---|---|---|
| 页面/设置标题 | display-xl（fish 窗口适配 30pt） | `display = 30 semibold` |
| 分组/区块标题 | section 14px semibold | `section = 14 semibold` |
| 正文/UI/侧栏行/设置行与描述 | body/ui 14px | `body = 14` / `ui = 14` |
| 消息气泡 | body 14px | `FishFont.body` |
| composer 输入框 | composer 15px | `composer = 15` |
| 模型/推理 chip | compact 13px | `compact = 13` |
| 时间/计数/meta/状态栏 | meta/caption 12px | `meta = 12` / `metaBold = 12 semibold` |
| 代码/模型 ID | mono 12px | `mono = 12 monospaced` |
| 侧栏品牌 | display-sm（fish 20pt） | `20 semibold` |

旧的 macOS 默认 `.caption`/`.caption2`（约 10pt）、`.callout`、`.headline`、`.title2/3`
与 9/10pt 文本样式已从 `desktop/*.swift` 全部移除；`tests/test_r11_typography.py`（5）
校验令牌与关键视图字号，总测试数 353。

### Hermes Desktop 逐页面对齐与 composer “+” 菜单（r12）

实际打开 Hermes Desktop 并用 AX 逐页核对后，Fish 桌面端补齐：

- **Composer “+” 菜单**：`文件和照片…`（NSOpenPanel 多选；图片为 image、其他为 file 附件）、
  `链接…`（sheet 输入 http/https URL，校验后加入）、`文件夹…`（目录多选）；附件以可移除 chip
  显示在输入框上方；发送时按 `@image:/@file:/@folder:/@link:` 引用随正文发送并清空；新对话清空附件。
- **侧栏主导航对齐 Hermes**：`对话 / 智能体 / 连接 / Hermes 市场 / 资源库 / 例行任务 / 收件箱` + 底部设置。
- **连接**（ConnectionsView）：已连接的 MCP 服务与模型提供商卡片（状态/密钥/模型数/管理入口）、
  推荐连接（MCP、模型提供商、网关、工作区）与 AI 账户与密钥说明。
- **技能与插件**（MarketView）：同时列出**已安装技能**与**已安装插件**（计数 + 搜索过滤 + 空状态提示），
  无市场/tab 概念；安装区支持 技能/插件 类型切换、Git 仓库地址输入 + `从 Git 安装技能` / `从 Git 安装插件`
  （支持 `git+…`、`.git`、GitHub/GitLab/Gitee 仓库地址、`#分支`）、`从文件夹安装技能…`、`从 zip 安装技能…`、
  `从文件夹安装插件…`、`从 zip 安装插件…`；技能卡更新/卸载，插件卡启用开关/移除。
- **资源库**（LibraryView）：`全部 / 图片 / 文件 / 链接` tab + 搜索；图片网格、文件表（名称/路径/大小/操作）、
  链接列表（来源对话/复制/打开）；`在访达中显示`。后端新增 `GET /api/v1/library`：扫描工作区图片/文件
  （深度≤4，跳过 .git/node_modules 等）并从最近会话日志提取 http(s) 链接。
- **收件箱**（InboxView）：例行任务运行结果（成功/失败/已暂停状态、未读错误徽标、错误摘要、搜索、刷新、
  打开例行任务）；后端新增 `GET /api/v1/inbox` 汇总 Cron 运行结果。
- **智能体**：Hermes 文案页头、`搜索智能体`、`创建智能体`、`从文件导入智能体…`（读取 md/json 人设创建）、
  条目显示 `此设备`、底部 `AI 账户与密钥` 卡片。
- **例行任务**：页头改为 `例行任务` 与 Hermes 说明；按 `已计划 / 已暂停 / 已结束` 分组展示。
- 测试：新增 `tests/test_r12_hermes_parity.py`（11），总测试数 364。

### 技能与插件页面与 Git 安装（r13）

- “Hermes 市场”更名并重构为“技能与插件”：移除市场/tab 语言，页面同时展示已安装技能分区与已安装插件分区（计数、搜索、空状态）。
- 安装区：安装类型（技能/插件）、Git 地址输入、`从 Git 安装技能` / `从 Git 安装插件`、文件夹/zip 本地安装按钮；安装后自动刷新列表。
- 后端 `git_source.py`：`is_git_source` 识别 `git+`、`git@`、`file://`、`.git` 与 GitHub/GitLab/Gitee 等仓库地址；`clone_git_source` 浅克隆 `--depth 1`、支持 `#分支`、校验 URL、超时 180s、错误摘要、移除 `.git` 元数据。
- `SkillHub._fetch` 与 `PluginManager.install` 走 git 克隆；技能 `update` 从原 Git 源重新克隆；`POST /api/v1/skills/install` 与 `/plugins/install` 接受 git 地址。
- 测试：新增 `tests/test_r13_skills_plugins.py`（8），更新 r12 UI 断言；总测试数 372。

### 会话上下文管理与恢复验证（r14）

对会话上下文管理与恢复能力做了独立黑盒验证并补齐崩溃恢复：

- **上下文管理实测**（临时 home + 脚本化 MockProvider，自动压缩触发）：
  - `tokens_before=1056 → tokens_after=69`（reduction 93.47%），摘要 1 条 summary + 2 条 tail，
    15 条 older messages 记为 `forgotten_seqs`，`pruned_tool_results`/`summarized_messages` 记录完整；
  - compaction 事件持久化到 JSONL；模拟进程重启后新线程重建：provider 收到的请求为
    `system + summary + tail + follow_up`（6 条消息），包含摘要标记、当前任务与后续请求；
  - 桌面 API 手动压缩 `/sessions/{id}/compact` 返回 engine=staged、tokens 下降；`/context`
    返回 policy（context_window）、history_tokens、last_compaction、ratio；重启后 session
    settings（model/provider/reasoning_effort）保持，可继续 chat；fork 复制 compaction 历史与设置；
  - 自动压缩只触发一次（`max_compactions_per_turn`），thrash guard、溢出恢复 compaction、
    上下文阈值 warning 由既有测试覆盖。
- **会话恢复实测与修复**：
  - 修复 `SessionStore.open`：遇到崩溃留下的截断 JSONL 尾行或损坏行时不再抛 JSONDecodeError；
    保留 `<session>.jsonl.corrupt` 原文件备份，原子重写有效事件前缀；全损坏文件不重写；
    恢复后可继续 append（seq 单调），ConversationIndex 可重新索引该会话；
  - 独立测试验证：截断尾部恢复（有效事件保留、备份存在）、中间损坏行恢复、恢复后新线程继续执行并持久化回复、
    未完成 turn（仅 user_message）重启后继续、AppServer `thread/resume` 跨 runtime 恢复会话并完成第二轮。
- 新增 `tests/test_r14_context_recovery.py`（6），全量 378 测试通过。

### 长上下文 Cursor 类机制验证（r15）

针对长上下文是否触发 Fish 中映射的 Cursor 类处理机制做了端到端验证（临时 home + 真实 ToolPipeline/AgentLoop/File artifact）：

- **大工具输出落盘**：`read_file big.log` 输出 > `artifact_threshold_chars=1000`，写入 `artifacts/adhoc/call-art.txt`（6261 字节），模型可见内容为 head + `[output saved to <path> (6261 chars); use read_file to inspect]` 指针；小输出保持 inline；随后通过 `read_file` 读取 artifact 路径可恢复完整内容。
- **长上下文触发压缩**：预置含大工具输出指针、非落盘工具输出与长历史的会话（context_window=1000、threshold=0.2），新回合自动触发 staged compaction：`716 → 364 tokens`（-49.2%），`pruned_tool_results=1`，`summarized_messages=12`，`forgotten_seqs=12`，summary+tail 3 条；摘要 prompt 中旧工具输出变为 `[pruned read_file output: …; saved: <artifact path>; head: …]`；摘要 provider 失败时确定性 fallback 摘要也包含 artifact 绝对路径与 `big.log`；压缩后下一次模型请求与会话投影 `[compaction summary] + tail` 均携带该路径；原 JSONL 仍保留 pointer 事件。
- **修复**：旧裁剪桩会丢失 `[output saved to ...]` artifact 路径；且 `collect_paths` 无法识别绝对路径。已修复裁剪桩保留 `saved:` 路径，并支持绝对路径/`~/` 路径提取，确保“摘要引用历史文件可回查”。
- **repo map**：系统 prompt 包含 `# Repository map`（`mod.py`/`alpha`）；压缩边界 `RuntimePromptBuilder.rebuild` 重读磁盘，压缩后 prompt 出现新增符号 `gamma`。
- 说明：Fish 的 Cursor 类实现是“大输出落盘+指针+路径感知摘要裁剪+符号地图”，并非 Cursor 全量上下文引擎；`session_search` 仍是显式工具调用而非自动触发；没有单独的按文件签名压缩开关。
- 新增 `tests/test_r15_cursor_long_context.py`（3），全量 381 测试通过。

### 智能体分区与 Hermes 风格创建流程（r16）

对照 Hermes 桌面端 `app/agent-settings/directory.tsx`、`plugins/hermes-bots/create-dialog.tsx`、`user-sections.ts`、`user-sections-ui.tsx` 与 zh 文案实现：

- **智能体目录与分区**：`添加分区`、`从文件导入智能体…`、`创建智能体` 页头操作；`你的智能体` 计数（≥9 显示搜索）；分区按存储顺序渲染（空分区保留，搜索时隐藏空分区），每区可折叠；分区头菜单 `重命名… / 上移 / 下移 / 删除`，双击重命名；智能体卡片显示头像/显示名称/`默认 · 此设备` 或 `此设备`，菜单 `编辑… / 设为当前 / 移动到分区（分区列表、新建分区…、移出分区）/ 删除`；`未分类` 永远最后；`所有智能体` + `AI 账户与密钥` 卡片 + `在设置中打开`。
- **分区后端**：`home/agents/sections.json` 有序原子持久化；创建/重命名/上移下移/删除；成员关系存于 `agent.section_id`；删除分区成员回未分类并返回 `moved`；分区名非空且 ≤40；保留名称 `hermes/test/tmp/root/sudo` 创建被拒；AgentSpec 新增 `display_name/section_id/avatar_color/mcp_servers/plugins`。
- **创建/编辑智能体弹层（Hermes 流程）**：标题/描述、头像预览 + 自动/色板、`名称`（inbox-triage 占位、`@标识由此生成，例如 inbox-triage。`、非 ASCII→`u<hex>` slugify、48 字符上限、保留/重名提示）、`显示名称`、`描述`（这个机器人应该帮你做什么？）、`高级` 折叠；常规页含从配置档案克隆、模型/提供商（继承启动时的配置档案）、权限/工作区、SOUL.md、共享密钥说明、创建空配置（跳过内置技能）、禁用工具；能力页含 技能/工具/MCP/插件 子标签 + 筛选 + 复选清单与 Hermes 对齐提示；底部取消/`创建智能体`/保存、`正在创建…`、错误框；取消不写入，成功后刷新。
- **能力过滤落地**：`mcp_servers` 过滤 `mcp__<server>__*` 工具；`plugins` 过滤未选插件的工具（None=全部，[]=禁用全部）。
- **API**：`/agents/sections` GET/POST、`/agents/sections/{id}` PUT/DELETE、`/agents/sections/{id}/move` POST、`/agents/{name}/section` POST；PUT 允许 null 清空可选字段。
- **测试与实测**：`tests/test_r16_agent_sections_create.py`（7），全量 388 通过；桌面重建后 AX 实测分区渲染 `客户/爱丽丝`、`开发/鲍勃`、`未分类/卡罗尔`，创建弹层（新建智能体、自动、名称/显示名称/描述、高级 → 能力 → 尚未安装技能）与添加分区弹层（添加分区/分区名称/创建分区）正常。

### 连接菜单：应用与消息平台连接（r17）

参考 Hermes 桌面端 `app/capabilities/connectors/redesign/*`（目录/分类/文案/状态/sheet）、`taxonomy.ts`、`connections-copy-intl.ts`、`app/messaging/*`、平台插件 env 定义与 zh 文案，复刻“连接”菜单：

- **连接页双 tab**：`应用` / `消息平台`；页头 `连接 / Fish 可以为你使用的应用和工具。`、`添加 MCP 服务器`、`模型与提供商`。
- **应用连接**：
  - 内置 Hermes 分类目录（Google、工作与效率、设计与内容、财务、客户与增长、数据与分析、工程、旅行与健身、参考；106 个应用，支持 aliases 与免登录应用如 AWS Knowledge）。
  - 目录：`搜索连接`、类别/状态筛选、`已连接`（应用账户 + MCP 服务器 + 模型提供商）、`推荐连接`、分类分区（预览数、`查看全部 N 个`、分类详情、`已在上方列出`、空状态 `没有匹配的连接`/`清除全部`）。
  - 应用行 CTA：`连接` / `管理` / `添加`；连接 sheet：`账户` 列表（多账户）、token 隐藏输入、`账户名称`、`+ 添加其他账户`、`重命名`、`断开连接`（确认 `断开 X？` / `在你重新连接之前，X 将无法在对话中使用。`）。
  - 凭据写入 `~/.fish_harness/connections/app_credentials.json`（0600）与 `apps.json`，API 永不回显 token；账户别名默认唯一化（Gmail / Gmail 2）。
  - 本地连接使用访问令牌/API Key；Hermes 云端托管 OAuth 登录在 Fish 中映射为本地凭据连接（无云端 OAuth 代理）。
- **消息平台连接**：
  - 11 个平台目录：Telegram、Discord、Slack、Matrix、Signal、Mattermost、WhatsApp、BlueBubbles、Email、SMS (Twilio)、Webhook / API；字段含 key/label/help/required/advanced/secret。
  - Messaging tab：`搜索消息平台…`、状态筛选（全部/已连接/需要设置/未启用/错误）、`已设置`/`未设置` 分区、状态徽章与等待配对徽章。
  - 平台 sheet：描述/指引/`获取你的凭据`/`启用 X`/必填/可选/高级字段/`已保存`/`清除`/配对请求 `批准`/已批准用户 `撤销`/`保存`。
  - 配置存 `connections/messaging_credentials.json`（0600）与 `messaging.json`；状态随必填凭据与启用开关切换 `not_configured` / `disabled` / `connected`；敏感字段不回显，非敏感字段回显。
  - PairingStore 扩展 `request_id`/`user_name`、`approve_user`、`list_approved`，支持桌面端批准/撤销配对。
  - 说明：Fish 内置网关适配器仍为 memory/filequeue/webhook；其余平台配置已持久化并纳入网关配置，实际收发需要对应平台适配器。
- **API**：`GET /api/v1/connections/apps`、`POST /connections/apps/{slug}/connect|disconnect`、`POST /connections/apps/{slug}/accounts/{id}/rename`；`GET /connections/messaging`、`PUT /connections/messaging/{id}`、`POST /connections/messaging/{id}/pairing/approve|revoke`。
- 测试：`tests/test_r17_connections_apps_messaging.py`（8），全量 396 通过；桌面重建并 AX 实测连接页应用/消息平台 tab、目录分区与配置。

### 微信连接：扫码登录与 iLink 文本收发（r18）

参考 Hermes 官方 weixin 插件的腾讯 iLink Bot API 协议，消息平台新增 **微信（Weixin）**（排第一）与 **企业微信（WeCom）**：

- **微信扫码登录**：
  - 后端新增 `src/fish_harness/weixin.py`：实现 iLink `get_bot_qrcode` / `get_qrcode_status`（wait / scaned / scaned_but_redirect / expired / confirmed）、`getupdates` 长轮询入站、`sendmessage` 文本回复并回显 `context_token`；同步游标与 context token 以 0600 保存。
  - `MessagingStore.start_weixin_qr()` / `poll_weixin_qr()`：扫码确认后自动保存 `WEIXIN_ACCOUNT_ID` / `WEIXIN_TOKEN`（secret，不回显）/ `WEIXIN_BASE_URL` 并启用平台，写入 `home/weixin/accounts/<id>.json`（0600）。
  - API：`POST /api/v1/connections/messaging/weixin/qr/start`、`POST /api/v1/connections/messaging/weixin/qr/status`（响应不回显 token）。
  - 桌面端微信平台 sheet 新增 `微信扫码登录` 区：`获取二维码`/`刷新二维码`、CoreImage 生成二维码（`QRCodeView`）、显示 liteapp URL 与 `在浏览器中打开二维码`、状态文案 `等待微信扫码…` / `已扫码，请在微信中确认…` / `二维码已过期，请刷新` / `已连接微信`；轮询 1.2 秒，关闭 sheet 自动取消。
  - 字段：`WEIXIN_ACCOUNT_ID`、`WEIXIN_TOKEN`（必填/secret）、`WEIXIN_BASE_URL`、`WEIXIN_DM_POLICY`、`WEIXIN_ALLOWED_USERS`、`WEIXIN_HOME_CHANNEL`、`WEIXIN_ALLOW_ALL_USERS`、`WEIXIN_GROUP_POLICY`。
  - `WeixinAdapter`：`poll()` 解析入站文本/引用/语音转写并持久化 `context_token`；`send()` 携带 `context_token` 文本回复；空文本或 iLink 错误返回失败。媒体上传/下载暂不在 Fish 实现范围。
- **企业微信（WeCom）**：平台目录新增 AI Bot 字段 `WECOM_BOT_ID`、`WECOM_SECRET`、允许用户、WebSocket 地址、默认会话、自建应用回调高级字段（Corp ID/Secret/Agent ID）。
- **实测**：真实调用腾讯 `https://ilinkai.weixin.qq.com/ilink/bot/get_bot_qrcode` 成功获取二维码并进入 `waiting` 轮询；App 的微信 sheet 实测显示二维码图片与 liteapp URL。
- **测试**：`tests/test_r18_wechat_connection.py`（5：平台字段、QR 流程与 0600 凭据、适配器 poll/send/context token、QR API 与掩码、UI/CoreImage 构建），使用本地 mock iLink HTTP 服务；全量 401 通过；MCP/gateway/连接/微信定向 23 项通过。

### 对话菜单与会话侧栏（r19）

参考 Hermes 桌面端 `app/chat/sidebar/session-actions-menu.tsx`、`session-row.tsx` 与 zh sidebar 文案，复刻“对话”菜单功能：

- **会话侧栏（ChatView 新增，可折叠）**：
  - 顶栏 `显示会话列表`/`隐藏会话列表` 开关；侧栏含 `搜索会话…`（标题/agent/模型/工作目录/ID）、`筛选会话`（全部/已置顶/未读/已归档）、`新建对话`、刷新。
  - 分区：`已置顶`、`会话`、`未读`、`已归档会话`；空态 `暂无会话`、`没有会话匹配“…”`、`没有会话符合这些筛选条件`；全部置顶提示 `这里的全部已置顶。取消置顶某个对话即可在最近中显示。`
  - 会话行：颜色条（外观）、置顶图钉、未读点、标题或 `无标题会话`、时间年龄（`刚刚`/`N分`/`N时`/`N天`）、agent 标签；点击打开并自动标记已读；行 kebab 与右键菜单共用会话操作。
- **会话操作菜单（Hermes 顺序）**：
  `在终端中打开`、`重命名…`、`置顶`/`取消置顶`、`标记为未读`/`标记为已读`、`外观`（`无颜色` + 红/橙/黄/绿/蓝/紫/粉/灰）、`复制 ID`、`分支`、`导出`、`移动到工作区`（`当前目录（无工作区）` + 工作区列表）、`归档`/`取消归档`、`删除`。
  - 顶部标题菜单旁也有当前会话的 `会话操作` 菜单。
  - 重命名：弹窗 `重命名会话`、placeholder `无标题会话`、说明 `留空则清除。`、取消/保存；留空清除标题。
  - 删除确认：`删除会话？`、说明 `这将永久删除“X”，且无法撤销。`、取消/删除。
  - 导出：后端生成 Markdown（标题、会话 ID、模型、时间、用户/助手消息、压缩摘要）并弹出 NSSavePanel 保存 `.md`。
  - 终端：在会话 cwd 启动 Terminal；复制 ID 写入剪贴板；分支调用 fork 并打开新会话。
- **后端**：conversations 表新增 `unread`、`color`（旧库自动 ALTER 迁移）；`set_unread`/`set_color`/`set_workspace`/`export_markdown`；重建索引保留 unread/color/workspace；API 新增 `/sessions/{id}/unread|color|workspace` 与 `GET /sessions/{id}/export`，`rename` 允许空标题清除。
- **测试**：`tests/test_r19_chat_menu.py`（4）；全量 405 通过；桌面重建 + AX 实测会话侧栏显示 12 条会话与 `会话操作`/`隐藏会话列表` 控件。

### 移除全局左侧导航栏下的对话历史（r21）

- 保留 ChatView 内嵌的会话侧栏（r19 的搜索/筛选/分区/会话操作菜单全部保留）；回滚 r20 对该侧栏的移除。
- 全局 `SidebarView`（对话/智能体/连接/技能与插件/资源库/例行任务/收件箱）移除下方的“对话”历史区块：`对话` 标题、新建对话 +、工作区选择器与最近会话列表（`visibleSessions`）；仅保留导航项、搜索、设置与后端状态底部。
- 测试：新增 `tests/test_r21_remove_global_sidebar_history.py`（2）；全量 407 通过；桌面重建 + AX 实测。

### 右侧工作区面板、命令面板与 Composer 增强（r22）

按 Hermes Desktop 差异建议的 P0 路线首批落地：

- **右侧工作区面板（宽 320）**：三个 tab `概览` / `文件` / `变更`。
  - 文件：目录导航（上一层/刷新/路径）、目录优先列表、文本预览（200KB 截断）、Markdown/代码等宽显示、图片预览（NSImage，>2MB 提示过大）、二进制提示、返回文件列表。
  - 变更：`git status` 文件列表（状态 M/A/D/??、+/− 行数）、点击查看 `git diff`（工作区+暂存，未跟踪文件合成 new file diff）、非 Git 仓库与无变更空态、刷新。
  - 后端新增 `GET /api/v1/workspace/files|file|changes|diff`（路径越界/绝对路径 400，缺失 404，非 GET 405）。
- **⌘K 命令面板**：`应用 → 命令面板…`（⌘K）弹出 `CommandPaletteView`；可搜索并执行 操作（新建对话/压缩当前会话/刷新全部）、全部页面导航、14 个设置深链、最近会话；方向键选择、Enter 执行、Esc 关闭；空态与计数提示。
- **Composer 增强**：
  - 输入 `/` 显示 `斜杠命令` 菜单：`/new`、`/compact`、`/model`、`/agent`、`/clear`；点击或输入完整命令后回车执行。
  - 输入 `@` 显示 `引用工作区文件` 列表（工作区根目录条目，按名称过滤），选择插入 `@path `。
  - 拖拽文件/文件夹到 Composer（`.dropDestination(for: URL.self)`），高亮 `松开以添加文件或文件夹` 并生成附件 chips。
- **测试**：`tests/test_r22_workspace_palette_composer.py`（5）；全量 412 通过；桌面重建 + AX 实测右侧三 tab、文件列表、变更 diff、⌘K 弹出面板。

### 流式对话、工具调用/推理卡片、审批与停止生成（r23）

- **Provider 真流式**：`OpenAICompatProvider.complete_stream` 使用 `stream: true` 解析 SSE（`content` / `reasoning_content` / 分片 `tool_calls` / usage / `[DONE]`），回调 `on_delta`/`on_reasoning`；异常且未产生内容时回退同步请求。`MockProvider`/`EchoProvider` 也提供分片 `complete_stream`。
- **AgentLoop**：新增 `stream_responses` 配置；启用且 provider 支持 `complete_stream` 时发 `assistant_delta` / `reasoning_delta` 事件；默认关闭，旧同步路径不变。
- **后台流式任务（stream_jobs.TurnJobManager）**：
  - 后台线程运行 `FishRuntime` + `Thread`，捕获 `thread/event` 事件；状态 `running/completed/aborted/error/timeout`，完成后刷新会话索引。
  - 审批 handler：工具需要审批时发 `approval_request` 事件并阻塞等待桌面决定（允许/拒绝），支持超时与中断取消。
  - 新 API：
    - `POST /api/v1/sessions/{id}/chat/stream` → `{job_id, session_id}`（空文本 400、未知会话 404）
    - `GET /api/v1/runs/{job_id}?since=N` → 增量 events、pending_approvals、状态、reply、error
    - `POST /api/v1/runs/{job_id}/approvals/{request_id}` `{allow: bool}`
    - `POST /api/v1/runs/{job_id}/interrupt`、`POST /api/v1/runs/{job_id}/steer` `{text}`
- **桌面端流式聊天**：
  - AppModel `sendChat` 改为创建会话 → 启动流式任务 → **SSE 直连**读取增量事件（r23b）：渲染 `assistant_delta`（流式文本）、`reasoning_delta`（思考过程）、`assistant_message`（最终文本 + tool_calls）、`tool_result`（结果/错误）、`error`、`turn_aborted`；`openSession` 重建工具调用与结果。
  - `MessageBubble` 渲染思考过程、工具调用卡片（`ToolCallCard`：工具名、参数、运行中/完成/失败、结果预览）和 `正在生成…`。
  - 审批：Composer 上方显示 `ApprovalCard`（`需要审批`、工具名、原因、参数、`允许`/`拒绝`），调用审批 API。
  - 停止：生成中发送按钮变为 `停止生成`（stop.fill），调用 interrupt。
- **测试**：`tests/test_r23_streaming_tools_approval.py`（6 项：流式任务事件与回复、中断、审批允许/拒绝、OpenAI SSE 流式解析、模型/客户端/App 接线、UI 工具卡片/审批/停止）；全量 418 通过；桌面重建 + 实测 echo 流式对话（AX 实测发送 `hello stream ui` 得到 `echo: hello stream ui`）。

### SSE 直连流式对话（r23b）

- 后端新增 SSE 端点 `GET /api/v1/runs/{job_id}/stream?since=N`：
  - `Content-Type: text/event-stream; charset=utf-8`、`Cache-Control: no-cache`、`X-Accel-Buffering: no`
  - 事件帧：`event: update`（增量 events + status + pending_approvals + reply/error）、`event: done`、空闲 `: keepalive`
  - `TurnJobManager.wait` 用条件变量等待新事件/状态变化，`run_signature` 做变化检测；游标推进后不重复发空 update；未知 job 404
  - 原 JSON 轮询 `/runs/{id}` 保留兼容
- 桌面端改为真 SSE 直连：
  - `APIClient.streamRunEvents(jobId, since)` 返回 `AsyncThrowingStream<RunStatusResponse, Error>`，使用 `URLSession.bytes(for:)` 逐行读取
  - 忽略 `:` 心跳与 `event:` 行；按 `data:` 累积并在 `event:`/空行边界 flush（兼容 URLSession `bytes.lines` 跳过空行的情况）；非 2xx 抛 APIError
  - `AppModel.sendChat` 使用 `for try await status in client.streamRunEvents(...)`，移除 120ms 轮询；流意外结束显示 `流式连接已中断`
- 测试：`tests/test_r23_sse_stream.py`（3：SSE 生成器、HTTP SSE 端点/404、客户端源码不用轮询）；全量 421 通过；临时 echo home 桌面实测 SSE 对话成功（`hello sse ui 3` → `echo: hello sse ui 3`）。

### 持久终端面板、Composer 排队引导、外观与键位（r24）

- **持久终端面板**：
  - 后端 `terminals.TerminalManager`：`pty.openpty` + `subprocess.Popen(start_new_session=True)`，shell 白名单 `/bin/zsh|/bin/bash|/bin/sh`，cwd 限制在工作区内，最多 8 个会话，200k 输出缓冲，reader 线程 + 增量 cursor，支持 write/resize/close/close_all。
  - API：`GET/POST /api/v1/terminals`、`GET /api/v1/terminals/{id}?since=`、`DELETE /api/v1/terminals/{id}`、`POST /api/v1/terminals/{id}/input|resize|close`（未知 404、参数/越界 400、已退出写入 400）。
  - 桌面右侧面板新增 `终端` tab（help `切换到终端`）：启动/重启/清空/关闭/发送中断（Ctrl-C）、等宽输出可选中、`输入命令…` + 发送、250ms 增量轮询；AX 实测 `echo R24_TERM_OK` 输出可见并可关闭。
- **Composer 排队引导（steer）**：
  - 生成中按 Enter 或点击 `排队发送` 调用 `POST /runs/{id}/steer`，追加本地用户消息并提示 `已排队，将在下一步生效`；Composer 显示 `生成中，输入内容将排队引导下一步`；停止生成按钮保留。
- **外观与键位设置**：
  - `AppearanceStore`：UserDefaults 持久化 `fish.appearance.theme / fontScale / interfaceMode / commandPaletteKey`；主题 跟随系统/浅色/深色 → `preferredColorScheme`；字号 0.85–1.25 实时缩放全部 `FishFont` token；界面模式 标准/简化（简化隐藏设置说明）；命令面板快捷键 ⌘K/⌘P；恢复默认。
  - 新增设置页 `外观与键位`（AppSection `.appearance`，接入设置首页与命令面板）：主题、字号、界面模式、快捷键列表。
- **测试**：`tests/test_r24_terminal_steer_appearance.py`（4）；更新 r10/r11/r22 断言；全量 425 通过；桌面重建 + AX 实测终端。

### 例行任务模板与日志详情、资源库搜索与安全预览（r25）

- **例行任务模板**：
  - `routines.py` 6 个内置模板：`每日简报`、`每周回顾`、`仓库健康巡检`、`依赖与安全提醒`、`磁盘与构建产物清理提醒`、`收件箱整理`（含分类、图标、调度、提示词）。
  - `GET /api/v1/cron/templates` 返回 `{templates:[...]}`；`POST /api/v1/cron/from-template` 支持模板创建与名称/调度覆盖（缺 template_id 400、未知模板 404、非法调度 400）。
  - CronView 新增 `从模板开始` 横向模板卡片：`使用模板` 填充表单，`立即创建` 直接创建并选中。
- **执行日志详情**：
  - `Scheduler.logs` 增加 `duration_ms`，新增 `Scheduler.log(job_id, execution_id)` 与 `GET /api/v1/cron/{id}/logs/{execution_id}`。
  - 日志条目支持 `查看完整输出` / `收起输出`，展开显示 `执行详情`（耗时、退出码、开始/结束、错误、完整输出）。
- **资源库搜索与安全预览**：
  - 后端 `GET /library?q=` 大小写不敏感过滤 images/files/links（label/value/dir/sessionTitle/path），返回 `query` 与 `total`。
  - 路径加固：`path` 仅允许工作区内相对目录；绝对路径、`../` 越界、非目录均 400。
  - 新增 `GET /api/v1/library/preview?path=`：缺失 path 400、目录/文件缺失 404、越界 400；文本/markdown 200k 截断、图片 base64（2MB 上限）、binary、too_large。
  - LibraryView 图片/文件行增加 `预览` 按钮与 `LibraryPreviewSheet`（图片/文本/二进制/过大/截断提示），搜索时显示 `匹配 N 项`。
- **测试**：`tests/test_r25_routines_library.py`（4）；全量 429 通过；桌面重建。

### MCP 工具集、工具过滤与活动日志（r26）

- **工具集发现与过滤**：
  - `McpManager.list_servers` 返回 `tool_filter{include,exclude}`；新增 `McpManager.server_tools(name)`，返回全部工具及 `allowed` 标记、数量与过滤规则（禁用/`trust=deny`/缺失命令返回 `ok:false`）。
  - `GET /api/v1/mcp/{name}/tools` 查看工具集；`POST /api/v1/mcp/{name}/tools` 保存 `include`（null 或数组）与 `exclude` 数组（非法 400、未知服务器 404）。
  - `POST /api/v1/mcp` 支持 `tools_include` / `tools_exclude` 初始过滤。
- **MCP 活动日志**：
  - 新增 `mcp_logs.McpLogStore`：JSONL 持久化（最多 4000 条）、`append`/`recent(limit, server)`、Bearer 与 api_key/token/secret/password 值脱敏。
  - `FishRuntime` 将 `log_store` 注入 `McpManager`；工具调用成功/失败/审批拒绝记录 `tool_call`（tool、ok、duration_ms、detail、error）。
  - MCP 操作记录：`server_added`、`server_removed`、`server_enabled`、`server_disabled`、`test`、`tools_listed`、`tool_filter_updated`。
  - `GET /api/v1/mcp/logs?limit=&server=` 返回 `{logs,count}`。
- **桌面端 MCP 页面**：
  - 点击服务器加载工具集：显示 `共 N 个工具，允许 M 个`、每个工具 `允许`/`已过滤` 徽标与描述；`刷新工具`。
  - `工具过滤`：`include 模式` / `exclude 模式`（逗号或换行分隔）+ `保存工具过滤`。
  - `最近活动`：成功/失败徽标、中文活动类型（工具调用/连接测试/工具发现/工具过滤等）、目标、耗时、详情、错误；`刷新日志`。
- **测试**：`tests/test_r26_mcp_tools_logs.py`（3，含真实 fake MCP stdio 服务器工具发现/过滤、运行时工具调用日志、密钥脱敏）；全量 432 通过；桌面重建。

### 技能详情与 Git/URL 安装入口（r27）

- **技能详情（progressive disclosure）**：
  - `SkillHub.skill_detail(name)` 返回名称/描述/路径/root/meta/SKILL.md（截断 200 KB）/文件清单（≤200，忽略隐藏文件与 symlink）/安装来源/版本/安装时间/content_hash/installed。
  - `SkillHub.skill_file(name, relpath)` 读取关联文件，复用 `SkillLibrary.read_file` 做路径越界与绝对路径保护，>200 KB 截断。
  - API：`GET /api/v1/skills/{name}`（非法名字 400、未知 404）、`GET /api/v1/skills/{name}/file?path=`（缺失 path 400、穿越/绝对路径 400、缺失文件 404）。
  - `GET /api/v1/skills` 合并安装锁元数据：`source=installed`、`version`、`install_source`；项目技能仍显示为未安装状态。
- **桌面技能页**：
  - 工具栏新增 `Git URL 或本地路径` 输入框 + `安装` 按钮（回车或点击调用 `POST /skills/install`，支持 Git/URL/本地目录/zip，帮助文本 `从 Git/URL/路径安装技能`）。
  - 已安装技能行新增 `详情` 按钮；`SkillDetailSheet` 展示版本、来源、安装状态、安装时间、路径、文件清单（大小 + `查看`），正文显示 SKILL.md，支持查看关联文件并 `返回 SKILL.md`，超限显示截断提示。
- **测试**：`tests/test_r27_skills_detail.py`（2，含 API 安装本地技能、列表元数据、详情/文件预览、项目技能、路径/绝对路径/穿越/缺失守卫、200 KB 截断）；全量 434 通过；桌面重建。

### 多终端分页（r28）

- **多标签持久终端**：
  - `TerminalTab` 状态模型（id、标题、输出、cursor、alive、shell、cwd）；AppModel 以 `terminalTabs` + `activeTerminalId` 为真源，保留 `terminalId/terminalOutput/terminalCursor/terminalAlive` 兼容计算属性。
  - `addTerminal` / `startTerminal` 追加 `终端 N` 标签并激活；`selectTerminalTab` 切换；`closeTerminalTab` 只关闭目标会话并选中相邻标签；`restartTerminal` 原位替换当前标签会话并保留标题。
  - `pollTerminalTabsOnce` 统一轮询全部标签的增量输出、cursor、alive、shell/cwd；`terminalPollKey` 驱动 `.task(id:)` 在所有标签变化时重启轮询循环（250ms）。
- **面板 UI**：
  - 顶部横向标签条：存活圆点、选中高亮、`切换到 终端 N`、右键 `关闭 终端 N`、`新建终端` + 按钮。
  - 空态提示可同时打开多个标签；顶部状态显示当前标签标题；保留中断（Ctrl-C）/重启/清空/关闭/输入框。
- **测试**：`tests/test_r28_terminal_tabs.py`（3：两终端独立输入/增量输出/独立 resize/单关闭、状态模型接线、面板标签条 UI）；全量 437 通过；桌面重建；AX 实测创建多个标签（终端 1/2/3）并可切换。

### 终端标签拖拽排序、分屏与重命名（r29）

- **拖拽排序**：
  - 标签支持 SwiftUI `.draggable(tab.id)` + `.dropDestination(for: String.self)`，拖到另一标签上即重排；AppModel `moveTerminalTab(draggedId:before:)` 支持向左前插/向右后插（可拖到末尾），标签顺序变化不会影响活动标签或分屏目标。
- **分屏（并排两个终端）**：
  - 顶部 `分屏 / 取消分屏` 按钮（help `切换终端分屏`）；`terminalSplit` + `splitTerminalId` 状态。
  - 左 pane 显示当前 active 标签，右 pane 显示 split 标签；各有独立输出、输入框与 cursor（`TerminalTab.input` + `terminalInputBinding` + `sendTerminalInput(tabId:)`）。
  - 左右 pane 顶部分别提供 `选择左侧终端` / `选择右侧终端` 菜单与 `关闭右侧终端` 按钮；顶部标签选择到右侧标签时自动交换左右。
  - 仅 1 个标签时分屏显示右侧占位，新建终端会填到右侧并保留左侧；只剩 1 个标签时自动退出分屏；关闭/重启会同步清理或迁移分屏目标。
- **重命名**：
  - 顶部铅笔按钮（help `重命名当前终端`）或标签右键 `重命名 终端 N` 打开内联重命名条：`重命名终端` + `终端名称` 输入框 + `保存` / `取消`；空名不保存，回车/保存生效。
  - 重命名后标签、分屏 pane 标题同步更新；右键菜单仍保留 `关闭 终端 N`。
- **测试**：`tests/test_r29_terminal_tabs_extras.py`（2）；更新 r24/r28 断言；全量 439 通过；桌面重建；AX 实测分屏（左侧·终端 2 / 右侧·终端 1）与重命名（BuildTerm 保存生效）。

### 响应式布局与双向滚动（r30）

- **自适应滚动容器**：
  - 新增 `AdaptiveScrollView`：`GeometryReader` + `ScrollView([.horizontal, .vertical])`，内容最小宽度跟随视口，溢出时可左右/上下滑动，且不会把内容理想尺寸传播给窗口导致窗口自动变大。
  - 所有主要页面与 Sheet（概览/会话/智能体/工作区/例行任务/插件/MCP/模型/配置档案/网关/配置/市场/资源库/收件箱/设置首页/外观/连接/智能体编辑器/技能与插件详情/资源库预览等）改用 `AdaptiveScrollView`。
  - 长值行（KeyValueRow）、工具调用参数/结果、终端输出、文件预览与 SKILL.md/日志等文本区支持横向或双向滚动。
- **自适应页头与工具栏**：
  - `PageHeader` 使用 `ViewThatFits`：窄窗口/大字号自动回退纵向布局，操作区可横向滚动。
  - 新增 `ResponsiveBar`：工具栏空间不足时自动切换横向滚动；用于聊天顶栏（拆分两行：会话/压缩/右侧栏 + 工作区/智能体）、Composer 底部 chips、状态栏、技能安装/Taps、市场搜索/安装、资源库筛选/搜索、收件箱搜索、连接搜索、会话操作、配置/模型固定宽行、终端头部/重命名条。
- **聊天与终端自适应**：
  - 聊天会话侧栏宽度 150–256、右侧面板宽度 200–320 随窗口比例缩放；Composer 拆成输入行（+ / 输入框 / 发送）与 chips 行；右侧面板 tab 条可横向滚动。
  - 终端输出支持双向滚动；终端分屏在窄宽度下用 `ViewThatFits` 自动切为上下布局，宽窗口保持左右并排；重命名条/头部按钮可横向滚动。
- **窗口**：最小尺寸 920×620，`.windowResizability(.contentMinSize)`；在 920×700 下 100%/85%/125% 字体缩放逐页切换窗口尺寸稳定。
- **测试**：`tests/test_r30_responsive_layout.py`（3 项）+ r22 断言更新；全量 442 通过；桌面重建；AX 实测全部页面、设置子页、连接/编辑/预览 Sheet、终端分屏/重命名、echo 会话与终端输入。

### 右侧边栏拖拽调宽与终端中文输出（r31）

- **右侧边栏左右拖拽**：
  - `AppearanceStore.rightPanelWidth`：默认 320，范围 200–760，持久化到 `fish.layout.rightPanelWidth`，`恢复默认` 会复位到 320。
  - 聊天右侧面板与主内容之间新增 10pt 拖拽命中区（3×36 指示条）：悬停变色与 `NSCursor.resizeLeftRight`，向左拖加宽、向右拖收窄；宽度按窗口宽度和左会话栏动态 clamp，主内容至少保留 200pt。
  - 右键拖拽条 `恢复默认宽度`；help `左右拖拽调整右侧边栏宽度`；调节结果实时作用于右侧面板（终端/文件/变更/概览）和终端分屏布局。
- **终端中文/UTF-8 可读性**：
  - 终端读取线程改用 `codecs.getincrementaldecoder("utf-8")("replace")` 增量解码，跨 read 分块的多字节中文不再变成 `�`；EOF 做 final flush。
  - `ensure_utf8_locale` 在 `LC_ALL/LANG/LC_CTYPE` 为 `C/POSIX` 等非 UTF-8 值时强制 `en_US.UTF-8`，并设置 `PYTHONIOENCODING=utf-8` 与 `TERM=xterm-256color`。
  - `TerminalTextFilter` 跨块剥离 ANSI CSI/OSC 与 ESC 序列、过滤 C0 控制字符、处理退格、`
` 归一化、孤立 `
` 做行覆盖，避免 zsh 提示符/进度条留下乱码与控制码。
  - `write` 循环写完整 UTF-8 字节；读线程关闭时使用本地 fd 快照并捕获 `TypeError`，避免关闭终端时线程异常。
- **测试**：`tests/test_r31_right_sidebar_resize_and_terminal_utf8.py`（6 项：慢速逐字节中文分块、LC_ALL=C 下 locale= UTF-8、中文输入回显、ANSI/CR/OSC/退格过滤、宽度持久化/拖拽 UI 接线、UTF-8 实现）；r22/r30 断言更新；全量 448 通过；桌面重建；AX+CGEvent 实测拖拽改宽并持久化（320→443→490）、终端 `printf '你好，世界'` 输出清晰无替换字符/ESC。

### 隐藏窗口标题与直接输入终端（r32）

- **移除桌面顶部标题**：
  - AppDelegate 设置 `window.titleVisibility = .hidden`、`titlebarAppearsTransparent = true`、`window.title = ""`，ContentView 设置 `.navigationTitle("")`；窗口标题栏不再显示 “Fish Harness” 文本（对齐 Hermes 桌面隐藏标题栏），保留左侧栏品牌 Logo/名称；AX 实测窗口 title 为空。
- **右侧终端改为直接输入**：
  - 新增 `desktop/TerminalSurfaceView.swift`：AppKit `NSTextView` 交互终端面板，点击即可直接输入；不再使用底部输入框/发送按钮。
  - 键盘映射：字符直接发送；Return 发送 `\r`（执行）；Backspace/DEL、Tab、Shift+Tab、Esc、方向键、Home/End、PageUp/PageDown、F1–F12、Ctrl 组合键（含 Ctrl-C）、Option 修饰等映射为 PTY 字节序列；Cmd+V 粘贴（自动换行归一化），支持选中复制。
  - 输出区只读可选中、等宽字体随字体缩放、自动滚底、焦点边框与空态提示；`GeometryReader` 按面板尺寸计算 cols/rows 并调用 `resizeTerminal` 调整 PTY。
  - AppModel 新增 `sendTerminalKeys`（按 tab 链式写入保序，写完立即轮询），轮询间隔 100ms；关闭/重启终端清理写入任务；工具栏保留新建/切换/分屏/重命名/Ctrl-C/重启/清空/关闭。
  - 后端 `TerminalTextFilter` 修复连续 `\r`（`\r\r\n`）不再误删命令回显；直接 Enter 的 `\r` 执行后命令行与输出完整清晰。
- **测试**：`tests/test_r32_title_and_direct_terminal.py`（4 项）；更新 r24/r28/r29/r30 断言；全量 453 通过；桌面重建；AX 实测窗口 title 为空、终端 AXTextArea 直接输入 `echo ...`+Enter 执行、粘贴中文 `echo 中文_测试` 正常、无底部输入框/无 `发送终端输入` 按钮。

### 对话页标题对齐 PageHeader（r33）

- ChatView 顶部重构为与其它页面一致的 PageHeader 风格：
  - 对话标题菜单使用 `FishFont.display`（30pt 粗体）替代原来的 14pt ui 小字；标题本身可点击切换会话，带下拉箭头与 `切换会话` 提示。
  - 工作区 / 智能体菜单放在标题下方副标题行，字号与 PageHeader subtitle 一致。
  - 侧栏切换、新建对话、会话操作菜单、压缩、右侧栏切换保留在右侧 `chatHeaderActions`（ResponsiveBar 可横向滚动）。
  - 顶部使用与 PageHeader 相同的 `ViewThatFits(in: .horizontal)` 自适应布局和 18/12 内边距；窄宽自动堆叠并横向滚动操作区。
- AX 实测对话标题菜单位置 `x=861,y=94`、高度 35，与“智能体”“例行任务”等页面 PageHeader 标题位置和高度一致；工作区/智能体行位于副标题基线。
- 测试：`tests/test_r33_chat_title_header_alignment.py`（3 项）+ r30 更新；全量 456 通过。

### 全套端到端测试（r34）

- 新增可复现 E2E 脚本（隔离临时 HOME/CWD，离线 provider）：
  - `scripts/e2e/cli_e2e.py`：CLI/平台 18 项（doctor/init/run/exec/repl/app-server/sessions/config/provider/model/profile/workspace/agent/skills/plugins/mcp/cron/gateway/catalog/context/learn 等）。
  - `scripts/e2e/api_e2e.py`：真实 `desktop-backend` 进程 15 项（chat/SSE/会话/agents/sections/workspaces/cron+inbox/skills+taps/plugins/mcp/models/profiles/config/connections/library/workspace panel+git/terminals/web）。
  - `scripts/e2e/core_e2e.py`：核心运行时 8 项（真实工具往返/越界拒绝/read-only/审批允许拒绝/压缩/子代理/MCP 工具/技能+上下文）。
- 桌面 App AX 实测：全部页面与设置子页、Sheet（技能详情/资源库预览/连接 Gmail）、直接终端输入、右侧边栏拖拽、⌘K 命令面板、⌘, 设置、`--smoke`。
- E2E 修复：`fish workspace resolve <path>` 单参数路径解析；⌘, 设置命令改由标准 `.appSettings` 命令组绑定。
- 结果：CLI 18/18、API 15/15、核心 8/8、桌面实测通过；全量 459 测试通过；详细报告见 `docs/E2E_REPORT_R34.md`。

### 桌面窗口最小宽度（r35）

- 桌面窗口最小宽度由 920 提升到 **1200**（`ContentView.frame(minWidth: 1200, minHeight: 620)` + `.windowResizability(.contentMinSize)`），避免缩窄时输入框被侧栏挤压。
- 对话主列最小宽度 **380**（`centerMinWidth`）；右侧边栏最大宽度公式按主列最小宽度让位（`geo.size.width - leftWidth - centerMinWidth - handleWidth`）；输入框 `TextField` 设置 `.layoutPriority(1)`，不被加号/发送按钮挤掉。
- AX 实测：尝试把窗口拉到 900x700 被限制为 1200x700；1200 宽时对话输入框宽度 252px，占位文案“给 Fish 发消息…”完整显示；1400 宽时输入框 424px。
- 测试：`tests/test_r35_chat_min_width.py`（2 项）+ r30 更新；全量 461 通过。

### 技能在线新建/编辑/全文搜索 + 资源库语义搜索（r36）

- 技能：`SkillHub.create_skill` / `save_skill`（用户技能与已安装技能均可编辑，lock 哈希同步，审计通过；拒绝非法名、重复名与私钥内容）；`search` 覆盖 SKILL.md 正文与关联引用文件，返回 match/snippet。CLI 新增 `fish skills create/edit --description --body/--from-file`；Desktop API 新增 `POST /skills`、`PUT /skills/{name}`；桌面技能页新增“新建技能”表单与详情页“编辑/保存修改”，搜索框改为全文搜索。
- 资源库：`GET /library?q=` 升级为本地语义相关性搜索（零依赖：CJK 二元组/单字 + 英文词干 + 同义词扩展 + 短语加权），返回 `semantic: true`、`score`、`match`、`snippet`；支持“部署说明”→“安装与发布配置指南”、英文 deployment guide 等同义查询，原元数据搜索保留。
- 测试：`tests/test_r36_skills_library.py` 7 项；全量 468 通过。

### 终端持久化/ANSI 彩色/输入法组合（r37）

- 布局持久化：桌面端把终端标签标题/工作目录、active/split 状态编码存到 `fish.layout.terminalLayout`；启动 boot 时按保存内容重建 PTY 标签（cwd 失效时回退默认目录）并恢复激活/分屏；关闭最后一个终端时清空布局。
- 上限：后端默认终端上限 16，可用 `FISH_TERMINAL_MAX_SESSIONS`（1–64）调整；超限仍返回 `too many open terminals`。
- ANSI 彩色：后端新增独立 `styled` 增量流（`styled_cursor`，保留 SGR 颜色、剥离其它 CSI/光标控制，plain `output` 仍无 ESC）；`GET /terminals/{id}?since=&styled_since=` 返回两路；桌面 `TerminalTab.styled` + `AnsiTextRenderer` 解析 SGR（16/256/真彩色、加粗/斜体/下划线/背景）并用 `NSAttributedString` 渲染。
- 输入法：`TerminalKeyTextView` 接入 `interpretKeyEvents` + `insertText`/`setMarkedText`/`unmarkText`/`hasMarkedText`/`markedRange`/`selectedRange`/`firstRect`，支持中文输入法组合提交后送入 PTY；特殊键/Ctrl/Option 仍走原始字节编码。
- 实测：AX 启动恢复 `R37恢复终端` 成功（默认 layout 注入后启动）；全量 474 测试通过。
- 仍有限制：未实现 VT100 全屏网格/光标定位（全屏 TUI 如 vim/top 的 alternate screen 不完整，ANSI 颜色/基础行编辑可用）。

### 边界闭环：Telegram/像素快照/外部 MCP（r38）

- Telegram：`TelegramAdapter` 实现 Bot API `getUpdates` 轮询与 `sendMessage`（超长分片、错误返回 `SendResult(ok=false)`）；`Gateway.run_once` 入站→runner→出站/路由/ledger 通过本地模拟 Bot API 全链路测试；`fish gateway run` 支持 `kind=telegram`（`spec.token` / `spec.token_env` / `TELEGRAM_BOT_TOKEN`，可配 `base_url`）。
- 像素快照：设置 `FISH_SNAPSHOT_PATH=<png>` 启动桌面 App，AppDelegate 3.5s 后用 `bitmapImageRepForCachingDisplay` + `cacheDisplay` 进程内导出 PNG 并退出（无需屏幕录制权限）；`scripts/e2e/desktop_snapshot_e2e.py` + `png_diff.swift` 做基线像素对比（默认基线 `docs/e2e_baseline/desktop_chat.png`，本次 changed_ratio≈0.002）。
- 外部 MCP：`scripts/e2e/mcp_external_e2e.py` 以 `npx @modelcontextprotocol/server-everything` 真实外部 stdio MCP 服务器完成 add/test，发现 13 个工具（echo/get-sum 等）。
- 真实外部 LLM：`scripts/e2e/live_openai_e2e.py`（不落/不打印密钥，仅传 env 名）。本机用 `AZURE_OPENAI_API_KEY` 对 `https://api-cn.omnimaas.cn/v1` 实测返回 HTTP 403（凭据/端点不可用，不伪造 PASS）；OpenAI 兼容 HTTP/SSE/tool 解析已有本地 HTTP 服务器单测覆盖。
- 仍然需要外部条件：OAuth 第三方真实账号弹窗、微信扫码真实收发、Telegram 真实 bot token 收发；终端全屏 TUI/VT 光标网格尚未实现（ANSI 颜色/基础行编辑/IME 组合已支持）。

### 第一波：Composer/会话/插件配置/自动化（r39）

- Composer：模式选择（standard/chat/ptc/minimal/creator，chat/minimal 映射只读）、访问模式标签、token 估算、`@plugin:name`/`@session:id`/`@skill:name` 引用展开、空白输入框 ↑/↓ 召回历史。
- 会话：侧栏分组（按工作区/单列表）、排序（最近更新/手动）、归档全部（POST /sessions/archive-all）。
- 插件：GET/POST /plugins/builtin → 子智能体递归深度/并行数/默认模型/允许选模型、终端最大会话数/超时、自动授权审查；桌面插件页“内置配置”表单。
- 自动化：搜索、状态筛选（全部/已开启/已暂停/已结束）、新建任务方式下拉、推荐模板区。
- 测试：tests/test_r39_wave1_composer_sessions_plugins_cron.py 7 项；全量 484。

### 第二波：浏览器/侧栏对话/轨迹/压缩摘要（r40）

- 后端：`GET /sessions/{id}/trajectory` 生成只读轨迹（user/assistant/tool/compaction/turn/step/event），`GET /sessions/{id}/compaction` 返回压缩摘要，`POST /sessions/{id}/side` 派生“侧栏 · …”会话。
- 右侧栏：新增“浏览器”（WKWebView + 地址栏）、“侧栏对话”（/side 与拖拽会话到侧栏，支持继续对话）、“轨迹”（事件时间线 + 压缩摘要预览）标签；增加“分屏”“全屏”入口。
- Composer `/side` 命令；会话行 `.draggable(session.id)`，右侧栏 `.dropDestination(for: String.self)` 打开会话。
- 测试：tests/test_r40_wave2_browser_trajectory_sidechat.py 4 项；全量 488。

### 第三波：审阅/Worktree、连接器/MCP 导入、插件发现、IM、创造模式（r41）

- 代码审阅/Worktree：`GET /reviews`（gh/glab 检测与 PR/MR 列表）、`GET/POST/DELETE /worktrees` 真实 git worktree 创建/列表/移除；桌面新增“审阅”页面（ReviewsView）。
- 连接器与 MCP 导入：`GET /connectors`（Linear、Notion、飞书/Lark、企业微信、腾讯文档/会议、钉钉）、`POST /connectors/{id}` 持久化；`POST /mcp/import` 从 Claude/Codex 配置导入 mcpServers。
- 插件发现：`GET/POST/DELETE /plugins/indexes`、`GET /plugins/discover`、`POST /plugins/discover/install`；桌面插件页新增“发现”与“连接器”标签。
- IM：`FeishuAdapter`（飞书/Lark webhook）、`QQAdapter`（OneBot HTTP 私聊/群聊发送）；本地模拟服务器 E2E 通过。
- 创造模式：`POST /creator/draft` 预览技能/插件文件，`POST /creator/save` 落盘技能或插件；桌面插件页“创造模式”草稿/保存。
- 测试：tests/test_r41_wave3_reviews_connectors_im_creator.py 7 项；全量 495。

### 第四波：CUA opt-in、语音、远程设备配对（r42）

- 自动电脑操作（CUA）：`GET /cua/status` 默认 disabled；`POST /cua/config` 启用并保存实时预览/虚拟指针/允许系统鼠标键盘偏好；`POST /cua/permissions` 按应用授权、`DELETE /cua/permissions` 清空；`/cua/plan` 在 disabled 时 403、启用后返回 app_allowed/requires_approval/steps；`/cua/act` 仅 dry-run 安全返回，真实执行需要原生 helper（当前返回 501）。桌面插件页“自动电脑操作”配置/权限面板。
- 语音：`GET/POST /voice/config` 开关；`/voice/transcribe` 通过 `FISH_VOICE_TRANSCRIBE_CMD` 调用外部 STT 命令；`/voice/speak` 通过 `FISH_VOICE_TTS_CMD`（缺省用系统 `say`）朗读；关闭时 403。桌面插件页“语音输入与语音朗读”配置区。
- 远程连接：`POST /remote/pair/start` 生成一次性配对码（10 分钟），`POST /remote/pair/claim` 设备登记并返回一次性 token（只存 sha256），`GET /remote/devices`、`POST /remote/devices/{id}/revoke` 撤销；桌面“网关”页“远程连接”生成配对码/设备列表/清除配对。
- 测试：tests/test_r42_wave4_cua_voice_remote.py 5 项；全量 500。

### 安全与交付加固（r43）

- P0 控制面安全：`ConsoleServer` 增加 `require_auth`、Host/Origin 校验与 JSON Content-Type 校验；`desktop_backend` 默认生成 32 字节随机 token 并强制认证；Swift `APIClient` 全请求（含 SSE/`--smoke`）携带 `X-Fish-Token`。
- P1 信任边界：项目 hooks/plugins 默认不加载，新增 `trust.py` 与 `/trusted-projects` API，显式信任后才生效。
- P1 接口边界：worktree 路径限制在仓库父目录并校验 branch；MCP 导入拒绝敏感路径/超大文件/非 JSON；插件索引拒绝回环/私网 URL 与重定向；远程配对 claim 5 次/60 秒限流。
- 发布卫生：版本统一 0.2.0、补 MIT LICENSE、README 测试数修正、新增 `.github/workflows/ci.yml`；构建脚本支持 `FISH_EMBED_PYTHON` 内嵌独立 Python 运行时，App 优先使用 `Contents/Resources/python/bin/python3`。
- 真实模型 E2E：`scripts/e2e/deepseek_e2e.py` 使用真实 `deepseek-flash` 完成工具调用写文件 + 认证桌面 HTTP 对话，结果见 `docs/E2E_R43_DEEPSEEK.md`。
- 测试：tests/test_r43_p0_p1_hardening.py 10 项；r44 后全量 515；r45 后全量 518；r46 后全量 522；r47 后全量 525；r48 后全量 528；r51 后全量 531；r54 后全量 533；r55 后全量 536；r56 后全量 538。

### 下一阶段优先级（r44）

- CUA 原生 helper：新增 `desktop/tools/cua_helper.swift`（check 调用 `AXIsProcessTrusted`/`CGPreflightScreenCaptureAccess`，act 通过 `CGEvent` 执行 click/move/type/key/activate），构建脚本编译到 `Contents/Resources/bin/cua_helper`；App 启动后端时注入 `FISH_CUA_NATIVE_HELPER`；`/cua/status` 返回实时 TCC 权限，`/cua/act` 仅在 enabled + 应用授权 + allow_system_input + helper 可用时真实执行并写 `cua_audit.jsonl`（否则 403/501）。
- 语音 provider：`/voice/config` 支持 `provider=command|openai`、`base_url`、`model`、`tts_model`、`voice`、`api_key_env`（响应不回显 key）；OpenAI-compatible transcribe 走 multipart `/audio/transcriptions` + Bearer，speak 走 `/audio/speech` 并把音频保存到 `home/voice/tts-*.mp3`；原 command/system 路径保留。
- 远程客户端传输：配对 claim 返回的设备 token 可用于 `GET /remote/client/status`、`GET/POST /remote/client/messages`（HTTP header `X-Fish-Device-Token`）；缺失/未知 token 401、撤销设备 403，消息按设备持久化并可拉取。
- 连接器 OAuth：`GET /connectors/{id}/oauth/start` 读取 `FISH_OAUTH_<ID>_CLIENT_ID/CLIENT_SECRET/AUTH_URL/TOKEN_URL/REDIRECT_URI/SCOPES` 生成授权 URL 与一次性 state；`POST /connectors/{id}/oauth/callback` 校验 state、交换 token、以 0600 保存到 `home/connections/<id>.json` 并标记 enabled/connected，响应不回显 token/secret。
- 测试：tests/test_r44_next_stage_cua_voice_remote_oauth.py 5 项；全量 515。

### 桌面拆模块、Swift XCTest 与签名公证流水线（r45）

- Swift Core 模块：`desktop/Core`（SwiftPM 包 `FishDesktopCore`）提供无 UI 的 `DesktopLogic`（token 估算、provider 归一、reasoning 文案、会话标题/年龄）；`FishHarnessApp.swift` 与 `SessionMenuViews.swift` 改为调用该模块。
- Swift XCTest：`desktop/Core/Tests/FishDesktopCoreTests/DesktopCoreTests.swift`（XCTest + `@testable import FishDesktopCore`，5 个用例）；`scripts/test_desktop.sh` 在工具链提供 XCTest 时运行 `swift test --package-path desktop/Core`，在仅安装 Command Line Tools（无 XCTest）

  的机器上回退到纯 Swift 自测运行器 `SelfTestMain.swift`，输出 `Executed 5 tests, with 0 failures`。
- 入口拆分：`desktop/AppEntry.swift` 承载 `FishHarnessApp` / `SmokeRunner` / `Launcher`；`AppDelegate`（含 `FISH_SNAPSHOT_PATH` 快照）保留在 `FishHarnessApp.swift`；build 脚本编译 Core 源码与 AppEntry。
- Developer ID 签名/Notarization：新增 `desktop/FishHarness.entitlements`、Info.plist 麦克风/AppleEvents 说明、`scripts/sign_notarize.sh`（`codesign --options runtime --timestamp --entitlements` 签名内嵌 runtime/helper/App、`notarytool submit --wait`、`stapler staple/validate`、`spctl --assess`，`--preflight/--sign-only/--notarize-only`）。
- 当前本机 `security find-identity` 无有效 Developer ID Application 证书、无 notary 凭据，`scripts/sign_notarize.sh --preflight` 如实返回 `SIGNING_PREFLIGHT_BLOCKED`（`DEVELOPER_ID_MISSING` / `NOTARY_CREDENTIALS_MISSING`），未伪造签名或公证结果。
- 测试：tests/test_r45_desktop_modules_xctest_notarize.py 3 项；全量 518。

### r46：真实 DeepSeek 多场景 E2E + 桌面新能力 UI 闭环 + AX/截图回归

- 真实 DeepSeek 多场景（`scripts/e2e/deepseek_scenarios_e2e.py`，`deepseek-flash`）：流式 SSE、工具审批允许/拒绝、上下文压缩、无效模型错误隔离与恢复、并发 HTTP 对话，全部通过；报告 `docs/E2E_R46_DEEPSEEK.md`。发现短历史压缩后 token 可能增加（真实摘要较详细），列为后续压缩质量优化项。
- 桌面 UI 闭环：插件页 CUA helper/辅助功能/屏幕录制状态与“检查权限”；语音 provider（命令/系统、OpenAI 兼容）配置字段与保存；连接器 OAuth 授权 sheet（开始授权、state、授权码回调、回调地址）；网关页远程设备 token 拉取远程消息。APIClient/Models 增加对应类型与方法，build 加入 `ConnectorOAuthViews.swift`。
- AX/截图回归：新增 `scripts/e2e/desktop_pages_snapshot_e2e.py`，用 `FISH_INITIAL_SECTION` 依次启动 plugins/connections/gateway/reviews 页面，System Events AX 验证进程/窗口，`FISH_SNAPSHOT_PATH` 生成 PNG 并校验尺寸/大小；4/4 PASS，报告 `docs/E2E_R46_DESKTOP_PAGES.json`。
- 本地 CI 等价脚本：`scripts/ci_local.sh` 实跑 compile + 522 tests + CLI/API/Core E2E + desktop core tests + desktop build，结果 `CI_LOCAL_OK`；本机仅 CLT 无 XCTest、且仓库无 remote，因此真实 `swift test` 与 GitHub Actions 仍待在带 Xcode/XCTest 的 CI 环境验证。
- 测试：tests/test_r46_deepseek_scenarios_desktop_ui_ax.py 4 项；全量 522。

### 跨平台桌面重构：Electron + Web Renderer（r47；r57 完成全功能迁移并移除 Swift）

- 新的默认桌面实现：`apps/desktop`，架构对齐 Hermes Desktop：Electron 壳（`electron/main.mjs`、`preload.cjs`、`backend.mjs`）+ React/TypeScript/Vite Web 渲染层 + 本地 Python HTTP 后端（`desktop_backend`，127.0.0.1 随机端口，`X-Fish-Token` 认证，contextIsolation=true / nodeIntegration=false）。
- 跨平台：`electron/backend.mjs` 按 `process.platform` 选择 `Resources/python/bin/python3`（macOS/Linux）或 `python.exe`（Windows），支持 `FISH_PYTHON`、打包内嵌运行时、`PYTHONPATH`、Windows `taskkill` 清理；`electron-builder.config.cjs` 提供 mac dmg/zip、Windows nsis、Linux AppImage/deb 目标，`scripts/stage-backend.mjs` 复制 Python 后端与可选独立运行时。
- Renderer 功能：概览、流式对话（工具审批 allow/deny）、会话、智能体、工作区、定时任务、技能、插件（内置配置 / CUA 自动电脑操作 / 语音 provider / 插件发现 / 创造模式）、MCP、连接器 OAuth、网关与远程设备/消息、模型、配置、资源库、收件箱、审阅与设置；支持深色/浅色主题。
- r57 起 SwiftUI 实现（`desktop/`、`scripts/build_desktop_app.sh`、`scripts/test_desktop.sh`、`dist/FishHarness.app`）已删除；Electron 为唯一桌面主线，功能迁移映射见 `docs/ELECTRON_MIGRATION.md`。
- 开发/构建：`cd apps/desktop && npm install && npm run build && npm start`；`npm run smoke` 启动隐藏 Electron 窗口并验证 renderer + 后端；`npm run dist:mac|dist:win|dist:linux` 打包；CI 增加 macos-14 / ubuntu-latest / windows-latest 桌面矩阵（typecheck、test、build、stage、macOS Electron smoke）。

See `docs/HERMES_STUDY.md` for the full Hermes source survey and the mapping table.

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
