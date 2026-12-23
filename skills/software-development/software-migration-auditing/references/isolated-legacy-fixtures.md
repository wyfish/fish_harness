# Isolated Legacy Fixture Recipe

## Canonical isolated HOME

On macOS, canonicalize temporary roots before writing ownership metadata:

```bash
ROOT="$(mktemp -d /tmp/migration-audit.XXXXXX)"
ROOT="$(cd "$ROOT" && pwd -P)"
TEST_HOME="$ROOT/home"
```

A fixture that stores `/tmp/...` while the audited script resolves `/private/tmp/...` yields a false ownership conflict.

## Real CLI wrappers

Inspect the executable before selecting an interpreter. The shebang-derived recipe below applies only to a direct Python entrypoint; never use it for a `#!/bin/sh` launcher. Current Hermes launchers may be shell wrappers around a managed runtime, and an isolated HOME can trigger PM dependency installation even for `profile show`. Inspect `hermes --print-runtime-command` and the supported package-management documentation first; a returned command may itself bootstrap PM, so do not assume it is an installation-free interpreter. Bound the probe, preserve logs, and report installation/timeouts as unverified lifecycle coverage. If executing extracted configuration code instead, label CLI stubs explicitly and use the real resolver only for the claims it actually exercises.

When a direct Python executable's environment contains required dependencies, preserve it:

```bash
REAL_CLI="$(command -v tool)"
CLI_PYTHON="$(head -1 "$REAL_CLI" | sed 's/^#!//')"
mkdir -p "$ROOT/bin"
printf '#!/bin/sh\nexec %q "$@"\n' "$CLI_PYTHON" > "$ROOT/bin/python3"
printf '#!/bin/sh\nHOME=%q exec %q "$@"\n' "$TEST_HOME" "$REAL_CLI" > "$ROOT/bin/tool"
chmod +x "$ROOT/bin/"*
HOME="$TEST_HOME" PATH="$ROOT/bin:$PATH" tool --version
```

Adapt the wrapper name to the audited CLI. This uses real configuration/profile behavior while confining writes.

## Minimum legacy matrix

| Fixture | Purpose | Decisive evidence |
|---|---|---|
| old ownership field only | adoption compatibility | metadata before/after; exit code |
| generated project file, no manifest | silent overwrite detection | unique marker before/after |
| old managed tree, no tree manifest | legacy-vs-local conflict | default and force exit/output |
| valid manifest plus local edit | modification protection | edit retained after refusal |
| unrelated custom files | preservation | existence/content after every path |
| same basename in different roots | ownership collision | second project untouched |
| existing backup plus injected failure | recovery-history safety | backup count before/after |
| two backups plus explicit rollback | rollback-chain behavior | backup count and restored markers |

## Compact evidence helpers

Use content markers for human-readable proof and hashes for exact restoration. A useful summary format is:

```text
S4 rc=1 backups_before=1 backups_after=0 custom_after=yes
```

Always retain the exact stderr line that explains the control path, for example an injected failure followed by rollback initiation.

## Static checks that predict runtime bugs

### Missing-manifest adoption

Inspect the helper's absent-manifest default. Returning an empty managed set often causes project-level collision checks to become no-ops, followed by unconditional writes.

### Backup/restore asymmetry

Compare these sets explicitly:

- files excluded from transaction snapshot
- paths recursively deleted by restore
- files copied back by restore

If restore deletes a parent containing excluded data, that data is destroyed even when the transaction correctly restores everything it captured.

### Force semantics

Determine whether force means:

- replace only files proven to be old managed versions, or
- replace every conflicting same-path file.

If it is the latter, report the migration blockage separately from user-edit safety; these are different compatibility properties.

## Read-only discipline

- Create harnesses under the temporary root, not in the repository.
- Record initial and final repository status.
- Do not clean pre-existing untracked files.
- If a command is denied or blocked, report the unexecuted scenario rather than claiming a result.
