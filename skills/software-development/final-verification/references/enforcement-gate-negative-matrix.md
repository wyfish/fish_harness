# Enforcement Gate Negative Matrix

Use for gate enforcers and workflow watchdogs that claim fail-closed bypass prevention. Run in an isolated temporary repository/workspace; never use real project state.

## Gate enforcer matrix

For each route that requires review and verification, establish a known-good fixture with:
- completed task JSON;
- exact allowed verification status;
- two distinct non-empty reviewer identities;
- two PASS review records; and
- non-empty `grep`, `compile`, `logic`, and `runtime` evidence fields in each review.

Then change exactly one dimension per probe:

| Probe | Required result |
|---|---|
| `NOT YET COMPLETE` or other non-enum verification state | non-zero; structured invalid result |
| malformed or non-object task JSON | non-zero; names invalid task evidence |
| malformed or non-object review JSON | non-zero; names invalid review evidence |
| malformed or non-object verification JSON | non-zero; names invalid verification evidence |
| empty reviews directory | non-zero |
| one review only | non-zero; cardinality failure |
| two records with same reviewer identity | non-zero; distinct-reviewer failure |
| bare `{"verdict":"PASS"}` | non-zero; schema/evidence failure |
| valid two-review fixture | zero; structured valid result |

Do not accept a check field labelled `PASS` when `errors` is non-empty. The overall exit code and structured `valid`/verdict are authoritative.

## Watchdog matrix

Use new git repositories and inspect command exit code plus JSON status:

| Probe | Required result |
|---|---|
| source commit with subject `state:` / `workflow:` but no committed workflow evidence | bypass/non-zero |
| source commit followed by uncommitted `.state` files | bypass/non-zero |
| workflow evidence committed after code rather than bound to the code commit | classify according to documented binding policy; do not let current worktree state retroactively clear prior history |
| generated wrapper under path containing spaces, single quotes, `$()`, backticks, semicolons, and Unicode | no command execution; wrapper parses with `bash -n`; diagnostic exit remains typed |
| clean fixture with committed route/task evidence | clean/zero and wrapper is silent |

## Candidate discipline

Freeze HEAD plus tracked-diff and untracked-content fingerprints before independent review. Any edit while review runs invalidates earlier evidence. After fixing a finding: refreeze, rerun the focused negative matrix, rerun affected suites, then obtain a new independent review. Keep network-unavailable checks as explicit SKIP, never PASS.
