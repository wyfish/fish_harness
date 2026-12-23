# Extension Layer Pattern — Adding Platform Support to Portable Pack

When adding a new platform/ecosystem (mobile, mini program, game engine, etc.)
to the portable-dev-pack, follow this 8-step pattern. Established during the
mobile (MOBILE.md) and WeChat mini program (WECHAT-MINI-PROGRAM.md) additions.

## Step-by-Step

### 1. Main Guide Document (`PLATFORM.md`, ~400-500 lines)

Create a comprehensive guide covering:

```
- Lane classification for the platform's unique risk profile
  (e.g., mobile: device test requirements; mini program: 2MB package limit)
- Gate extensions: platform-specific spec fields
  (e.g., mobile: min OS version, dark mode, accessibility, offline)
- Framework-specific patterns if multiple frameworks exist
  (e.g., mobile: SwiftUI/Compose/Flutter/RN; mini program: Native/Taro/uni-app/WePY)
- Testing strategy by framework with exact CLI commands
- CI/CD templates with GitHub Actions YAML
- Release gates: platform-specific review checklist
- Platform pitfalls: 10-15 concrete traps with prevention
- Dependency audit integration (extend depend-audit.py ECOSYSTEM_MAP if needed)
- Tool adapter notes (which AI tools work, how IDE integrates)
- Pack script integration: how the 25 scripts serve this platform
- Quick start: 5-step getting-started for platform teams
```

### 2. CI/CD Template (`templates/<platform>-ci.yml`, ~150 lines)

GitHub Actions workflows covering all framework variants:

```yaml
# Multiple workflow documents separated by --- (YAML linter will complain — ignore)
# Cover: native build, each framework build, cloud/deploy if applicable
# Include: methodology gate checks (gate-enforce.py, review-freshness.py)
```

### 3. Release Checklist (`templates/<platform>-release-checklist.md`, ~100 lines)

Pre-submission/review gate covering:

```
- Build verification (signing, size, version)
- Content readiness (no placeholder, all links work)
- Platform-specific compliance (permissions, privacy, certifications)
- Functional testing (devices, OS versions, screen sizes)
- Performance (startup time, memory, network conditions)
- Methodology status (all gates passed, audit chain intact)
- Sign-off table
```

### 4. Test Strategy Template (`templates/<platform>-test-strategy.md`, ~100 lines)

```
- Test pyramid breakdown per framework
- Unit/integration/UI/E2E/accessibility/performance layers
- Framework names, coverage targets, CI runner requirements
- Manual test checklist for things that cannot be automated
```

### 5. Tool Adapter (`tools/<platform-ide>.md`, ~200-300 lines)

Follow the standard **8-dimension** adapter format used by the 7 core adapters.
Do NOT ship a thin adapter with only gate mapping + pitfalls + rules — that
produces 4.6-5.8/10 scores (see pitfall #28 in SKILL.md).

All 8 dimensions must be present:

```markdown
## How the Pack Integrates — where .state/ lives, terminal access
## Framework Support (if multi-framework) — build/CLI/test table
## Model Selection — Lane × Model table with versioned model names and reasoning
## Gate × IDE Mapping — spec/plan/implement/review/verify/release with concrete prompt templates
## Session & Context Strategy — quantified context limits per AI tool, session-split patterns
## Platform-Specific Review Checklists
## CI/CD Integration Commands
## Pitfalls & Gotchas — 5-12 IDE/platform-specific traps with concrete examples
## Recovery — resume-helper.py + platform-specific recovery procedures (5-6 scenarios)
## Output Discipline — structured status block template
## Rules — 7-10 actionable platform-specific rules
```

Key differences from core adapters:
- IDE adapters (Xcode/Android Studio, WeChat DevTools) are NOT AI coding tools.
  Their Model Selection section should focus on which AI tool to pair with the IDE
  per lane (Lane × AI Tool × Model), not direct model selection.
- Their Tool Feature Utilization score will be capped at ~8 because they don't
  have AI-native features (hooks, print mode, MCP). That's expected — compensate
  with deeper Verification Integration, Pitfall Coverage, and Recovery sections.
- Minimum line target: 200-300 lines. Below 200 means missing dimensions.

### 6. Update AGENTS.md

Add a new `## Platform Name Development` section after existing platform sections:

```markdown
## Platform Name Development

For <platform> teams, see `PLATFORM.md`. Covers:
- <key point 1>
- <key point 2>
...

Platform CI/CD: `templates/<platform>-ci.yml`
Release checklist: `templates/<platform>-release-checklist.md`
IDE adapter: `tools/<platform-ide>.md`
```

### 7. Update test_suite.py

Register any new scripts:

```python
ALL_SCRIPTS = [
    ...
    "<new-script>.py",
]

# Add smoke test args:
args_map = {
    ...
    "<new-script>.py": ["<arg1>", "<arg2>"],
}
```

### 8. Update README.md / README.zh-CN.md

- Bump header counts (Scripts, Adapters, Templates, Tests)
- Add new entries to adapter table
- Update FAQ if script count changes

## Extension Scripts Pattern

If the platform needs custom scripts, follow the pack's established patterns:

```
- <platform>-gate-check.py    # Platform-specific gate validation (~200 lines)
- <platform>-build-verify.py  # Build artifact verification (~200 lines)
- <platform>-<utility>.py     # Other platform-specific utilities
```

All scripts must:
- Support `--version` (print "script-name.py v3.0.0 — Portable Dev Pack")
- Support `--help` (print __doc__)
- Support `--json` for CI integration
- Be pure Python stdlib (zero external dependencies)
- Exit 0 on success, exit 1 on validation failure
- Be registered in test_suite.py ALL_SCRIPTS and args_map

## Compliance Script Pattern

When adding compliance/audit capabilities:

```
audit-chain.py       — Tamper-evident log: record → verify → report
                        Uses SHA-256 hash chain, JSONL append-only
depend-audit.py      — Dependency scan: find dep files → extract → query OSV
                        Extend ECOSYSTEM_MAP for new package managers
compliance-report.py — Aggregate: git log + gate state + SLA + SoD + deps + chain
                        Output: text, JSON, or markdown
```

Key design decisions:
- audit-chain: GENESIS as initial prev_hash, record_hash = SHA-256(sorted JSON)
- depend-audit: 100ms rate limit between OSV API calls, timeout 10s per call
- compliance-report: calls other scripts as subprocesses, handles their failures gracefully

## Model Research Pattern

When updating tool adapter model tables:

1. Check GitHub releases for latest version: `curl -sL "https://api.github.com/repos/<owner>/<repo>/releases?per_page=5"`
2. Check docs site for model list: navigate to `/models` or `/pricing` page
3. For CLI tools, check npm registry: `npm info <package>`
4. Use browser_console to extract model names: `document.querySelector('article')?.innerText`
5. Verify with official recommendation text (e.g., "start with gpt-5.5")
6. Update model table with version numbers, CLI flags, and tier descriptions

Always include:
- Lane × Model mapping table
- Model details section (which model for what, cost considerations)
- Official recommendation quote if available
