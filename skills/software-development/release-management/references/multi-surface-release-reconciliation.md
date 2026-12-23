# Multi-Surface Release Reconciliation

Use this when one product is maintained across a canonical source tree, a portable/derived distribution, generated mirrors, external guides, and release archives.

## Release surfaces

Inventory every active surface before declaring release readiness:

- canonical source tree
- derived or portable distribution
- installed or exported mirrors
- external training/workflow documentation
- CI workflows and reusable templates
- release notes, migration notes, gate records, archives, and checksums

A clean canonical tree does not prove its mirrors or derived packages are current.

## Late acceptance feedback

An asynchronous or stricter review received after a provisional completion is current gate input:

1. Compare every new criterion with the current implementation and tests.
2. Retract or qualify the earlier completion claim when a gap is exposed.
3. Add a focused failing regression before repairing behavior.
4. Fix the narrowest root cause, then rerun focused negative tests and the full suite.
5. Re-run independent review against the repaired revision.
6. Synchronize every maintained mirror and derived distribution.
7. Commit all final code, documentation, and evidence before tagging.
8. Recreate archives and checksums from the final tag.
9. Verify `HEAD == tag commit` and clean working trees before reporting completion.

Never preserve an earlier PASS because the stricter review arrived late.

## Ownership-sensitive lifecycle checks

For installers and updaters, a path list alone is not sufficient ownership evidence. A safe manifest records at least:

- relative path with traversal rejection
- operation (`created` or `overwritten`)
- installed-content checksum
- backup reference for overwritten files

Skipped user files must not become package-owned. Uninstall must fail closed on malformed/unsafe manifests or user-modified managed files. Mid-write failures must restore the pre-operation state and must not leave a success manifest.

## Documentation and claim reconciliation

Search prose as well as structured fields for:

- stale gate/route/test counts
- obsolete temporary harness paths
- historical internal scores presented as current commercial readiness
- contradictory security/network behavior
- missing legal or release files in a derivative package

Sync tools prove only their configured targets. Supplement them with repository-wide prose scans and direct inspection of each derivative.

## Public-release boundary

Local Git tags, archives, and SHA-256 records establish local artifact identity. They do not prove remote protection, external CI, publisher identity, SBOM/provenance, monitored security support, compatibility, or real customer validation. Report those as explicit blockers rather than upgrading an internal or controlled-pilot candidate to public release.