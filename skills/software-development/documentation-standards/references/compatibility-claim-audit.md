# Compatibility Claim Audit

Use this when documentation claims support for shells, path characters, encodings, platforms, or other compatibility dimensions.

## Claim-to-fixture matrix

For every public claim, map each stated dimension independently to executable evidence:

| Claim dimension | Source line(s) | Exact fixture/probe | Runtime command | Result |
|---|---|---|---|---|
| shell/version | | interpreter path and version | | PASS/FAIL |
| spaces | | literal path containing a space | | PASS/FAIL |
| double quote | | literal `"` in path/data | | PASS/FAIL |
| apostrophe/single quote | | literal `'` in path/data | | PASS/FAIL |
| dollar sign | | literal `$` that must not expand | | PASS/FAIL |
| Unicode | | at least one non-ASCII code point | | PASS/FAIL |

Do not infer Unicode coverage from UTF-8-capable source files or from the word “Unicode” in comments/docs. The runtime fixture itself must contain a non-ASCII code point and traverse the claimed generation/execution path.

Do not infer a shell-version claim from a shebang or comment. Record the actual interpreter selected by the test environment and its version, then execute the relevant path with that interpreter.

## Generated-document lineage check

When a generator embeds README/help/runbook text, compare the generated template against every newly added top-level safety and evidence-boundary statement. In particular, generated docs must state that:

- archived PASS/COMPLETE evidence belongs only to the reviewed candidate identity;
- any later code or documentation edit creates a new candidate;
- stale archive evidence cannot be inherited without fresh verification;
- candidate verification is not release/tag/artifact/CI sign-off.

A top-level README fix is incomplete if generated downstream docs retain the stale claim.

## Verdict rule

A passing aggregate suite does not cure a missing fixture. If a public compatibility dimension has no exact executable fixture, report the documentation claim as unsupported and classify severity according to release impact.