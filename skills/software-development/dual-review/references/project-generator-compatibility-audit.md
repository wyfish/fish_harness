# Project Generator Compatibility Audit

Use this probe set when reviewing installers, bootstrappers, profile generators, or project upgraders. It supplements the general acceptance boundary probes.

## Compatibility matrix

Verify each state with an isolated HOME and temporary project root:

1. Fresh project: clean create, dry-run zero writes, generated launch/remove helpers, profile metadata, secrets file mode.
2. Clone mode: source-profile metadata and a concrete inherited setting both survive cloning.
3. Managed update: unchanged managed files update; locally modified managed files fail closed unless explicit force is supplied.
4. Pre-manifest legacy project: historical generated files must not be silently adopted. Default run blocks; explicit force migrates; unrelated project files survive.
5. Legacy profile: a cwd-only profile may be adopted only when canonical cwd matches the target. Profile-only custom skills/files survive synchronization.
6. Failure injection: both fresh-create and existing-update failures restore project and profile state byte-for-byte.
7. Special paths: exercise spaces, single quotes, double quotes, dollar signs, and Unicode. Generated shell assignments must be produced from argv with `shlex.quote`, not source interpolation.
8. Removal: execute the generated remover, verify profile deletion and managed-file removal, and verify unmanaged files remain.
9. Fail-closed uninstall matrix: test a valid-but-empty manifest and a wrong-kind manifest as separate cases. For each, capture nonzero status and hash the profile/managed files/manifest before and after to prove zero destructive mutation.
10. Nested cancellation: confirm the outer uninstall prompt, then cancel the child profile deletion. Require the wrapper to return nonzero and preserve the profile, all managed files, and the manifest even if the child CLI prints `Cancelled` while returning zero.
11. Launcher compatibility: invoke the generated launcher with `/bin/bash` on macOS, assert the interpreter is Bash 3.2, and capture stub arguments one per line. Compare the full argv vector (including profile and `chat`), not a whitespace-flattened string.
12. Rollback history: create at least three finalized restore points, perform one rollback, and assert the count decreases by exactly one while at least one older point remains. Also verify failed updates do not consume finalized history.

## Generated configuration probes

- If the source is Markdown containing fenced YAML, extract the YAML block before writing a `.yaml` file; parse the generated file in the test.
- Do not infer clone correctness from metadata alone; assert an inherited value.
- Do not infer uninstall correctness from syntax; execute it against an isolated profile.
- Treat manifests as ownership records. Missing manifest plus existing generated paths is a migration conflict, not a fresh install.

## Workflow-enforcement classification

For generated workflow projects, classify every control separately as:

`installed → discoverable → executable → enabled → enforced`

Copying skills and creating state directories proves installation, not enforcement. Explicitly test and report whether the generator creates or enables project instructions, profile memory, Git hooks, watchdog/scheduler jobs, independent-review evidence, final-verification evidence, and archives. Documentation must not equate scaffolding with a complete runtime enforcement chain.

## Required review evidence

For every material criterion preserve all four:

- grep: exact implementation/test line numbers
- compile: shell/Python/config syntax checks
- logic: ownership, rollback, containment, and preservation invariants
- runtime: actual create/update/clone/remove/failure behavior

A passing helper test is not a substitute for invoking the top-level generator.