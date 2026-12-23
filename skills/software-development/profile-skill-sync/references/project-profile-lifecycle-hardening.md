# Project Profile Lifecycle Hardening

Use this checklist when reviewing or changing a project-profile creator such as
`create-hermes-project.sh`. It generalizes the same lifecycle guarantees used by
safe portable installers.

## Required contracts

### 1. Managed synchronization

An "add missing directories" loop is not an update mechanism. A correct profile
pack sync must:

- copy the pack root `SKILL.md` as well as sub-skill directories;
- refresh changed `SKILL.md`, `references/`, `templates/`, and `scripts/` files;
- preserve profile-only custom skills;
- treat a pre-existing unowned destination with different bytes as a conflict,
  not as permission to overwrite it on the first manifest-backed run;
- remove obsolete files only when a prior manifest proves they are tool-owned;
- verify the root entry exists and run reference/integrity checks afterward.

Use a machine-readable manifest with relative paths and installed SHA-256; add
operation/backup metadata when restoration is file-granular. Reject absolute
paths, `..` traversal, symlink components, and resolved targets outside the
managed root. Do not follow source-tree symlinks into the profile.

### 2. Transactional creation and update

Back up every overwritten managed file before writing. Treat profile creation,
config changes, skill synchronization, state scaffolding, and generated
launchers as one transaction. Keep the backup outside the subtree being copied,
or explicitly exclude the backup root; otherwise backup creation recursively
copies itself until paths overflow.

For a fresh create, record pre-run absence before creating `.hermes/` or the
profile. Stage the snapshot under a system temporary directory and move it to
the durable project backup directory only after the managed manifest commits.
On failure, absence is state: if `.hermes/` or the profile did not exist before
the run, neither may remain afterward. A byte comparison that excludes the
backup tree is insufficient when the correct pre-run state was "directory does
not exist."

Before deleting or replacing a directory that contains the active backup, stage
the backup outside that directory. On any injected or real failure:

- restore overwritten files byte-for-byte;
- remove files/profile created by this attempt;
- do not leave a success manifest;
- preserve unrelated project state and profile-custom skills;
- propagate cleanup failures instead of hiding them behind `|| true` when they
  affect ownership or rollback correctness.

Uninstall/removal must detect user-modified managed files and fail closed rather
than deleting them silently. Provide dry-run and rollback behavior. Test rollback
with a disposable HOME and compare both project and profile state, excluding
only the intentionally retained backup ledger.

### 3. Secret-file permissions

A clean profile may not have `.env`. Create it with restrictive permissions,
not a default `touch` under the caller's umask:

```bash
umask 077
install -m 600 /dev/null "$profile_env_file"
chmod 600 "$profile_env_file"
```

Never print key values in tests. Verify mode 600 after creation and after sync.

### 4. Failure propagation in tests

Do not capture a command as `output="$(command)" || true` and then read `$?`;
that reads the status of `true` and creates a false pass. Use:

```bash
set +e
output="$(command 2>&1)"
rc=$?
set -e
[ "$rc" -eq 0 ] || fail "command failed" "$output"
```

The existence of one generated file is not proof of successful setup. Assert:
exit zero, ownership metadata, full managed file set, profile skill root entry,
state scaffold, credentials permissions, and clean rerun.

Required negative tests include unknown/missing arguments, ownership collision,
canonical-vs-unmanaged destination collision, mid-write failure injection,
update rollback equality, fresh-create failure with exact absence restoration,
malformed/traversal/symlink manifest paths, user-modified managed file removal
refusal, and idempotent rerun. Required CI must execute the real lifecycle and
Hermes smoke suites; helper-only lifecycle tests are not a release gate.

### 5. Generated launcher truth

For a launcher-only update of existing projects, do not rerun the full creator just to regenerate the shell script: that can also sync skills, settings, and gateways. Resolve the project from its profile ownership metadata, back up the launcher and manifest, and stage the minimal edit against the live launcher. If the manifest already detects local edits, apply the same edit to a verified managed baseline and record that baseline's new digest, not the customized live file's digest. This preserves local edits and keeps them detectable during future regeneration. Verify both startup modes on the installed launcher with a Hermes argv recorder before claiming the rollout succeeded.

Generated documentation and behavior must agree. If `run-hermes.sh` is described
as an interactive launcher, no-argument execution must start Hermes rather than
print help and exit. Required model/provider config writes must not use
`|| true`; write, read back, and verify the effective values.

### 6. Current control-plane state

Create or document the state surfaces used by current control-plane helpers:
`tasks/`, `reviews/`, `bus/`, `locks/`, `escalations/`, `verification.json`, and
the archive. State artifacts support coordination and handoff; they do not prove
live Agent spawning or automatic Coordinator failover.

## Release-surface sweep

After changing the creator, synchronize and verify:

- the main script and generated launcher/removal script;
- smoke/negative tests;
- English and Chinese READMEs (real path and test filename);
- profile metadata version;
- software-development pack references that describe regeneration;
- existing profiles in a disposable fixture, not production profiles.

Run Bash syntax, parser/helper compilation, focused negative tests, the complete
smoke suite, and an independent `(a) line mapping / (b) compile / (c) logic /
(d) runtime` review on the exact final revision. Validate workflow YAML with a
real parser. If a verification helper depends on a newer Python than the system
interpreter, invoke it with its owning environment's interpreter; capture the
fix as an execution detail, not a permanent claim that the helper is broken.

Archive only after final evidence is current. If evidence or the gate record is
edited afterward, recommit, retag, rebuild from the tag, and regenerate the
checksum so `HEAD == tag commit` and the artifact contains the final record.
