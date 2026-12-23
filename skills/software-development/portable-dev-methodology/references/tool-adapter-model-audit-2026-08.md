# Tool Adapter Model Audit — 2026-08-20

Latest model capabilities for all 7 coding tools. Use this to check adapter
model tables for drift. Re-audit every 2-3 months (monthly recommended — the
2026-06 → 2026-08 window saw a MAJOR generation jump across every tool).

## Research Protocol

1. Check GitHub releases (API): `curl -sL https://api.github.com/repos/<org>/<repo>/releases?per_page=5`
2. Check official docs for model pages (browser for JS-rendered pages)
3. Check CLI/tool CHANGELOG for model announcements
4. Cross-check pricing pages for date-stamped model iterations

## Codex CLI (v0.149.0-alpha.3, 2026-08-20)

- **gpt-5.6** — newest frontier. Variants: gpt-5.6-luna, gpt-5.6-sol, gpt-5.6-terra.
- **gpt-5.5** — previous frontier (was "start with gpt-5.5" in 2026-06, now superseded).
- **gpt-5.4-mini** — faster, lower-cost for subagents and fast lane.
- **gpt-5.3-codex-spark** — research preview (Pro only).
- CLI: `codex -m gpt-5.6`, `codex exec` (non-interactive).
- Docs: https://developers.openai.com/codex/models

## Claude Code (v2.1.237, 2026-08-20)

- **opus 5** (`claude-opus-5`) — current default Opus. 1M context, fast mode ($10/$50 per Mtok).
- **sonnet 5** (`claude-sonnet-5`) — current default model. 1M context, promotional pricing.
- **opus 4.8** — previous Opus (fast mode applies to Opus 5 and 4.8).
- **fable 5** — lightweight tier, lighter than haiku.
- **haiku** — fastest, lightest.
- Effort levels: `low` → `medium` → `high` → `xhigh` (Opus 5 and Opus 4.8).
- New: `ANTHROPIC_DEFAULT_MODEL` env var, "Concise" output style, `notify_when_idle`.

## DeepSeek

- **deepseek-v4-pro** (DeepSeek-V4-Pro-0813) — current general-purpose + reasoning model.
- **deepseek-v4-flash** (DeepSeek-V4-Flash-0731) — fastest, cheapest.
- ⚠️ `deepseek-chat` / `deepseek-reasoner` names are SUPERSEDED — the model list now exposes only v4-pro / v4-flash.
- Docs: https://api-docs.deepseek.com/quick_start/pricing

## Kimi (Moonshot)

- **kimi-k3** — flagship, latest and most intelligent.
- **kimi-k2.7-code** — coding-specialized intermediate.
- **kimi-k2.6** — previous generation (fast lane).
- Docs: https://platform.moonshot.cn/docs

## Gemini

- **gemini-3-pro-preview** — current pro generation.
- **gemini-3.1-flash** / **gemini-3.1-flash-lite** — current flash generation (fast lane).
- **gemini-2.5 series** — previous generation (still listed).
- Note: 2.5 → 3.0 → 3.1 jump within the audit window.

## Cursor

- Multi-model proxy. Current: GPT-5.6, Gemini 3.1, Gemini 3.7, Claude Opus/Sonnet/Fable (5th gen).
- Agent mode context varies; model availability depends on subscription tier.
- Names are directional, not authoritative.

## GitHub Copilot

- Multi-model proxy. Claude Sonnet 5 (all-rounder), Claude Opus 5, GPT-5.x, Claude Haiku.
- Model availability varies by subscription tier; names are directional.
- Instruction file limit: ~8KB for `.github/copilot-instructions.md`.
