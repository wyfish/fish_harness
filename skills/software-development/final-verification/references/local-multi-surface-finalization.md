# Local Multi-Surface Candidate Finalization

Use for a source pack plus maintained mirrors/derivatives when the candidate is a dirty local tree.

## Why this matters

A green test result proves only the exact candidate tested. Any later edit to canonical source, generated artifact, maintained prose, or release tooling changes the candidate. A mirror can become stale even when an earlier mirror check passed.

## Required sequence

1. Finish all code, test, documentation, and verification-tool edits.
2. Run narrow negative regressions for every repaired fail-open or crash path. Include at least one valid control case.
3. Run affected-package and derivative suites; retain their complete output as evidence files.
4. Run structural/integrity checks in canonical source.
5. Synchronize maintained mirrors from canonical using the documented exclusions.
6. Immediately run mirror equality, version/closeout, and external-document consistency checks.
7. Record candidate identity for every participating repository:
   - `HEAD`
   - tracked diff hash (`git diff --binary | shasum -a 256`)
   - content hash of untracked reviewed files when applicable
8. Run the green-contract validator with explicit workspace evidence reports; do not infer L3 from diff size or a remote branch comparison.
9. Dispatch independent review against those exact fingerprints. Recompute fingerprints after return; if changed, repeat steps 3–9.

## Status semantics

- Gate/review acceptance must use exact allowlists. A substring match such as `"COMPLETE" in status` accepts `NOT YET COMPLETE` and is fail-open.
- Treat empty review collections, malformed JSON, and every verdict other than explicit `PASS` as blocking.
- Network-unavailable integration checks may be reported as `SKIP` only when their unavailable state is explicit and no deterministic functional assertion is being silently converted to pass.

## Local release boundary

A locally passing dirty tree may be `COMPLETE-WITH-CONDITIONS` for a scoped remediation. It is not a released artifact until the exact candidate is committed/tagged and the archive/checksum is rebuilt from that identity. Do not substitute local checksums for protected remote CI, signatures, SBOM/provenance, monitored security reporting, compatibility evidence, or customer-validation evidence.
