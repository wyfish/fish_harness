# Infrastructure Patterns — portable-dev-methodology

Migrated from SKILL.md Core Concepts (2026-07-28). Versioned infrastructure evolution of the portable pack.

### Shared Definitions (v1.3.0+)

Create `shared_defs.py` as single source of truth. Eliminates ~80 lines of
duplicated lane/gate definitions. Also provides common utilities:
read_json, read_yaml, git_diff, detect_route, print_version, add_version_arg,
load_config, log_event, retry, health_check, check_deprecated, load_manifest.

### Unified CLI (v2.0.0+)

Create `portable` script that wraps all tools under one entry point:
`portable lane fast`, `portable gate --route lean`, `portable test --quick`.
Uses `os.execv` with prefix args for commands that need `--lane`/`--check`.
Declare commands as `(script, description, [prefix_args])` tuples.

### Plugin Manifest (v2.0.0+)

Create `plugins.json` declaring all scripts with roles and categories.
Enables programmatic discovery and deprecation tracking via
`shared_defs.load_manifest()` and `shared_defs.check_deprecated()`.

### CI Workflow Pattern (v2.1.0+)

Create `.github/workflows/ci.yml` with three layers:

1. **Self-test (quick)**: `python3 scripts/test_suite.py --quick` — syntax +
   help + version for all 27 scripts (108 tests). Under 30 seconds.
2. **E2E gate scenarios**: lane-contract (PASS/BLOCKED per lane), file-lock
   (acquire/release/duplicate cycle), preflight (CLEAR on empty), gate-enforce
   (non-zero exit on missing gates).
3. **Documentation consistency check**: count actual functional scripts, grep
   AGENTS.md/README.md/METHODOLOGY.md for the same count. Fails CI on mismatch
   — catches prose-count drift before merge.

Trigger on push/PR to `scripts/**`, `*.md`, `templates/**`, `tools/**`,
`plugins.json`. All steps use Python stdlib only — no pip install needed.

### Modular Split Pattern (v2.0.0+)

When a script exceeds 200 lines with clear module boundaries, split it:
- `state_scanner.py` — reads .state/ directory, returns structured status
- `gate_resolver.py` — gate chain logic + action mapping
- `resume-helper.py` — thin CLI wrapper composing the two

Each module is independently testable and reusable by other scripts.

### Anti-Fabrication Enforcement (v3.1.0+)

The gate enforcer now validates that claimed test results are backed by real
execution artifacts. `shared_defs.verify_test_evidence()` checks:

1. **Test artifacts exist** — test-results.xml, coverage.json, junit.xml, etc. (7 formats)
2. **Artifacts are fresh** — newest artifact must be newer than latest task completion claim

If a task JSON claims `status: complete` or `tests_pass: true` but artifacts are missing
or stale, `gate-enforce.py` returns a BLOCKED verdict. This prevents the model from
fabricating test results — a real failure mode observed in production.

### Workflow Bypass Detection (v3.1.0+)

`workflow-watchdog.py` is a cron-ready audit script that detects code changes
committed without corresponding `.state/` workflow artifacts. If code was committed
but no `.state/spec.md`, `.state/tasks/`, or `.state/reviews/` exist, the watchdog
signals a bypass — proving the entry controller was never loaded.

The watchdog is deployed as a Hermes cron job (every 30 minutes, no_agent=true).
It's the third layer of the three-layer enforcement system:
L1 (memory mandate) → L2 (gate-enforce anti-fabrication) → L3 (watchdog bypass detection).

### Prose Count Sync Pattern (v3.1.0+)

Prose count drift (docs saying "25 scripts" when there are 26) was the #1 recurring
quality defect. Root cause: counts scattered across ~10 files with no single source
of truth. Fix: two new files eliminate the problem at the infrastructure level.

**manifest.yaml** — canonical count source at pack root. Contains: version,
functional_scripts, tested_scripts, tool_adapters, templates, docs, tests
(quick/smoke/e2e/total), adapter scores with categories (ai-tool vs platform).

**sync-counts.py** — scans filesystem, compares against manifest and all prose docs,
reports/fixes drift. Three modes:
- `sync-counts.py` — report drift (exit 0 if clean, non-zero if drift found)
- `sync-counts.py --fix` — fix all known count patterns in doc files
- `sync-counts.py --update-manifest` — rebuild manifest from filesystem

CI integration: add `python3 scripts/sync-counts.py` as a CI step. Non-zero exit
on drift. Catches the exact failure mode that caused the v3.0.0→v3.0.1 correction.

After adding a new script: (1) add to test_suite.py ALL_SCRIPTS, (2) run
`sync-counts.py --update-manifest`, (3) run `sync-counts.py --fix`.

### Install Migration Pattern (v3.1.0+)

install.sh gained `--migrate` and `--split` flags to solve two operational pain points:

**--migrate**: Upgrades from v2.x/v3.0.x without overwriting project customizations.
1. Backs up `.state/` to `.state.backup.YYYYMMDD-HHMMSS`
2. Updates all pack files (AGENTS.md, scripts, templates, manifest.yaml)
3. Restores project-specific files: context.yaml, reviews/, tasks/, locks/, custom templates
4. Preserves backup for manual verification

**--split**: Auto-runs split-rules.py after install to generate Copilot-compatible
slim AGENTS.md. Target: <8KB for Copilot's instruction limit. Warns if output
exceeds 8192 bytes.
