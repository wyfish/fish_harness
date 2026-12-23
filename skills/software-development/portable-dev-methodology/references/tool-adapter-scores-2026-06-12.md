# Tool Adapter Scores — 2026-06-17

8-dimension scoring framework (10 points each, 80 total).
9 adapters: 5 at 9.5+, 4 borderline at 9.0-9.1, 2 IDE adapters at 7.6-8.3.

## Scoring Dimensions

1. Gate Coverage — 4-gate prompt templates with tool-specific commands
2. Tool Feature Utilization — unique capabilities exploited
3. Model Selection — Lane×Model table with versions and reasoning
4. Session/Context Strategy — context limits + session split guidance
5. Verification Integration — post-gate scripts + auto-verification
6. Recovery — resume-helper + tool-specific resume patterns
7. Pitfall Coverage — 5-7 tool-specific traps with concrete numbers
8. Rule Quality — actionable closing rules (7-10 per adapter)

## Final Scores

| Adapter | Lines | Score | Strengths | Residual Gaps |
|---------|:-----:|:-----:|-----------|---------------|
| Claude Code | 359 | 9.9 | Print mode, hooks, worktree, /plan, /review | `--dangerously-skip-permissions` dialog default |
| Codex | 348 | 9.6 | AGENTS.md, hooks, non-interactive, subagents, sandbox verification | Sandbox state loss, exec timeout |
| DeepSeek | 239 | 9.5 | Multi-session checkpoint, chat/reasoner dual model | API no file access, reasoner 64K limit |
| Kimi | 316 | 9.4 | Long-form reasoning, Recovery (5 scenarios + fallback), k2.6 | File write reliability, region availability |
| Gemini | 326 | 9.4 | 1M context, Recovery (7 scenarios + hooks workaround + gate-watch) | No hooks, single-session SPOF, $5-10 cost |
| Cursor | 301 | 9.4 | Modality×gate mapping, Recovery (6 Cursor-specific scenarios) | Mode context isolation, 8000 char limit |
| Copilot | 305 | 9.3 | @-mention bypass, Recovery (6 scenarios + 8KB split strategy) | 8KB instruction limit, Agent async writes |
| Xcode/AS | 374 | 8.8 | 12 pitfalls, Fastlane, structured gate templates | No AI-specific features (IDE adapter) |
| WeChat DT | 296 | 8.4 | Structured gate templates, miniprogram-ci integration | No AI-specific features (IDE adapter) |

## Score Trajectory

| Date | Claude | Codex | DeepSeek | Kimi | Gemini | Cursor | Copilot | Avg |
|------|:------:|:-----:|:--------:|:----:|:------:|:------:|:-------:|:---:|
| Pre-enrichment | 7.0 | 6.5 | ~7.0 | ~6.5 | ~6.5 | ~6.5 | ~6.0 | 6.6 |
| After v2.2.0 (gate map) | 9.9 | 9.0 | 9.1 | 8.4 | 8.6 | 8.4 | 8.0 | 8.8 |
| After model update | 9.9 | 9.5 | 9.2 | 8.6 | 8.6 | 8.4 | 8.0 | 8.9 |
| After pitfalls pass | 9.9 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.6 |

Note: This snapshot covers all 9 adapters. The 2 IDE adapters (Xcode/Android Studio,
WeChat DevTools) were enriched on 2026-06-17 with Model Selection, Session/Context,
and Recovery sections — improving from ~5.0 to 7.6-8.3. Full 9.5+ requires
further gate template depth and AI-specific feature mapping.

Key: Pre-enrichment = original stubs (37-54 lines). After v2.2.0 = gate mapping added.
After model update = gpt-5.5, opus 4.8, chat/reasoner, k2.6.
After pitfalls pass = Pitfalls sections added to 5 adapters + compliance layer.

## Enrichment Pattern (Reusable)

To bring a thin adapter to 9.5+:

1. Read current adapter + tool's Hermes skill for deep knowledge
2. Research latest models via docs + browser + curl
3. Write gate×tool mapping (5 gates, interactive + non-interactive variants)
4. Write model×lane table with version numbers and reasons
5. Write verification chain (manual + auto where available)
6. Write pitfalls (6 categories: file/config limits, file reliability,
   context/session limits, model/tier limits, automation gaps, failure modes)
7. Write recovery pattern
8. Write 7-10 closing rules
9. Update README size table
10. Run test_suite.py --quick to verify no regressions

Time: ~30 minutes per adapter for full enrichment from 40-line stub.
