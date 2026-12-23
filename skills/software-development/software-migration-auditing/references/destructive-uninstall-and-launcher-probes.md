# Destructive Uninstall and Generated-Launcher Probes

Use this matrix when an installer also generates launch/remove scripts. Update-path safety does not imply uninstall-path safety; test both independently.

## Manifest symmetry

Apply the same fail-closed contract on update and uninstall:

- supported schema
- expected `kind`
- complete required managed-file set (reject empty and partial lists)
- safe relative paths; reject absolute, traversal, and symlink escape
- current hash matches recorded hash before deletion
- unrelated files remain untouched

Adversarial manifests: missing, malformed JSON, wrong schema, wrong kind, empty `files`, partial required set, duplicate paths, unsafe path, stale hash.

## Two-phase destructive action

For profile/account/service removal followed by local cleanup:

1. validate ownership and manifest fully;
2. obtain outer confirmation;
3. invoke the inner destructive CLI;
4. read back authoritative state and prove deletion completed;
5. only then remove local generated files and manifest.

Never trust an inner CLI's exit code alone: cancellation may print `Cancelled.` yet return zero. If the object still exists, return nonzero and preserve all local state.

## Generated launcher runtime

Syntax checks are insufficient. Under the oldest supported shell, execute:

- help path;
- default/no-option path;
- optional argument path;
- paths with spaces, quotes, apostrophes, `$`, Unicode, and metacharacters.

With `set -u`, Bash 3.2 may reject expansion of an initialized-but-empty array. Branch on array length and avoid expanding it when empty.

Use a harmless CLI stub to capture argv, then restore the real isolated-HOME wrapper before testing uninstall.

## Clone precedence

Make global and source values intentionally different. Verify documented precedence after every sync step. A clone command can succeed while later global-default synchronization silently destroys inheritance.

## Review freshness under concurrent edits

Before accepting an async review:

- compare its stated lines/fingerprint with the current working tree;
- treat findings against removed symbols or old behavior as stale;
- never fix while a purported final reviewer is running unless that verdict will be discarded;
- after the final edit, dispatch fresh reviewers against a stable candidate fingerprint.
