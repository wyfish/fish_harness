# Installation and Enablement

This pack is installed as one directory:

```text
~/.hermes/skills/software-development/
```

Copy the complete directory; individual `SKILL.md` files are insufficient
because skills depend on shared references, templates, scripts, and tests.
This is a **first-copy command**, not an executable installer, migration manager,
or automatic upgrade/uninstall/rollback implementation. Set `SOURCE` to the
complete source pack and `TARGET` to the approved new directory (normally the
path above). Missing paths or an existing target fail closed; do not rerun an
unguarded `rsync` into an existing installation.

```bash
# Set SOURCE and TARGET to explicitly approved absolute paths first.
(
  set -eu
  : "${SOURCE:?Set SOURCE to the complete source pack directory}"
  : "${TARGET:?Set TARGET to a new installation directory}"
  case "$SOURCE" in /*) ;; *) echo "SOURCE must be absolute" >&2; exit 1;; esac
  case "$TARGET" in /*) ;; *) echo "TARGET must be absolute" >&2; exit 1;; esac
  test -f "$SOURCE/SKILL.md"
  case "$TARGET" in */) echo "TARGET must not end in /" >&2; exit 1;; esac
  SOURCE_ROOT=$(cd "$SOURCE" && pwd -P)
  if test -e "$TARGET" || test -L "$TARGET"; then
    echo "TARGET already exists; stop and review update/backup steps" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$TARGET")"
  TARGET_PARENT=$(cd "$(dirname "$TARGET")" && pwd -P)
  case "$TARGET_PARENT/$(basename "$TARGET")" in
    "$SOURCE_ROOT"|"$SOURCE_ROOT"/*) echo "TARGET must be outside SOURCE" >&2; exit 1;;
  esac
  mkdir "$TARGET"
  rsync -a "$SOURCE/" "$TARGET/"
)
```

A copy failure can leave a partial new target. Stop; retain it for inspection and
choose another new directory rather than treating it as installed.

### Existing installation: backup, replacement and rollback boundary

A raw `rsync -a` merge overwrites local customization, retains obsolete files,
and creates no backup. Never add `--delete` as a substitute for managed ownership.
Before updating, stop users of the directory, review source/target paths and
preserve the **whole existing tree**, including dirty/custom files, at a new,
non-existing backup path on the same filesystem (checked with Python 3, per
`pack-support.yaml`). This manual path-preserving rename is not an installer or
concurrent transaction; ensure no other process changes these paths:

```bash
(
  set -eu
  : "${TARGET:?Set the approved existing installation path}"
  : "${BACKUP:?Set a new absolute backup path on the same filesystem}"
  case "$TARGET" in /*) ;; *) echo "TARGET must be absolute" >&2; exit 1;; esac
  case "$BACKUP" in /*) ;; *) echo "BACKUP must be absolute" >&2; exit 1;; esac
  case "$TARGET" in */) echo "TARGET must not end in /" >&2; exit 1;; esac
  case "$BACKUP" in */) echo "BACKUP must not end in /" >&2; exit 1;; esac
  test -d "$TARGET"
  test ! -L "$TARGET"
  test ! -e "$BACKUP"
  test ! -L "$BACKUP"
  test -d "$(dirname "$BACKUP")"
  python3 -B -c 'import os, sys; sys.exit(0 if os.stat(sys.argv[1]).st_dev == os.stat(sys.argv[2]).st_dev else 1)' "$TARGET" "$(dirname "$BACKUP")"
  mv "$TARGET" "$BACKUP"
)
```

Then use the first-copy command with the now absent `TARGET`. A fresh target
contains only the new source files, not residual old managed files. Compare the
backup manually; do not promise automatic customization merging. Keep the backup
until validation is complete. For rollback, stop directory users, move any new or
partial `TARGET` to a separate non-existing quarantine path, verify `TARGET` is
absent, then restore with `mv "$BACKUP" "$TARGET"`. Do not delete the backup or
unknown/custom files. There is no controlled historical upgrade/uninstall matrix.

## Canonical runtime entry

Load the root skill first:

```text
skill_view(name="software-development")
```

The root immediately delegates execution to `claw-inspired-operator`, the sole
execution controller. Do not use a helper or lane as a competing entrypoint.

The eight routes are `fast`, `exploratory`, `investigation`, `lean`, `full`,
`hotfix`, `ai_release`, and `audit`. Stage/gate truth comes from
`workflow-shared-references/references/route-contracts.json`, not this installation
guide. Lean/full retain one/two independent reviewers, acceptance/quality
dual-review and separately delegated final verification (L2+/L3+). Independent
review includes acceptance-line mapping, compile/build, logic and real runtime
evidence. Fast uses inline verification; diagnosis/audit/experiments have their
registered report/closeout boundaries.

## Expected inventory

The pack contains 67 skills, including the root `software-development` entry and
`workflow-shared-references`. The latter is a real skill and the canonical
shared-reference owner, although it is not an execution controller.

Runtime support is declared in `pack-support.yaml`: Python 3.10 or newer,
with a maintained CI matrix for Python 3.10–3.13 on Ubuntu and macOS. These are
engineering targets until hosted CI evidence exists for the exact candidate.

Do not maintain a second manual list here. Verify the current inventory and
references with:

```bash
cd ~/.hermes/skills/software-development
./scripts/run-pack-audit.sh
```

The pack-local runner already includes reference and template consistency plus
the full pack pytest suite; do not repeat those checks in the same verification.
The runner selects a Python 3.10+ interpreter explicitly (preferring one with
pytest) and aggregates every control's result before a single final verdict.

## Pack maintainer pre-commit hook (recommended)

The pack applies its own L2 discipline to its own repository. Install once per
clone:

```bash
cd ~/.hermes/skills/software-development
cp scripts/pre-commit-hook.sh .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

The hook runs `scripts/run-pack-audit.sh` and blocks the commit on failure.
Hook writes and any `git commit --no-verify` bypass require valid root/session
authority and the controller's explicit signed no-verify waiver (≤60 minutes);
never bypass merely because maintenance is intended. See the on-demand
`workflow-shared-references/references/anti-fabrication-enforcement.md`.

## First-run verification

1. Load `software-development`.
2. Submit a bounded non-trivial software request.
3. Confirm delegation to `claw-inspired-operator`.
4. Confirm an explicit route and next gate.
5. Confirm behavior-changing work declares TDD status.
6. For Lean/Full, confirm Independent Review precedes Dual Review and Final
   Verification.

The owning audit already includes Multi-Agent helper validation; do not run it
again in the same audit. It does not spawn agents. Live Agent claims require
completed candidate-bound `delegate_task` evidence from the target Hermes
environment. Installation/discovery does not prove enabled native enforcement.

## Legal and release files

A distributable copy must include:

- `LICENSE`
- `NOTICE`
- `THIRD_PARTY_NOTICES.md`
- `CHANGELOG.md`
- a release checksum/signature record

Public/commercial release is blocked while any third-party adaptation lacks a
verified revision and license record.

## Isolated profiles

When `isolation_mode=clean` hides newly installed global skills, load
`profile-skill-sync` and follow its synchronization workflow. Do not modify a
different profile without explicit authority.

## Troubleshooting

If discovery fails:

- verify `~/.hermes/skills/software-development/SKILL.md` exists;
- verify each child skill has valid YAML frontmatter;
- verify shared references and templates pass the commands above;
- refresh clients that cache skill discovery;
- use `profile-skill-sync` for isolated profiles.

Distinguish complete directory copy, skill discovery/loading, audit results and
first-run routing. A loaded root and explicit route/next gate demonstrate that
request only; enabled/enforced native controls require separate runtime evidence.
