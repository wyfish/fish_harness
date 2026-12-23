# Tool Adapter Scoring Framework

Two separate rubrics: one for AI coding tools (8 dimensions, weighted),
one for platform/IDE adapters (6 dimensions, weighted).

## AI Tool Adapter Rubric (8 dimensions, weighted out of 20)

For: Claude Code, Codex, DeepSeek, Kimi, Gemini, Cursor, Copilot

| # | Dimension | Weight | What It Measures |
|---|-----------|:------:|------------------|
| 1 | **Gate Coverage** | ×2 | All 5 gates with concrete prompt templates. Bonus: interactive + CI variants. |
| 2 | **Recovery** | ×2 | Interrupt/resume patterns. resume-helper + tool-specific commands + multiple failure scenarios (state corruption, context exhaustion, region fallback, async write loss). |
| 3 | **Tool Feature Utilization** | ×1 | Unique capabilities exploited (hooks, print mode, worktree, MCP, large context, multimodality). |
| 4 | **Model Selection** | ×1 | Lane×Model table with versioned names, CLI flags, cost/speed tradeoffs. |
| 5 | **Session/Context Strategy** | ×1 | Quantified context limits, session-splitting thresholds, monitoring techniques. |
| 6 | **Verification Integration** | ×1 | Gate scripts wired into workflow with explicit commands. Bonus: operator-owned CI or hook wiring (the pack ships no hook). |
| 7 | **Pitfall Coverage** | ×1 | 5-7 concrete, quantified tool-specific traps. 6-category template. |
| 8 | **Rule Quality** | ×1 | 7-10 actionable tool-specific rules. Lane/model choice, gate workflows, anti-patterns. |

**Total possible: 100** (10 dimensions × 10 points). Final score = total / 10.

### Rationale for Weights

Recovery and Gate Coverage are weighted ×2 because they are the dimensions where
tool-specific differences matter most to developer productivity. A developer who
loses a session needs concrete recovery steps specific to their tool — generic
"run resume-helper.py" is worthless. Gate prompt templates must be copy-paste
ready with tool-specific flags and context injection patterns.

## Platform / IDE Adapter Rubric (6 dimensions, weighted out of 12)

For: Xcode/Android Studio, WeChat DevTools

These are NOT AI coding tools. They don't make model choices, don't have
context limits, and don't have CLI hooks. Scoring them on Model Selection or
Tool Feature Utilization produces misleadingly low scores for adapters that
are actually high-quality.

| # | Dimension | Weight | What It Measures |
|---|-----------|:------:|------------------|
| 1 | **Verification Integration** | ×2 | Gate scripts integration: explicit commands, build pipeline hooks (Fastlane, CI), platform-specific verification (APK/IPA signing, package size, WeChat upload). |
| 2 | **Pitfall Coverage** | ×2 | Platform-specific traps with concrete, quantified detail. Xcode: DerivedData, provisioning, SPM cache. Android: Gradle sync, R8 mapping, emulator cold boot. WeChat: 2MB limit, simulator vs device, DevTools cache. |
| 3 | **Gate Coverage** | ×2 | Gate×Platform mapping with copy-paste prompt templates for paired AI tools (Claude Code, Cursor, Copilot). |
| 4 | **Build/Deploy Pipeline** | ×1 | How pack scripts integrate into the platform's build and release pipeline. Fastlane lanes, xcodebuild, miniprogram-ci. |
| 5 | **Recovery** | ×1 | Platform-specific recovery: DerivedData corruption, Gradle cache, provisioning expiry, keystore loss, DevTools cache. |
| 6 | **Rule Quality** | ×1 | 7-10 actionable rules: when to run gate-check, build-verify frequency, physical device testing requirements, signing/keystore hygiene. |

**Total possible: 90** (9 dimensions × 10 points). Final score = total / 9.

### Rationale for Platform Rubric

The 3 core dimensions for platform adapters are Verification (can the developer
run gate scripts from their IDE terminal?), Pitfalls (what traps will the
platform throw at them?), and Gate Coverage (what do they tell their paired AI
tool at each gate?). Model Selection and Session Strategy are N/A — the IDE
doesn't pick models or manage context.

## Scoring Quick Reference

| Score | Meaning |
|:-----:|--------|
| 10 | Exemplary — covers the dimension completely with platform/tool-specific detail |
| 9 | Strong — minor gap (e.g., one missing edge case) |
| 8 | Good — covers the dimension but missing depth |
| 7 | Adequate — covers basics but no tool-specific differentiation |
| 5-6 | Weak — present but shallow |
| 0-4 | Missing or nearly so |

## Adapter Scores (2026-06-17, post v3.1.0 enrichment)

### AI Tool Adapters (8-dim weighted rubric, score out of 10)

| Adapter | Gate×2 | Recv×2 | Feature×1 | Model×1 | Session×1 | Verify×1 | Pitfall×1 | Rules×1 | **Wtd Total** | **/10** |
|---------|:------:|:------:|:---------:|:-------:|:---------:|:--------:|:---------:|:-------:|:-------------:|:-------:|
| Claude Code | 20 | 20 | 10 | 10 | 10 | 10 | 9 | 10 | **99** | **9.9** |
| Codex | 20 | 18 | 10 | 10 | 9 | 10 | 9 | 10 | **96** | **9.6** |
| DeepSeek | 20 | 18 | 9 | 10 | 10 | 10 | 9 | 9 | **95** | **9.5** |
| Kimi | 20 | 20 | 9 | 10 | 9 | 9 | 9 | 9 | **95** | **9.5** |
| Gemini | 18 | 20 | 10 | 9 | 10 | 9 | 9 | 9 | **94** | **9.4** |
| Cursor | 20 | 20 | 10 | 9 | 9 | 9 | 9 | 9 | **95** | **9.5** |
| Copilot | 20 | 20 | 9 | 9 | 9 | 9 | 9 | 9 | **94** | **9.4** |

Weighted scoring raises Kimi and Cursor to 9.5 (their Recovery sections are
now excellent). Copilot and Gemini at 9.4 due to inherent platform limits
(8KB instruction cap, no hooks).

### Platform / IDE Adapters (6-dim weighted rubric, score out of 10)

| Adapter | Verify×2 | Pitfall×2 | Gate×2 | Build×1 | Recv×1 | Rules×1 | **Wtd Total** | **/10** |
|---------|:--------:|:---------:|:------:|:-------:|:------:|:-------:|:-------------:|:-------:|
| Xcode/AS | 18 | 18 | 18 | 9 | 9 | 9 | **81** | **9.0** |
| WeChat DT | 16 | 16 | 18 | 9 | 8 | 9 | **76** | **8.4** |

Platform rubric more accurately reflects the adapters' real quality. Xcode/AS
(9.0) has excellent pitfalls, solid gate templates, and Fastlane integration.
WeChat DT (8.4) has strong gate+framework tables but thinner verification and
recovery. Neither is penalized for "missing" Model Selection that doesn't apply.
