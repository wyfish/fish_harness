# Latest Model Research — 2026-10-08

Models and tool capabilities discovered during the 2026-10 adapter re-audit.
Use this as a quick reference when auditing adapter model tables for staleness.

## Research Protocol

For each tool, check the official docs or API:
- Codex: https://developers.openai.com/codex/models + https://learn.chatgpt.com/docs/models + GitHub releases (openai/codex)
- Claude Code: https://platform.claude.com/docs/en/models/overview + GitHub CHANGELOG (anthropics/claude-code)
- DeepSeek: https://api-docs.deepseek.com/quick_start/pricing + /api/list-models
- Kimi: https://platform.moonshot.cn/docs/pricing/chat
- Gemini: https://ai.google.dev/gemini-api/docs/models + Gemini API release notes
- Cursor: https://docs.cursor.com/en/account/models
- Copilot: GitHub Copilot docs (multi-model proxy)

## Current Models (as of 2026-10-08)

### Claude Code (v2.1.284+; current 2.1.288)
- **opus 5.5** (`claude-opus-5-5`, 2026-09-22) — default model in Claude Code since
  v2.1.280 on Pro/Max/Team/Enterprise/API. 1M context, $4/$20 per Mtok, default effort `medium`.
- **sonnet 5.5** (`claude-sonnet-5-5`, 2026-09-28) — default Sonnet on the Anthropic API
  since v2.1.284. 1M context, $2/$10. Terminal-Bench 4.0: 70.6% (vs Opus 5.5's 66.4%).
- **fable 5.1** (`claude-fable-5-1`, 2026-09-01) — top long-horizon tier, $10/$50; never a default.
- **haiku 5.5** (`claude-haiku-5-5`, 2026-10-07) — newest small/fast tier; supersedes haiku 4.5
  (retirement "no sooner than 2026-10-15").
- Effort dial: `low` → `medium` → `high` → `xhigh` → `max`. `opusplan` alias plans with Opus
  and builds with Sonnet.
- Legacy (still available): fable 5, opus 5, opus 4.8, sonnet 5, haiku 4.5.

### Codex CLI (v0.160.0; current)
- **gpt-6-astra** (`gpt-6-astra`, 2026-09-03) — flagship. 1.05M context / 128K output, $10/$50,
  reasoning `low`→`max`. Bundled default from CLI 0.153.4 when no model is configured.
- **gpt-6.1-sol** (`gpt-6.1-sol`, 2026-09-29) — near-Astra at lower cost; everyday lean/full driver.
- **gpt-6-sol** (`gpt-6-sol`, 2026-09-22) — $2/$10; model picker from CLI 0.156.1.
- **gpt-6-luna** (`gpt-6-luna`, 2026-09-22) — $0.10/$0.50; recommended by the rate-limit switch prompt.
- Still selectable during rollout: gpt-5.6 sol/terra/luna. `gpt-5.3-codex-spark` = Pro research preview.
- Deprecation: `gpt-5.5` leaves Codex with ChatGPT sign-in on 2026-10-14; `gpt-5.4` /
  `gpt-5.4-mini` retired 2026-08-31.

### DeepSeek (official ids: `deepseek-flash`, `deepseek-v4-pro`)
- **`deepseek-flash`** — model version DeepSeek-V4.1-Flash (2026-09-10); native multimodal,
  1M context, concurrency 2500. ⚠️ `deepseek-v4.1-flash` is NOT an API id — it appears only in
  third-party catalogues. The official Models & Pricing page is the authority for ids.
- **`deepseek-v4-pro`** — model version DeepSeek-V4-Pro-0813 (GA 2026-08-13), 1.6T params,
  1M context, concurrency 500. DeepSeek announced a phase-out on 2026-09-10 but confirmed in
  the same changelog that V4-Pro API service continues with unchanged billing.
- **Retired legacy names**: `deepseek-v4-flash`, `deepseek-v4-flash-vision-exp` (still accepted,
  routed to V4.1-Flash, billed at Flash price). **Discontinued 2026-07-24**: `deepseek-chat`,
  `deepseek-reasoner`.
- **Pricing**: peak/off-peak, off-peak = half of peak; output-token peak $1.2/Mtok (flash) vs
  $3.96/Mtok (v4-pro).
- **Thinking mode**: `reasoning_effort` = `low` / `high` / `max` on both ids.
- ⚠️ Correction: the whole current family is 1M-context. The 2026-08 note claiming 128K (pro) /
  64K (flash) was wrong, and the first 2026-10 pass carried price figures from an aggregator —
  both are now sourced from the official Models & Pricing table.

### Kimi (Moonshot)
- **kimi-k3** — flagship (2026-07-16), 2.8T MoE, 1M context, native vision. Still current.
- **kimi-k2.7-code** — coding-specialized intermediate.
- **kimi-k2.6** — previous generation (2026-04-20, 262K context) — **not** 128K as the 2026-08 note said.
- K4 unannounced; Moonshot's naming history (K2 → K2.5 → K2.6 → K2.7 → K3) favours a K3.x point release.

### Gemini (Google DeepMind)
- **gemini-3.5-pro** (2026-07-17) — 2M context, Deep Think reasoning locked to the Ultra tier.
- **gemini-3.8-flash** / **gemini-3.8-flash-cyber** (2026-09-02) — current workhorse flash tiers.
- **gemini-3.5-flash-lite** (2026-10, shipped with Gemini CLI v0.62) — cheapest tier.
- Previous generation: the gemini-2.5 series and the gemini-3-pro-preview / 3.1-flash previews.

### Cursor
- Multi-model proxy. Oct-2026 roster: Claude Opus 5.5 / Sonnet 5.5, GPT-6 Sol, Gemini 3.8 Flash,
  Grok 4.7, Kimi K3, plus first-party Composer. GPT-6 Astra and Fable 5.1 are NOT in Cursor.
- Model availability depends on subscription tier; names are directional.

### Copilot
- Multi-model proxy. Oct-2026 roster: Claude Opus 5.5 (picker since 2026-09-22), GPT-6 Astra / Sol / Luna,
  Gemini 3.8 Flash, Grok 4.7, Kimi K3. Tiers: Free / Pro / Pro+ / Business / Enterprise / Max.
- Model choice requires a paid plan; names are directional (reflects host platform).

## Key Findings for Adapter Maintenance

1. **September was another cross-vendor major bump.** Claude 5 → 5.5 (plus Fable 5.1 and Haiku 5.5),
   OpenAI 5.6 → GPT-6, Gemini 3.x → 3.5 Pro / 3.8 Flash, DeepSeek V4 → V4.1. The 2026-08 snapshot
   went stale in under seven weeks — keep the monthly re-audit cadence.
2. **The 2026-08 snapshot contained a hard error, not just staleness.** `gpt-5.4-mini` — the
   recommended fast-lane model — had already retired on 2026-08-31, and `gpt-5.5` retires 2026-10-14.
   Audit *retirement* status, not only "is a newer model out".
3. **Context-window claims age badly in both directions.** Gemini went 1M → 2M (3.5 Pro) while
   DeepSeek's V4 family was understated at 128K/64K against an actual 1M. Re-verify numbers, not
   just names.
4. **Vendor default changes are part of the surface.** Claude Code's `default` moved from Sonnet 5
   to Opus 5.5 at v2.1.280; an adapter that only lists model names silently mis-states the default.
5. **Tool capabilities change alongside models.** Codex grew `/model` reasoning-effort selection and
   Sol/Luna picker entries (0.156.1 → 0.160.0); Gemini CLI shipped v0.62 with the new flash tiers.
   Audit features with models.
