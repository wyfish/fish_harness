# create-hermes-project.sh — v2.1.0 Improvements

Six improvements applied 2026-05-11 during a profile debugging session.

## #1: Python Parser Deduplication
- Extracted 160-line inline `profile_parser_python_source()` to standalone `profile_parser.py`
- Script dropped from 1006 → 883 lines (-12%)
- `write_remove_launcher()` now `cp`s the standalone file instead of generating via heredoc
- Single source of truth; one edit fixes all consumers

## #2: Transactional Rollback
- `set_profile_ownership_metadata()` saves a `mktemp` backup of profile config before mutations
- `trap rollback_cleanup EXIT` restores backup if function exits before `_rollback_done=1`
- Uses `${_rollback_done:-0}` / `${_rollback_config_backup:-}` to survive `set -u` after local scope exit
- No rollback for `.env` file — env is append-only on key sync, so partial writes are harmless

## #3: Version Metadata
- `SCRIPT_VERSION="2.1.0"` added to profile config as `project.script_version`
- Enables future migration scripts: `if grep -q "script_version: 2\\.1\\.0" config.yaml; then migrate…`
- `verify_profile_ownership()` not extended to check version (version is informational, not gate-critical)

## #4: Token Budget — Shared References
- Created `workflow-shared-references/SKILL.md` as canonical entry for all shared refs
- Patched 14 skills to replace verbose "## Canon Source" blocks with compact references
- `#### use file format: "## Canon Source\n\nAll shared canon defined in workflow-shared-references/SKILL.md.\nThis skill depends on: references/foo.md, references/bar.md.\nDo not redefine shared fields here."`
- ~1479 chars saved across the pack (~400 tokens per full session)

## #5: Smoke Test
- `test-smoke.sh` at `~/ai/create-hermes-project/test-smoke.sh`
- 9 test scenarios, 19 assertions
- Covers: dry-run, profile creation, generated files, metadata, providers, .env, paths, parser syntax
- Auto-cleanup via EXIT trap; uses unique `RUN_ID` to avoid collision
- Run: `bash ~/ai/create-hermes-project/test-smoke.sh`

## #6: Portable Paths
- `write_readme()`: uses `$SCRIPT_DIR` in examples instead of hardcoded `~/ai/`
- `print_plan()`: uses `$CREATE_SCRIPT` (computed as `$SCRIPT_DIR/$OWNER_SCRIPT_NAME`)
- Generated README now includes Usage + Setup sections with practical examples
- Script self-identifies via `SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"`

## Key Files (post-improvements)
```
~/ai/create-hermes-project/
├── create-hermes-project.sh  883 lines (was 1006)
├── profile_parser.py          standalone Python parser (was inline)
└── test-smoke.sh              smoke test (new)
```