# Acceptance Boundary Probes

Use these probes when reviewing project generators, installers, synchronizers, or lifecycle scripts. They supplement—not replace—the mandated suite.

Trigger: the changed surface creates, mutates or copies files, profiles, manifests or launchers. Run only the sections the change actually touches (≤5 probes); a probe that maps to no acceptance criterion may not fail the gate.

## Transaction rollback

Test both states:

1. **Fresh state:** target has never been initialized. Inject failure immediately after transaction activation and verify no generated root, backup directory, profile, or other artifact remains unless the contract explicitly permits it.
2. **Update state:** initialize successfully, hash project/profile state, inject failure at multiple later mutation points, then compare restored state. Do not silently exclude backup paths when the stated contract is byte-for-byte restoration; if backup retention is intentional, document the exception.

A common defect is creating the managed directory before taking the backup. The rollback then records that newly created directory as pre-existing and restores an empty directory tree after failure.

## Managed tree synchronization

Probe separately:

- all canonical files, including the root entry, are copied and updated;
- files removed upstream are removed only when previously managed and unchanged;
- profile-only files outside managed paths survive;
- locally modified previously managed files fail closed unless force is explicit;
- a profile-only custom path that collides with a newly introduced canonical path is not silently overwritten unless the contract explicitly defines canonical takeover.

The ordinary “custom directory survives” test does not cover the collision case.

## Manifest containment

Test corrupt JSON, unsupported schema, absolute paths, `..` traversal, empty/invalid entries, and symlink-mediated escape. Lexical relative-path validation alone does not guarantee that `root / rel` stays under root when an intermediate component is a symlink. Destructive operations need resolved-path containment or a symlink-safe filesystem walk.

## Generated launcher execution

Syntax checks are necessary but insufficient for generated shell scripts. Execute each generated launcher through its ordinary/default path on the oldest supported shell, using a stub executable to capture `cwd` and exact argv. Also probe paths containing spaces, single/double quotes, dollar signs, semicolons, and brackets.

Do not count `launcher --help`, parsing its generated assignments, or `bash -n` as execution of the default path: these can exit before the final command and conceal failures in argument-array expansion. Run the launcher with **no options** and separately with passthrough/model options; assert that the stub executable was actually reached.

In particular, `set -u` plus an empty array can pass `bash -n` yet fail at runtime on older Bash versions when expanding `"${array[@]}"`. A generation-only test or parser-based assignment check will miss this. Assert the launcher's real exit status, working directory, profile argument, and passthrough arguments.

## Clone inheritance

When an installer offers clone/inherit mode, make source-profile state deliberately differ from global defaults. After generation, assert which values must remain inherited and which values are intentionally rebound. A weak test with absent or identical global defaults cannot detect a later synchronization step that silently overwrites cloned model/provider/tool configuration.

Review mutation order explicitly: `clone source` → ownership rebinding → global synchronization is suspicious unless the contract says global values override inherited values. Test both named-source and default-source clones, plus rollback after a post-clone failure.

## Legacy manifest integrity

Test more than manifest absence. A syntactically valid but empty or wrong-kind manifest must not convert pre-existing generated paths into trusted managed state. Validate manifest `kind`, expected managed-file membership, and hashes before allowing overwrite; probe absent, corrupt, empty-file-list, partial-file-list, and wrong-kind manifests independently.

For each valid-looking but incomplete manifest, place a pre-existing file at an expected managed path and require the operation to fail closed. Merely validating entries that happen to be present is insufficient; validate the manifest's ownership identity and required membership before trusting it.

## Exit propagation

Capture the real command status with `set +e; command; rc=$?; set -e`, then assert on `rc`. Avoid `command || true` when validating failure propagation, because generated partial artifacts can otherwise make the smoke test look successful.

## Release governance

Cross-check CI against the release checklist line by line. If the checklist requires full lifecycle and smoke tests but CI runs only `--helper-only`, static checks, or a sentinel, record the governance gap even when local runs pass.
