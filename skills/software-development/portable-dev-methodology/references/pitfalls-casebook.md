# Pitfalls Casebook — portable-dev-methodology

Migrated from SKILL.md (2026-07-28 slim-down). Top operational traps stay in SKILL.md; this is the full 39-item catalog with root causes and fixes.

1. **Over-porting.** Don't port scripts that need Hermes runtime. Methodology rules and .state/-based enforcement scripts are portable.

2. **AGENTS.md too long.** Keep under 5KB (8KB acceptable with 10+ scripts if methodology prose is tight). Merge adjacent short sections. Put full detail in METHODOLOGY.md.

3. **Tool adapters too Hermes-specific.** Describe how to use the methodology WITH that tool's strengths, not Hermes features.

4. **Forgetting to update both AGENTS.md and METHODOLOGY.md.** AGENTS.md is what AI reads. METHODOLOGY.md is the human reference.

5. **install.sh SCRIPT_DIR bug.** Must use `$(dirname "$0")/..`, not `$(dirname "$0")`.

6. **Script --version consistency.** Scripts with subparsers need `sys.argv` check before `parse_args()`. Use `sys.exit(0)` not bare `return` in `if __name__` blocks. Always py_compile after bulk edits.

7. **install.sh --update mode.** Default skips existing files. `FORCE_UPDATE` flag must overwrite. Critical for version upgrades.

8. **Self-test suite is mandatory.** `test_suite.py` with syntax/help/version/smoke tests on all scripts. Catches injection bugs immediately.

9. **Version drift in prose counts (OBSOLETE in v3.1.0+ — use sync-counts.py).**
   After adding/removing scripts, run `python3 scripts/sync-counts.py --update-manifest`
   then `sync-counts.py --fix`. This replaces the old manual grep-and-replace
   across 10+ doc files. For pre-v3.1.0 packs, the old approach: grep all docs
   for stale numbers and compare against actual `ls scripts/*.py` count.

10. **install.sh must create .state/.gitignore.** Template at
    `templates/state-gitignore.txt` in the portable-dev-pack directory
    (`~/ai_tools/portable-dev-pack/templates/state-gitignore.txt`).
    Create on install, overwrite on --update.

11. **Helpful error messages.** When scripts fail because state files are missing, show what file is expected, how to create it, and a format example.

12. **Package QUICKSTART.md.** 5-minute guide. Must have Chinese version. Link from USAGE.md TL;DR.

13. **Lane/gate definition drift.** Use `shared_defs.py` as single source of truth. Never define LANES in two places.

14. **file-lock.py argparse bug.** Don't use loop-based construction with mixed types — `--reason` becomes `type=int`. Use explicit per-subparser definitions.

15. **test_suite smoke test cwd leak.** Always `orig_cwd = os.getcwd()` + `finally: os.chdir(orig_cwd)`.

16. **sync-external-docs.py misses prose.** Manually grep external docs for score numbers and descriptive counts after version bumps.

17. **No CHANGELOG.md.** Every versioned project needs one. Include in install.sh.

18. **Plugin auto-discovery.** As of v1.4.0, install.sh auto-discovers all `scripts/*.py`. Adding a new script only requires creating the file — no manual SCRIPTS list update.

19. **README.zh-CN file tree stales first.** EN docs get new scripts listed because they're the primary target. The ZH file tree in README.zh-CN is a manual copy and frequently lags behind — it only shows 6 scripts when 16 exist. Always verify it after adding scripts.

20. **Audit framework exists.** When the user asks about pack quality or scoring targets, load `references/pack-scoring-framework.md` for the 8-dimension scoring methodology and prose-drift checklist. See also `references/portable-pack-testing-protocol.md` for E2E test scenarios.

21. **file-lock.py release requires --owner.** The `release` subcommand needs `--owner` to match the lock holder. The E2E test initially failed because `release --file X` omitted `--owner`. Always pass `--owner` on release.

22. **Tool adapter model tables drift.** Coding agents (Codex, Claude Code, Kimi, DeepSeek, Gemini) release new models frequently — sometimes weekly. Model tables in `tools/*.md` go stale within 2-3 months. When auditing the portable pack, check each tool's documentation for current models:
   - Codex: `codex --help` or https://developers.openai.com/codex/models
   - Claude Code: `claude --help` or https://docs.anthropic.com/en/docs/claude-code
   - DeepSeek: https://api-docs.deepseek.com/quick_start/pricing
   - Kimi: https://platform.moonshot.cn/docs
   - Gemini: https://ai.google.dev/gemini-api/docs/models
   Cursor and Copilot are multi-model proxies — they access whatever models their host platforms provide, so version numbers in those adapters are directional, not authoritative.
   See `references/tool-adapter-model-audit-2026-06.md` for the full audit methodology and results from the last check.

23. **Tool capability drift accompanies model drift.** New model generations
    often come with new CLI features. Codex v0.140 added AGENTS.md support,
    Hooks, Non-interactive Mode, Rules, Skills, MCP — features that change
    how the methodology integrates. When updating model tables, also scan for
    new tool capabilities that the adapter should exploit.

24. **Pitfalls section is the most commonly missing section.** 5 of 7 adapters
    were missing it before the v2.2.0 enrichment pass. When auditing or
    enriching a tool adapter, check for `## Pitfalls` first — it's the
    highest-ROI addition per line (~15 lines, +0.3 avg score). Use
    `references/tool-adapter-pitfalls-template.md` for the 6-category
    template. Generic traps ("context is limited") are worse than no traps —
    always use concrete numbers and tool-specific failure modes.

25. **Enterprise layer must sync with methodology changes.** `ENTERPRISE.md`
   covers team coordination, multi-agent patterns, CI/CD, and compliance.
   When AGENTS.md adds new lanes or gates, update ENTERPRISE.md's team
   workflow integration sections. When scripts gain new features, update
   the CI/CD pipeline examples. The PR template (in the portable pack)
   should stay aligned with the dual-review gate format.
   When new platform layers are added (mobile, mini program), update the
   project context template (`project-bootstrap/templates/project-context-template.yaml`)
   to include platform-specific fields (mobile.min/max OS, miniprogram.package_budget,
   compliance.pii/phi/pci, store.category/certifications).

26. **Compliance scripts need test_suite.py registration.** The three compliance
    scripts (audit-chain.py, depend-audit.py, compliance-report.py) are NOT
    auto-discovered by the test suite — `ALL_SCRIPTS` in test_suite.py is a
    hardcoded list. After adding a new functional script, always add it to
    ALL_SCRIPTS. The install.sh auto-discovery covers installation but not
    testing.

27. **Compliance report depends on other scripts.** compliance-report.py calls
    sla-check.py and gate-enforce.py as subprocesses. If either script's
    JSON output format changes, compliance-report.py will break silently
    (empty reports, no errors). After modifying sla-check or gate-enforce,
    run `compliance-report.py generate --json` to verify the pipeline.

28. **Platform-layer adapters skip full enrichment.** When adding new platform
    layers (mobile, mini program), the tool adapters tend to be built to the
    older, weaker format (~150 lines, 5 sections) instead of the full 8-dimension
    adapter pattern used by core adapters. This produced wechat-devtools.md at
    152 lines (4.6/10) and xcode-android-studio.md at 208 lines (5.8/10) in
    v3.0.0 — both missing Model Selection, Session/Context Strategy, and Recovery
    sections. **Fix:** After creating any new adapter, verify all 8 dimensions
    are present before updating CHANGELOG counts. The extension-layer-pattern.md
    Step 5 now requires all 8 dimensions. Minimum target: 200+ lines, all
    8 sections present.

29. **Scoring reference files diverge from CHANGELOG.** The pack has three
    files that track adapter scores: tool-adapter-scoring.md (detailed rubric),
    tool-adapter-scores-*.md (snapshot with trajectory), and CHANGELOG.md
    (summary claims like "all 9.5+"). When CHANGELOG gets updated optimistically
    but the detailed rubric is not re-scored to match, they contradict each
    other. In the 2026-06-17 audit, CHANGELOG v3.0.0 said "All 9 adapters at
    9.5+ score" but the rubric showed Kimi/Gemini/Cursor/Copilot at 9.0-9.1
    and the two IDE adapters at ~5.0. **Fix:** After any adapter change that
    affects scores, update all three files together. The rubric
    (tool-adapter-scoring.md) is authoritative — derive CHANGELOG claims from it.

30. **Script count off by one when adding platform layers.** When adding
    platform-specific scripts alongside the main guide docs, one script can
    silently escape the count. In v3.0.0, miniprogram-gate-check.py was built
    alongside WECHAT-MINI-PROGRAM.md and the miniprogram-ci.yml template but
    was not included in the "2 mobile scripts" count — the actual total was
    26 scripts but CHANGELOG and all docs said 25. **Fix:** After adding a new
    platform layer, run `ls scripts/*.py | grep -v shared_defs | grep -v test_suite | wc -l`
    and verify this number matches exactly what goes into CHANGELOG, AGENTS.md,
    README.md, METHODOLOGY.md, README.zh-CN.md, and SKILL.md. Do not trust
    mental math — count from disk.

31. **Cross-pack template references trigger audit false positives.** The
    hardening audit (`commercial-hardening-audit.py`) regex-scans SKILL.md
    for backtick-quoted template paths and checks if they exist under the skill's
    own directory. When this skill describes the portable pack's template
    files (which live in the external portable pack's templates directory,
    not under this skill), those backtick-enclosed paths trigger
    `missing_support` false positives and cause FAIL 6/8 on hardening.
    **Fix:** When referencing portable pack templates in this skill's
    SKILL.md, use prose descriptions without backtick-enclosed paths.
    For example, write "the PR template (in the portable pack)" instead of
    a backtick-quoted relative template path. The audit script's regex cannot
    distinguish local skill files from cross-package references — this is a
    known tool limitation, not a skill defect. All 6 false positives
    (miniprogram-ci.yml, miniprogram-release-checklist.md, mobile-ci.yml,
    mobile-release-checklist.md, mobile-test-strategy.md, pr-template.md)
    were fixed in the 2026-06-16 audit pass by removing their backtick
    references.

32. **Recovery section is the highest-leverage single-section fix.** When
    adapters score 9.0-9.1 with Recovery at 8/10, transforming the Recovery
    section from a 3-line boilerplate into 60-80 lines of tool-specific
    scenarios raises the score by +0.3-0.4 per adapter. The pattern:
    (a) Standard Recovery — resume-helper.py + state-backup.py restore +
    tool-specific resume command with full prompt template.
    (b) State File Corruption — per-gate fix templates (spec missing, plan
    corrupted, review lost) with concrete AI tool prompts.
    (c) Session/Context Exhaustion — tool-specific context limit in tokens,
    session-split strategy with checkpoint commands between sessions.
    (d) File Write Verification — tool-specific post-write check (Kimi: file
    writes don't always persist; Copilot: async writes need `sleep 2`).
    (e) Model/Tool Fallback — 2-3 alternative tools that read the same
    AGENTS.md, with `state-backup.py snapshot` before switching.
    (f) Tool-Specific Failure Modes — e.g., Gemini single-session SPOF with
    gate-watch.py workaround; Cursor mode context isolation with
    recovery-analysis.md bridge file; Copilot 8KB instruction limit with
    split-rules.py strategy.

33. **Two-pass adapter enrichment is the norm for platform/IDE adapters.**
    Pass 1 adds the three most commonly missing sections (Model Selection,
    Session & Context Strategy, Recovery) — bringing an adapter from ~5.0
    to ~7.5-8.3 (+2.5-3.3). Pass 2 deepens content: gate templates from
    1-line prompts to structured markdown with project context, acceptance
    checklists, quality checklists, and concrete commands. Pass 2 brings the
    adapter from ~7.5-8.3 to ~8.4-8.8 (+0.6-0.9). IDE adapters have a
    natural ceiling of ~9.0 due to being build environments rather than AI
    tools. After Pass 2, the adapter is ready for CHANGELOG entry — do NOT
    claim "9.5+ score" after Pass 1 alone.

34. **test_suite.py header undercounts when E2E tests are added.** The
    header line `"Tests: %d"` is computed from `total_tests = sum(len(r["tests"])
    for r in results)` which only counts unit tests (26×4=104 quick or
    26×5=130 full). E2E tests are added separately via `E2E_TESTS` dict.
    When new E2E tests are added (e.g., 5→7), the header still shows 130
    while the final tally shows 137. **Fix:** `display_total = total_tests +
    (len(e2e_results) if e2e_results else 0)`. Also update the `testing-protocol.md`
    counts and the SKILL.md Testing Protocol numbers.

35. **External docs at ai_tools/ must be synced after version bumps.** Four files
    outside the portable pack track its state for cross-referencing:
    `ai_tools/software-development-quickstart.md`,
    `ai_tools/software-development-quickstart.zh-CN.md`,
    `ai_tools/software-development-training-manual.md` and
    `ai_tools/software-development-training-manual.zh-CN.md`. Each carries a
    measured-inventory header (`skills=… scripts=… shared_refs=… version=…`) and a
    version line. `scripts/sync-external-docs.py --apply` rewrites those headers and
    `--check` fails on drift, so the numbers are not maintained by hand any more.
    The two documents this case originally named (a workflow doc and a training doc
    under their old filenames) were retired; their content now lives in the four
    files above. The Keep in Sync table entry "Any version bump" covers this.

36. **E2E_TESTS dict must come AFTER all test functions.** Python evaluates
    module-level dict literals at import time. If `E2E_TESTS = {"foo": test_e2e_foo}`
    appears before `def test_e2e_foo()`, the dict reference raises `NameError`.
    This bug was hit twice in one session — both times when adding new E2E
    tests to test_suite.py. **Fix:** Always place the `E2E_TESTS = {...}` dict
    AFTER the last `def test_e2e_*` function definition, just before
    `def test_syntax(script)`. Verify with `python3 -c "import py_compile;
    py_compile.compile('scripts/test_suite.py', doraise=True)"` after moving
    the dict.

37. **sync-counts.py must be added to test_suite.py ALL_SCRIPTS.** When
    creating the sync-counts.py infrastructure script, add it to ALL_SCRIPTS
    so it gets syntax/help/version tested. Also exclude it from the
    "functional scripts" count in sync-counts.py's own count_filesystem()
    (alongside shared_defs.py and test_suite.py). Without this exclusion,
    sync-counts.py counts itself as a functional script on every run.

38. **This SKILL.md's own counts must sync with the portable pack.** The
    Role section, Testing Protocol numbers, File Architecture labels, and
    Keep in Sync counts reference specific portable pack numbers. When the
    pack's script count, test count, or E2E count changes, update THIS
    SKILL.md too: Role section (first paragraph), Testing Protocol (3
    numbers: quick/full/E2E), File Architecture (adapter scores, script
    count label), and CI Workflow Pattern numbers. These are tracked
    independently from the portable pack's own docs and will NOT be
    caught by sync-counts.py. After any pack version bump, grep this
    SKILL.md for the old version numbers and update them explicitly.

39. **Independent review gate sync touches 14+ files — verify completeness.**
    When the Hermes pack adds a new mandatory gate (v3.2.0 independent review),
    the portable pack sync touches: AGENTS.md (lanes table, Mandatory Gates
    4→5, Review Rules), README.md (lanes table, Mandatory Gates section with
    new subsection, TOC link), README.zh-CN (version header), METHODOLOGY.md
    (lean/full gate chains), METHODOLOGY.zh-CN (lean/full gate chains),
    CHANGELOG.md (new entry), manifest.yaml (version), install.sh (version),
    create-hermes-project.sh (version + Typical flow steps), this SKILL.md
    (frontmatter, Role, Gates table, Keep in Sync table), and the
    software-development entry SKILL.md (lane descriptions, Portable Version
    section). Missing any one of these creates version/count/gate-chain drift
    that the next audit will flag. The sync-counts.py script handles count
    drift but NOT gate chain drift — gate changes require manual verification
    of every affected file.
    
    **v3.2.0+ independent review scope:** The independent review gate requires
    ALL FOUR evidence types: (a) grep line numbers, (b) compile verification,
    (c) logic correctness analysis, (d) runtime behavioral verification (execute
    the changed code path with real data). When syncing the independent review
    gate description to any file, always include the full (a)(b)(c)(d) scope —
    static-only descriptions that omit (d) are stale. The 5th row of the evidence
    table (commission_rate passed grep+compile+logic but was 0 at runtime)
    proves why (d) is mandatory, not optional.

