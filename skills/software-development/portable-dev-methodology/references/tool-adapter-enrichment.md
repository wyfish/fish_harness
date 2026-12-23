# Tool Adapter Enrichment — Codex Case Study

Session: 2026-06-12
From: User request to "补强 Codex 适配器" → full 7-adapter enrichment pass

## Before/After

| Adapter | Before | After | Key Additions |
|---------|--------|-------|---------------|
| Codex | 44 lines, 1.3KB | 240→348 lines, 12KB | gpt-5.1→gpt-5.5, AGENTS.md auto-load, Hooks, Non-interactive, Subagents |
| Claude Code | 52 lines, 1.6KB | 346→359 lines, 16KB | opus 4.8/sonnet 4.6, xhigh effort, fable, Fast mode |
| Gemini | 37 lines, 1.1KB | 222→247 lines, 12KB | 1M context one-session, Pitfalls, flash-lite, cost rules |
| Kimi | 40 lines, 1.2KB | 211→259 lines, 8KB | k2→k2.6, Pitfalls (was missing!), Verification Chain |
| DeepSeek | 45 lines, 1.6KB | 195→231 lines, 12KB | chat/reasoner models, Pitfalls, API retry, cost rules |
| Cursor | 54 lines, 1.9KB | 192→220 lines, 8KB | Pitfalls, model switching, context windows, auto-verification |
| Copilot | 42 lines, 1.3KB | 168→205 lines, 8KB | Pitfalls, Claude 3.5 models, context windows, workspace index |

## Enrichment Template (9 sections per adapter)

1. How the tool loads methodology
2. Model selection × Lane table with CLI flags
3. Gate × Tool mapping (prompt templates for all 5 gates)
4. Tool's unique advantage exploited per gate
5. Verification after each gate
6. Recovery pattern
7. Output discipline
8. Tool-specific rules (8-10 rules)
9. Pitfalls & Gotchas (5-7 tool-specific traps)

## Model Research Protocol

When model names in adapters go stale:
(a) Check each tool's official docs/models page
(b) Compare against every adapter's model table
(c) Update ALL stale entries — not just the one the user mentioned
(d) Add new model tiers (effort levels, new model families)

Sources used:
- Codex: https://developers.openai.com/codex/models
- Claude Code: npm registry + docs.anthropic.com
- DeepSeek: https://api-docs.deepseek.com
- Kimi: https://platform.moonshot.cn
- Gemini: https://ai.google.dev/gemini-api/docs/models
