# Tool Adapter Model Audit — 2026-10-08

Per-adapter drift audit: what each of the 9 portable adapters claimed in the
2026-08-20 snapshot versus what is actually current on 2026-10-08, and the action
taken. Companion census: `latest-model-research.md`. Previous audits:
`tool-adapter-model-audit-2026-08.md`, `tool-adapter-model-audit-2026-06.md`.

## Research Protocol

1. Check GitHub releases (API): `curl -sL https://api.github.com/repos/<org>/<repo>/releases?per_page=5`
2. Check official model pages (pricing table + model-id table)
3. Check CLI/tool CHANGELOG for model announcements and *retirement* dates
4. Cross-check at least two independent sources before writing a model name or price

## Drift Matrix (old → new)

| Adapter | 2026-08 snapshot said | 2026-10-08 reality | Action |
|---|---|---|---|
| claude-code | opus 5 / sonnet 5 / fable 5, "v2.1.237+", effort ≤ `xhigh` | opus 5.5 (default since v2.1.280) / sonnet 5.5 / fable 5.1 / haiku 5.5; effort ≤ `max`; v2.1.284+ | table + details + rule 10 rewritten |
| codex | fast=`gpt-5.4-mini`, lean/full/hotfix=`gpt-5.6`, "v0.149.0-alpha.3+" | GPT-6 Astra / GPT-6.1 Sol / GPT-6 Sol / GPT-6 Luna; v0.160.0; **gpt-5.4-mini retired 2026-08-31**, gpt-5.5 retires 2026-10-14 | table + details + deprecation note + session/rule examples |
| deepseek | v4-pro(0813)/v4-flash(0731); pro=128K, flash=64K | official ids `deepseek-flash` (V4.1-Flash, 2026-09-10) + `deepseek-v4-pro` (0813); family = **1M context**; `deepseek-v4-flash` retired/aliased | table + "key constraint" + pitfalls 2/6 + rules 5/8 |
| kimi | k2.6 / k2.7-code / k3; "k2.6 ~128K" | k3 unchanged (correct); k2.6 = **262K** | context numbers fixed; session examples → k3; rule 2 → k3 |
| gemini | gemini-3-pro-preview / 3.1-flash; "1M+ context" | gemini-3.5-pro (**2M**, Deep Think) / 3.8-flash / 3.5-flash-lite; CLI v0.62 | headline + table + note + 6 commands + fallback + pitfall 5 |
| cursor | Haiku / Sonnet 5 / Opus 5 / GPT-5.6 / Gemini 3.1 | Opus 5.5 / Sonnet 5.5 / GPT-6 Sol / Gemini 3.8 Flash / Grok 4.7 / Kimi K3 | table + pitfall 6 |
| copilot | GPT-5.x-mini / Sonnet 5 / Opus 5 / GPT-5.x | Opus 5.5 / Sonnet 5.5 / GPT-6 Astra / GPT-6 Sol / GPT-6 Luna / Haiku 5.5 | table + notes + pitfall 6 + fallback |
| wechat-devtools | claude-sonnet-5 / gpt-5.6 / claude-opus-5; "DeepSeek 64K", "Kimi 128K" | 5.5/5.1 generation; DeepSeek 1M, Kimi 262K/1M | lane table + context-limit table |
| xcode-android-studio | claude-sonnet-5 / gpt-5.6 / claude-opus-5 | 5.5/5.1 generation | lane table |

## Verification Notes

- **Retirement is the highest-severity drift class.** A stale name that still exists merely wastes
  money; a retired name makes the adapter instruct users to run a command that fails. Always pull
  the deprecation section of the vendor's model page.
- **Multi-model proxies (Cursor, Copilot) are directional.** Their rosters move with each host
  platform release; record the roster date and keep the "names are directional" caveat.
- **Take model ids from the vendor's own model table, never from aggregators.** The first 2026-10
  pass wrote the DeepSeek flash id as `deepseek-v4.1-flash` (an aggregator catalogue name); the
  official Models & Pricing page exposes `deepseek-flash`. A user correction plus the official
  page fixed it. Aggregator metadata is usable for discovery (what exists) but not for ids,
  prices, or retirement status — those come from the vendor page.
- **Version numbers matter as much as model names.** Claude Code v2.1.280 changed the *default*
  model; Codex v0.156.1 added the Sol/Luna picker entries. Adapter version floors were updated.

## Cadence

Re-audit monthly. The 2026-06 → 2026-08 → 2026-10 windows each produced a cross-vendor major bump;
a quarterly cadence guarantees shipping stale (and, as of 2026-08, partly retired) model tables.
