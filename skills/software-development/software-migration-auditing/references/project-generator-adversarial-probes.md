# Installer and Project-Generator Adversarial Probes

Use these probes when auditing installers, project generators, profile creators, or migration scripts. They complement ordinary create/update/idempotence tests.

## 1. Legacy metadata and manifest matrix

Test all states independently:

| Project artifacts | Manifest | Expected default behavior |
|---|---|---|
| absent | absent | fresh create |
| present | absent | block overwrite; require explicit migration decision |
| present | valid and complete | verify hashes, then update |
| present | valid JSON but empty/incomplete | fail closed |
| present | wrong `kind` or schema | fail closed |
| present | corrupt/traversal/symlink path | fail closed |

A manifest's existence is not sufficient authorization. Validate its type and that every expected managed path is represented before trusting it.

## 2. Recovery-history invariant

Compare backup and restore domains explicitly. A common defect is:

1. transaction snapshot excludes the backup subtree;
2. restore deletes the whole project metadata directory;
3. restore recreates only the excluded snapshot;
4. all older recovery points disappear.

Required runtime probes:

- Create at least two finalized restore points.
- Inject an update failure and assert the old restore-point count and content are unchanged.
- Run explicit rollback and assert only the selected point is consumed (if consumption is the documented policy), while older points remain.
- Verify unrelated custom files survive both paths.

## 3. Ownership before mutation

For basename-derived profile names, validate ownership before copying, backing up, or mutating an existing profile. A same-basename profile may contain broken links, large trees, or unrelated custom state; conflict detection must not depend on successfully snapshotting someone else's profile.

Probe two different canonical project roots with the same basename and assert the second is rejected before project/profile mutation.

## 4. Generated shell launchers on the oldest supported shell

Syntax checks are insufficient. Execute generated launchers under the oldest supported shell and cover:

- no optional arguments;
- optional array empty and non-empty;
- `set -u` / nounset behavior;
- paths containing spaces, single and double quotes, dollar signs, Unicode, semicolons, and brackets;
- actual argument capture through a harmless stub executable.

On macOS Bash 3.2, expanding an empty array under `set -u` can raise `unbound variable`. Branch on array length before expansion instead of assuming modern Bash behavior.

## 5. Clone precedence versus global synchronization

When clone mode promises inheritance, deliberately make source-profile and global defaults different. Assert the resulting profile preserves the documented source values for model/provider/display/tool settings while still rebinding project ownership. If provider definitions or missing credentials are synchronized globally, test that this merge does not overwrite source-profile defaults.

A clone test with an empty global model section cannot detect accidental post-clone overwrite. Cover both clean mode (often global defaults win) and clone mode (source defaults usually win) as separate contracts.

## 6. Generated configuration validity

If a source template is documentation containing fenced examples, do not copy the whole document to a machine-readable extension. Extract the intended block, parse it with the real parser, and verify required top-level fields. Also verify reruns preserve user-edited context when that is the contract.

## 6. Capability versus enforcement

For generated workflow controls, classify each control separately:

`installed → discoverable → executable → enabled → enforced`

Negative tests are mandatory. For example, attempt a harmless commit with no workflow evidence, run archive before verification, or omit independent-review artifacts. A README instruction or copied script proves only documentation/installation, not runtime enforcement.

## 7. Review freshness

Any post-review fix invalidates the prior PASS. After repairing an independently discovered defect, rerun the full four-part review against the new working tree:

1. grep and exact line mapping;
2. syntax/compile;
3. invariant and boundary logic;
4. real runtime behavior.

Late asynchronous findings are gate input, not advisory notes.