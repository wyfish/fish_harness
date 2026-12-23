---
name: profile-skill-sync
description: Sync missing global skills into isolated Hermes profiles.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [profile, sync, skills, isolation]
    related_skills: [claw-inspired-operator]
triggers:
  - "Profile missing skills"
  - "Skills not showing in profile"
  - "New skill not available in project profile"
  - "Sync skills to profile"
---

# Profile Skill Sync

## Role

Profile skill synchronization and repair helper for isolated Hermes project profiles. Use it when a project profile is missing global software-development skills, has stale skill content, or needs recovery after skill-pack updates. It does not replace the project creation script; prefer regeneration when possible.


## Canon Source

This is a Hermes profile maintenance helper. It is part of the software-development pack for project-profile operations, but it does not depend on workflow-shared-references because it operates on Hermes filesystem state rather than workflow artifacts.

## Enter When

- A project profile cannot load a skill that exists globally
- A newly created or updated global skill must be copied into isolated profiles
- A clean-isolation profile has stale or missing software-development pack content
- A profile skill file is suspected to be corrupted or incomplete

## Profile Sync Problem
Profiles created with `isolation_mode: clean` get a **frozen snapshot** of
global skills at creation time. New skills, updated SKILL.md content, and
new top-level docs added to `~/.hermes/skills/` later are NOT auto-synced.
## First Choice: Regenerate via create-hermes-project.sh

Regeneration is preferred only after the creator satisfies the lifecycle
contract in `references/project-profile-lifecycle-hardening.md`: manifest-owned
full refresh, transactional rollback, user-modification protection, mode-600
credentials, and fail-closed tests. An add-missing-only `sync_latest_skills()`
does **not** update an existing profile and must not be described as full sync.

The rollback contract includes the absence case: stage the transaction snapshot
outside the project mutation tree, record whether project `.hermes/` and the
profile existed before mutation, and on fresh-create failure restore their
absence. Move the snapshot into the project's durable backup directory only
after successful manifest commit. A lifecycle suite that tests only update
rollback while excluding backup paths cannot prove this fresh-create contract.

A conforming regeneration updates launcher files, ownership metadata,
providers/model, the pack root `SKILL.md`, and all managed skill support files
while preserving profile-only custom skills.

```bash
# Run from the project root after validating the creator version:
~/ai_tools/create-hermes-project/create-hermes-project.sh .
```

## Full Sync (overwrite + add missing)

When skills themselves have been updated (not just new ones added), a
simple "add missing" sync isn't enough — existing SKILL.md files carry
stale content. Use this Python snippet to overwrite everything:

```python
from pathlib import Path
import shutil

global_dir = Path.home() / '.hermes' / 'skills' / 'software-development'
profile_dir = Path.home() / '.hermes' / 'profiles' / 'PROFILE_NAME' / 'skills' / 'software-development'

# 1. Top-level MD files (QUICKSTART, README, INSTALL, etc.)
for f in global_dir.glob('*.md'):
    shutil.copy2(f, profile_dir / f.name)

# 2. All skill directories (overwrite SKILL.md + templates + references + scripts)
for skill_dir in global_dir.iterdir():
    if not skill_dir.is_dir() or skill_dir.name.startswith('.'):
        continue
    dst_dir = profile_dir / skill_dir.name
    dst_dir.mkdir(parents=True, exist_ok=True)
    if (skill_dir / 'SKILL.md').exists():
        shutil.copy2(skill_dir / 'SKILL.md', dst_dir / 'SKILL.md')
    for sub in ('templates', 'references', 'scripts'):
        if (skill_dir / sub).exists():
            dst_sub = dst_dir / sub; dst_sub.mkdir(exist_ok=True)
            for f in (skill_dir / sub).iterdir():
                shutil.copy2(f, dst_sub / f.name)
```

This preserves profile-only skill directories, but it is **not ownership-safe** for local modifications inside globally named skills: those files are overwritten without checksum or manifest checks. Prefer the transactional creator contract in `references/project-profile-lifecycle-hardening.md`; use this snippet only for explicit repair after backing up the profile.

## Quick Fix — Add Missing Skills Only

```bash
SKILLS_DIR="$HOME/.hermes/skills/software-development"

for profile_dir in "$HOME"/.hermes/profiles/proj-*/ ; do
  dst="$profile_dir/skills/software-development"
  [ -d "$dst" ] || continue
  for skill_dir in "$SKILLS_DIR"/*/; do
    skill=$(basename "$skill_dir")
    [ -d "$dst/$skill" ] || cp -a "$skill_dir" "$dst/$skill"
  done
done
```

**Caveat:** This only adds NEW skills. It does NOT update existing SKILL.md, templates, references, or scripts in profiles that already have the skill. After a pack version upgrade, existing skills in old profiles will carry stale content.

## Force Sync — Overwrite All Existing Skills

Use this when the pack has been upgraded (e.g. v2.9.0 → v3.1.0) and existing profile skills need fresh content — updated SKILL.md, new templates, new references, new scripts:

```bash
GLOBAL="$HOME/.hermes/skills/software-development"

for PROFILE_DIR in "$HOME"/.hermes/profiles/proj-*/ ; do
  DST="$PROFILE_DIR/skills/software-development"
  [ -d "$DST" ] || continue
  echo "Force-syncing: $(basename "$PROFILE_DIR")"

  # Sync top-level docs
  cp "$GLOBAL"/*.md "$DST/" 2>/dev/null || true

  # Overwrite all skill directories
  for SKILL_DIR in "$GLOBAL"/*/; do
    SKILL=$(basename "$SKILL_DIR")
    # Preserve profile-custom skills (not in global)
    [ -d "$GLOBAL/$SKILL" ] || continue
    rm -rf "$DST/$SKILL"
    cp -a "$SKILL_DIR" "$DST/$SKILL"
  done
done
```

This preserves profile-only skill directories because the loop iterates over global directories only. It can still destroy profile-local edits inside a globally named skill. Use only as an explicit backed-up repair; normal upgrades must use the manifest-owned transactional creator.

For a single profile:

```bash
GLOBAL="$HOME/.hermes/skills/software-development"
PROFILE="proj-my-project"
DST="$HOME/.hermes/profiles/$PROFILE/skills/software-development"
for SKILL_DIR in "$GLOBAL"/*/; do
  SKILL=$(basename "$SKILL_DIR"); rm -rf "$DST/$SKILL"; cp -a "$SKILL_DIR" "$DST/$SKILL"
done


## Verify

```bash
ls -d ~/.hermes/profiles/proj-*/skills/software-development/*/SKILL.md | wc -l
# Compare each profile's live sub-skill count with the global pack. Count the
# pack root entry separately; do not use a historical fixed total.
```

## Integrity Check (post-sync)

After any sync, check that files weren't corrupted by the tool layer. Poisoned files are typically 156-163 bytes containing a leaked "File unchanged since last read" message:

```bash
# Flag any file under 200 bytes — those are likely corrupted
find ~/.hermes/profiles/proj-*/skills/ -type f -size -200c -exec ls -la {} \;

# If any are found, verify with cat:
cat /path/to/suspect/file
# If it says "File unchanged since last read...", re-sync that specific file.
```

## Profile Setup via create-hermes-project.sh

The project-profile creator is maintained at:
`~/ai_tools/create-hermes-project/create-hermes-project.sh`

Before treating it as the canonical update path, verify it against
`references/project-profile-lifecycle-hardening.md`. In particular, an
add-missing-only skill loop is insufficient: it leaves the pack root entry and
existing skill content stale. A conforming creator must perform manifest-owned
full refresh, preserve profile-only custom skills, protect user modifications,
and roll back partial updates.

## Project-Profile Pitfalls

For common create-hermes-project.sh failure modes and fixes, see `references/create-hermes-project-troubleshooting.md`.

### .env sync silently skipped in clean isolation mode
When profiles are created with `hermes profile create` in clean isolation mode, **no `.env` file is created**. The key sync logic in `set_profile_ownership_metadata()` checked `[ -f "$profile_env_file" ]` before syncing — since the file didn't exist, all API keys were silently skipped, causing 401 errors at runtime.

**Fix (v2.1.0+):** the script now does `touch "$profile_env_file"` if missing, ensuring the key sync always runs. Older profiles may need manual fix:
```bash
profile=proj-some-project
touch "$HOME/.hermes/profiles/$profile/.env"
# Then re-run create-hermes-project.sh to sync keys
```

### Credential creation and permissions
When a clean profile has no `.env`, create it before key synchronization, but
use `umask 077` plus mode 600. A plain `touch` can create a world-readable 0644
secret file under a permissive caller umask. Verify permissions without printing
key values.

### Smoke-test failure propagation
Never use `output="$(command)" || true` and then capture `$?`; that status is
from `true`, not the command. Capture under `set +e`, restore `set -e`, and
require the real exit code. A generated launcher existing after a partial write
is not success evidence.

### Lifecycle ownership
Hard-coded removal lists are insufficient once generated files can be updated.
Use a traversal-safe manifest, installed hashes, backups, user-modification
checks, failure injection, and byte-for-byte rollback. See
`references/project-profile-lifecycle-hardening.md`.

### Rollback safety
v2.1.0 added EXIT-trap rollback: if `set_profile_ownership_metadata()` fails midway, the profile config is restored from a pre-mutation backup. Uses `${var:-default}` patterns to survive `set -u` after local scope exits.

**Critical:** after `_rollback_done=1`, the script must `trap - EXIT` to unregister the handler. Without this, the EXIT trap persists across the entire script lifecycle and can trigger a spurious rollback if any subsequent step (skill sync, verification) exits non-zero. See the script for the exact pattern.

### Bash set -e + arithmetic gotcha
When `set -e` is active, `((x++))` with x=0 returns exit code 1 (the pre-increment value is 0, which is falsy in bash), triggering an immediate exit. Use `x=$((x + 1))` or add `|| true` instead. This broke the smoke test's `green()`/`red()` counters.

### Smoke and lifecycle tests
The maintained tests live under `~/ai_tools/create-hermes-project/`. Do not hard-code a historical assertion count; report the count emitted by the exact revision under review. Run all three after creator changes:

```bash
cd ~/ai_tools/create-hermes-project
./test-acceptance.sh
./test-lifecycle.sh
./test-smoke.sh
```

The lifecycle suite must exercise helper-level manifest rules and a disposable-HOME Hermes transaction. A smoke-only PASS is insufficient for manifest, rollback, collision, or credential-permission changes.

### macOS /var symlink canonicalization
On macOS, `/var` is a symlink to `/private/var`, so `pwd -P` resolves to `/private/var/...`. When comparing paths in tests or ownership verification, always canonicalize both sides with `cd "$dir" && pwd -P`.

### Version tracking
Profiles carry `project.script_version`. Read the value from the maintained
creator rather than hard-coding a historical version in this skill. A version
match is advisory only; verify manifest schema and managed-content hashes to
determine whether synchronization is current.

## Pitfalls

- **全量复制 pack 时排除 pack 根下的 `.hermes/` 与 `__pycache__`**：pack 根带自己的运行状态（`.hermes/state` 含证据与 live-bundle，实测约 1691 个文件）。按 `rglob('*')` 无条件复制会把这些状态灌进每个 profile；同步脚本必须跳过 `rel.parts[0] == '.hermes'` 与 `__pycache__`，误拷后立刻 `rmtree` 并复查文件集。
- **pack 删除的文件在 profile 里不会自动消失**：pack 移除 `templates/<某模板>` 后，旧 profile 仍留下该文件并继续误导使用者。同步时显式 `unlink()` 每个历史模板名，并 `rmdir` 变空的 `templates/`；随后用「pack 文件集 − profile 文件集 = 0」校验覆盖完整，同时确认 profile 专有技能仍在（它们只增不减）。
- Check for custom profile skills before bulk-syncing — profile-custom skills (those existing only in the profile, not in global) should never be overwritten
- The one-liner sync and Python Full Sync are idempotent; running them again is harmless
- New profiles created after global skill additions will get the full set automatically
- If `hermes profile create` fails with "already belongs to another project", the previous temp/test project wasn't cleaned up — delete the orphaned profile first
- After a pack version upgrade, use the Full Sync (Python snippet above) to overwrite stale SKILL.md content; the Quick Fix (bash one-liner) only adds missing skills, it does NOT update existing ones
- **v3.3.0:** The pack now includes `tool-guard.py` (L1.5 enforcement) at the pack root — after syncing, verify the new scripts are available in the profile.

## Do Not

- overwrite profile-custom skills without checking whether they exist only in that profile
- assume clean-isolation profiles auto-update after global skill changes
- sync skills without checking for poisoned or truncated files afterward
- delete profile state or credentials as part of skill synchronization
- edit API keys manually when rerunning the project creation script can perform a safer sync
