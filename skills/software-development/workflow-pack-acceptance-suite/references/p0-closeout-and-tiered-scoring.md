# P0 Closeout and Tiered Scoring

Use this when a workflow pack has completed remediation but its score claims, mirrors, Git state, tags, and release artifacts still need formal reconciliation.

## Closeout sequence

1. Write a deterministic acceptance script first. It should fail on obsolete score claims, obsolete release blockers, missing support references, mirror absence, and required companion-tool versions.
2. Remove single composite score metadata. Report at least these scopes separately:
   - internal engineering method;
   - controlled customer delivery;
   - public self-service commercial product;
   - Multi-Agent control plane/runtime capability.
3. Update the canonical acceptance-status document. Distinguish verified local controls from public-release blockers such as protected remote CI, signatures/SBOM/provenance, monitored support, compatibility matrices, and real customer evidence.
4. Reconcile root-skill support-file checks against the skill file's actual parent directory. Do not derive support paths as `pack_root / skill_name / ref` for a root `SKILL.md`; this invents a nonexistent nested directory. Validate the resolved candidate still remains under the pack root.
5. Run canonical audits, Portable tests, creator/installer lifecycle tests, semantic stale-score scans, compile checks, and mirror equality checks.
6. Commit all source and documentation changes before tagging.
7. Create an annotated local tag on the exact commit, build the archive with `git archive` from that tag, and regenerate SHA-256 records.
8. Verify clean source trees, `HEAD == tag commit`, archive contents, checksum, and canonical-to-mirror equality.
9. Run independent review against the exact tagged commit. A pre-commit review may establish content readiness, but final release truth requires the reviewer basis to match the tagged revision.

## Evidence rules

- Historical scores may remain in changelogs only when explicitly labeled historical.
- A local tag and checksum establish local artifact identity, not public supply-chain trust.
- A mirror comparison should exclude only intentional local state such as `.git`, `dist`, and workflow evidence directories; list every exclusion.
- Run checksum verification from the directory expected by `SHA256SUMS`, or use paths that match the file entries. A checksum failure caused only by the caller's working directory is not an artifact failure, but the final verification command must still pass.
- Do not add a verification script and forget that it changes the executable-script count; rerun count synchronization and prose sweeps.

## Completion boundary

P0 closeout is complete only when the deterministic acceptance script is green, all canonical suites pass, mirrors match, the exact tag contains the final records, checksums verify, and independent review is fresh for that exact revision. Public commercial readiness remains a separate verdict.