# P0 Release-Integrity Acceptance Pattern

Use this pattern when verifying installer lifecycle, required CI gates, structured JSON behavior, and deterministic validation harnesses.

## Required evidence shape

Report every acceptance area under four headings:

1. **(a) Line-number traceability** — map each criterion to exact implementation and test lines.
2. **(b) Compile/syntax** — compile Python, syntax-check shell, and parse CI YAML with a real parser.
3. **(c) Logic** — inspect fail-closed parsing, manifest ownership, preservation boundaries, backup/rollback semantics, and exit-code propagation.
4. **(d) Runtime** — execute canonical suites plus focused lifecycle probes and quote real exit codes/output.

Issue an explicit overall `PASS` or `FAIL`, followed by separate `P0` and `P1` counts/findings. A green aggregate suite alone is insufficient.

## Installer lifecycle probe

Exercise all of these in temporary directories:

- options after project path
- options before project path
- unknown option rejected nonzero
- extra positional argument rejected nonzero
- install manifest exists, parses, and contains tracked files
- uninstall removes managed files but preserves an untracked user sentinel
- update backs up a customized managed file
- rollback restores that exact customization

Check both command return codes and filesystem contents. Ensure cleanup does not overwrite the captured return-code variables before the final assertion.

## Uninstaller fail-closed probe

Do not assume update-time manifest validation also protects uninstall. Exercise the generated uninstaller independently with:

- a syntactically valid empty manifest (`files: []`)
- an incomplete manifest missing one or more required managed files
- a wrong manifest `kind`
- an inner deletion cancellation after the outer uninstall confirmation

For malformed ownership manifests, require nonzero exit **before** profile deletion or managed-file cleanup. Verify the profile, required managed files, and manifest all remain present.

For interactive/profile deletion, do not trust the child CLI exit code or its success-looking output alone. After the delete command, assert the profile no longer exists before removing project files or printing success. A child command that prints `Cancelled` but returns zero must not let the wrapper report removal or clean the manifest.

A valid uninstall manifest must prove all of the following before destructive work:

- expected schema and installer-specific `kind`
- complete required managed-file set, not merely a list type
- safe contained paths with no symlink/path traversal escape
- current hashes match recorded hashes

Also verify successful uninstall preserves unrelated user files while removing every required managed file and the manifest.

## Required CI gate review

Static review:

- identify exact workflow lines invoking the canonical E2E suite and required JSON gates
- search all workflow files for `|| true` and `continue-on-error`
- distinguish artifact-upload `if: always()` from a bypass: upload-only steps may run always, but required validation commands must remain blocking
- parse YAML, not just visually inspect it

Runtime review:

- invoke a required JSON gate in a deliberately invalid temporary state
- require valid JSON and a nonzero exit code

## Reliable negative testing for JSON suites

Prove the suite itself returns nonzero on a represented test failure while still emitting parseable JSON.

Prefer mutating a copied suite-level expected version or another deterministic assertion input. Mutating a child script may be ineffective if that script computes or hardcodes the same expected value internally.

Verify independently:

- output parses as JSON
- at least one represented check failed
- process exit code is nonzero

Do not use deletion of a registered script as the primary JSON failure probe unless missing-file handling is itself under test: an uncaught `FileNotFoundError` may abort before JSON serialization. If discovered, report it separately as a robustness gap and classify severity by the stated acceptance scope.

## Late independent acceptance results

Asynchronous acceptance feedback can arrive after a provisional completion claim. Treat it as current gate input, not historical commentary:

1. Compare every new criterion with the current implementation and tests.
2. Reopen the task immediately when the review exposes an untested ownership, corruption, rollback, or fail-closed boundary.
3. Add a failing focused test before repairing behavior.
4. Rerun the focused negative matrix, canonical regression, syntax/compile checks, and documentation drift scans.
5. Re-run independent review on the repaired revision.
6. Commit final evidence before moving the tag; rebuild the archive from that tag and regenerate checksums.

A previous green aggregate or release report cannot grandfather a weaker acceptance contract. Explicitly retract or qualify an earlier COMPLETE statement until the stricter criteria pass.

## Scope honesty

If a validation harness explicitly says it covers only a control plane and does not spawn agents, preserve that limitation in the verdict. Do not upgrade deterministic harness success into proof of autonomous runtime execution.
