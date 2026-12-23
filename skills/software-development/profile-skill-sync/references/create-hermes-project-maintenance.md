# create-hermes-project.sh — Improvement History & Maintenance Notes

## Architecture Overview
- Location: `~/ai/create-hermes-project/create-hermes-project.sh` (883 lines)
- Parser: `~/ai/create-hermes-project/profile_parser.py` (standalone)
- Smoke test: `~/ai/create-hermes-project/test-smoke.sh` (24 assertions)
- Current version: `2.1.0` (tracked via `SCRIPT_VERSION` variable)

## Key Functions
| Function | Role |
|----------|------|
| `print_plan()` | Dry-run display, uses `$CREATE_SCRIPT` (auto-derived from SCRIPT_DIR) |
| `ensure_profile_ready()` | Create or validate existing profile ownership |
| `set_profile_ownership_metadata()` | Main mutation function — sets cwd, root, slug, provider sync, .env sync, rollback |
| `sync_latest_skills()` | Copies missing skills from global to profile |
| `verify_profile_ownership()` | Validates profile still points to intended project |
| `write_run_launcher()` | Generates `.hermes/run-hermes.sh` with model validation |
| `write_remove_launcher()` | Generates `.hermes/remove-profile.sh` with ownership gating |
| `write_readme()` | Generates `.hermes/README.md` with portable paths |

## Improvement Timeline

### v2.1.0 (2026-05-11)
1. **Python parser extraction** — Moved 160-line inline Python to standalone `profile_parser.py`. `write_remove_launcher()` now does `cp` instead of heredoc. Eliminated 123 lines of duplication.
2. **Transactional rollback** — EXIT trap saves config backup; restores on failure. `${_rollback_done:-0}` safe defaults survive `set -u` after local scope exits. `trap - EXIT` unregistered on success.
3. **Version metadata** — `project.script_version: 2.1.0` written to profile config for future migration detection.
4. **Token budget — shared references** — All 14 skills' Canon Source blocks replaced with compact references to `workflow-shared-references/SKILL.md`. Saves ~400 tokens per full-pack load.
5. **Smoke test** — `test-smoke.sh` with 24 assertions (19 happy-path + 5 exception-path). Covers dry-run, creation, artifacts, metadata, provider sync, .env sync, path correctness, parser syntax, non-existent dir, file-as-dir, ownership conflict, missing parser, bad isolation value.
6. **Portable paths** — `write_readme()` and `print_plan()` use `$SCRIPT_DIR` and `$CREATE_SCRIPT` instead of hardcoded `~/ai/`. README now includes Usage section with practical commands.

### Prior versions
- **v2.0.x**: Provider sync from global config, API key .env sync, `custom:` prefix fix for model.provider, skill sync via `sync_latest_skills()`.
- **v1.x**: Basic profile creation with ownership metadata.

## Common Failure Modes & Fixes

### "AuthenticationError: HTTP 401" with project profiles
**Cause:** Profile created with `--isolation clean` has no `.env` file. `key_env` references (DEEPSEEK_API_KEY, etc.) resolve to nothing.
**Fix:** v2.1.0 automatically `touch`es the .env if missing. For older profiles: `touch ~/.hermes/profiles/<name>/.env` then re-run the script.

### "Profile already belongs to another project"
**Cause:** Temp/test project dirs from prior runs left orphaned profiles. The script detects ownership via project.root/cwd and refuses to hijack.
**Fix:** Delete the orphaned profile: `echo "<profile_name>" | hermes profile delete "<profile_name>"`.

### "unbound variable" on script exit
**Cause (historical):** `rollback_cleanup` referenced `$_rollback_done` after local scope ended. Fixed with `${_rollback_done:-0}` defaults in v2.1.0.

### Smoke test exits early with no output
**Cause:** `((x++))` returns 0 (falsy) when x=0, triggering `set -e` exit in `green()`. Fixed with `x=$((x + 1)); return 0`.

### macOS: project.root mismatch in tests
**Cause:** `/var` is symlink to `/private/var`. `pwd -P` resolves to `/private/var/...` but test paths use `/var/...`.
**Fix:** Always canonicalize: `CANONICAL_ROOT="$(cd "$dir" && pwd -P)"`.

## Provider Config Reference
Profiles sync these providers from global config (`~/.hermes/config.yaml`):
- `azure-openai` → key_env: `AZURE_OPENAI_API_KEY` → endpoint: wangyu-resource.cognitiveservices.azure.com
- `kimi` → key_env: `KIMI_API_KEY` → endpoint: api.kimi.com/coding/v1
- `deepseek` → key_env: `DEEPSEEK_API_KEY` → endpoint: api.deepseek.com/v1
- `tencent-deepseek` → key_env: `TOKENHUB_API_KEY` → endpoint: tokenhub.tencentmaas.com/plan/v3

The script merges global providers into profile config (profile wins on conflict), then copies API keys from global .env into profile .env (skipping already-present keys).