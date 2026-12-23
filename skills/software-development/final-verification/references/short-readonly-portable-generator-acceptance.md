# Short Read-Only Acceptance: Portable Enforcement + Project Generator

Use this when asked for a narrow independent acceptance, an explicit baseline fingerprint (for example `r6`), and no source modifications.

## Candidate identity (mandatory before and after)

For every declared repository surface, record:

1. `git rev-parse HEAD`
2. SHA-256 of `git diff --binary`
3. Deterministic SHA-256 for sorted untracked files, hashing `relative-path + NUL + sha256(content)`; state the file count.

Compare to the supplied baseline before tests. Recompute after the final test. A baseline mismatch or any material pre/post change makes that surface `STALE`; never reconstruct a total PASS from earlier results.

Use side-effect-free compile checks (`python3 -B` or source `compile(...)`) and isolated temporary repositories so checks do not create candidate artifacts.

## Portable gate matrix

In a temporary `.state/` fixture, prove these exits/statuses:

| Case | Expected |
|---|---|
| malformed task JSON | non-zero; invalid task evidence cited |
| malformed verification JSON | non-zero; invalid verification cited |
| bare `{"verdict":"PASS"}` review | non-zero |
| one valid review only | non-zero; cardinality failure |
| two reviews with same reviewer | non-zero; distinct-reviewer failure |
| two named distinct reviewers each with non-empty `grep`, `compile`, `logic`, `runtime` evidence | zero; valid |

For watchdogs, create ordinary code with a workflow-looking subject. It must still report `bypassed`; adding `.state/` only after the commit and leaving it uncommitted must not clear the result. For generated wrappers, use a literal hostile path containing `$()`, quotes, spaces, and Unicode; require `bash -n`, execute the wrapper, and verify no marker command ran.

## Generator matrix

Prefer repository-provided narrow checks in this order:

1. release checksum verifier;
2. shell syntax for generator and test scripts;
3. source-only compilation of Python helpers;
4. static acceptance script;
5. helper-only lifecycle test;
6. full lifecycle/transaction test (fresh rollback, legacy migration, clone/adoption, special paths, and uninstall fail-closed).

Do not regenerate archives or update manifests in a read-only acceptance. If a documentation/count checker detects manifest drift, classify it separately as P2 unless the stated acceptance criterion makes it release-blocking.

## Verdict format

Report per surface: `PASS`, `FAIL`, or `STALE`; then P0/P1/P2. Keep remote CI, SBOM/provenance/signing, and unavailable network integrations outside deterministic local PASS totals as public-release residuals. Explicit `SKIP` is not PASS.
