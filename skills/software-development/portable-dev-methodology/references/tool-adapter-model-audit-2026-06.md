# Tool Adapter Model Audit — 2026-06-12

Latest model capabilities for all 7 coding tools. Use this to check adapter
model tables for drift. Re-audit every 2-3 months.

## Research Protocol

1. Check GitHub releases (API): `curl -sL https://api.github.com/repos/<org>/<repo>/releases?per_page=5`
2. Check official docs for model pages
3. Check CLI help: `<tool> --help` or `<tool> -h`
4. Use browser to navigate docs pages and extract model names via `browser_console`

## Codex CLI (v0.140.0-alpha, 2026-06-12)

- **gpt-5.5** — newest frontier. "For most tasks in Codex, start with gpt-5.5."
- **gpt-5.4** — previous frontier. Strong reasoning.
- **gpt-5.4-mini** — faster, lower-cost for subagents and fast lane.
- **gpt-5.3-codex-spark** — research preview, near-instant iteration (Pro only).
- New features: AGENTS.md native, Hooks, Non-interactive Mode, Rules, Skills, MCP, Subagents.
- CLI: `codex -m gpt-5.5`, `codex exec` (non-interactive).
- Docs: https://developers.openai.com/codex/models

## Claude Code (v2.1.175, 2026-06-12)

- **opus 4.8** — most capable, xhigh effort supported.
- **opus 4.7** — previous Opus, xhigh effort supported.
- **sonnet 4.6** — balanced performance/cost (model flag: `claude-sonnet-4-6`).
- **haiku** — fastest, lightest.
- **fable** — new lightweight tier, even lighter than haiku.
- Effort levels: `low` → `medium` → `high` → `xhigh` (Opus 4.7+).
- New: Routines, Fast mode on Opus, /usage breakdown.
- CLI: `claude --model opus --effort xhigh`.

## DeepSeek

- **deepseek-chat** — latest general-purpose, replaces v4-pro for most tasks. 128K context.
- **deepseek-reasoner** — dedicated reasoning model. 64K context. 2-3x cost vs chat.
- **deepseek-v4-pro** — previous generation, still available.
- **deepseek-v4-flash** — fastest, cheapest.
- Docs: https://api-docs.deepseek.com/quick_start/pricing

## Kimi (Moonshot)

- **kimi-k2.6** — latest, most intelligent. Best for spec/plan/review.
- **kimi-k2.5** — previous generation, still strong.
- **moonshot-v1** — fast, cost-effective for fast lane.
- Docs: https://platform.moonshot.cn/docs

## Gemini

- **gemini-2.5-pro** — strongest, 1M+ context window.
- **gemini-2.5-flash** — faster, lower cost.
- **gemini-2.5-flash-lite** — cheapest, fast lane only.
- Note: No native hook system for auto gate enforcement.

## Cursor

- Multi-model proxy. Available models depend on subscription tier.
- Models typically: Claude 3.5 Sonnet, GPT-4o, GPT-4o-mini, Claude Opus.
- Agent mode: ~200K context. Chat mode: ~32K context.
- Switch: Settings → Models or `/model` in Chat.

## GitHub Copilot

- Multi-model proxy. Models depend on subscription (Free/Pro/Business/Enterprise).
- Models: Claude 3.5 Sonnet, Claude 3.5 Haiku, GPT-4o, GPT-4o-mini.
- Agent mode: ~128K context. Chat: ~8-32K.
- Instruction file limit: ~8KB for `.github/copilot-instructions.md`.
