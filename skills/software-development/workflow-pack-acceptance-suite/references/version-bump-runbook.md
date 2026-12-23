# Version Bump Runbook

## Scope and authority

A version bump is a release-metadata change, not evidence of acceptance. First finish the approved implementation. Bump only when release authority requires it; a bug-fix working candidate can be verified before a new version is assigned.

The live pack is authoritative. Maintain only explicitly declared external surfaces. Historical copies, archived releases and the deleted ai_tools/software-development mirror are not sync or acceptance targets. Portable distributions require separate explicit release scope; do not silently rewrite their attribution or rebuild them in an unrelated pack task.

## Sequence

1. Confirm canonical project root, current version, user authority, Git status and pre-existing dirty changes. Back up unrelated patches. Load the entry/controller and use normal engage → record for the selected route. Never use force or disable hooks to release.
2. Update current SKILL.md frontmatter, pack-support.yaml, capability-matrix.json, current skill-index header, README inventory versions and portable-dev-methodology's current source attribution together. Use targeted edits or a reviewed Python script, not a blanket recursive substitution.
3. Preserve historical CHANGELOG entries, regression deltas, “introduced in v…” annotations, archives and old acceptance evidence. Do not require zero occurrences of the old version across history.
4. Add one new CHANGELOG section describing actual behavior changes, compatibility/migration boundaries and observed verification. Do not insert a self-contained candidate fingerprint into a candidate-hashed document: it creates a self-reference. Store exact candidate identity in excluded state evidence and refer to that record.
5. Synchronize the declared external documents with scripts/sync-external-docs.py --apply, then --check. Inspect prose manually: entry/controller/router, eight routes, stage boundaries, fast normal/ultra, independent/dual/final review, guard authorization, archive ordering, generator Typical flow, script/reference counts and current version. Structured sync is not a prose audit and does not renew maturity scores.
6. Reconcile executable CI templates with active CI, but keep the canonical audit runner the sole owner of its constituent deterministic checks. Do not duplicate ordinary harness execution just to satisfy a stale fixture.
7. After all candidate writes finish, compute and freeze the canonical whole-tree candidate fingerprint. Run real live fan-out with parent replay and record candidate-bound evidence. Execute scripts/run-pack-audit.sh; capture actual collector totals, every verdict and exit code. An old live-E2E record must return STALE after candidate drift.
8. Dispatch bounded independent reviews covering the exact frozen candidate and all changed surfaces. Full route needs two distinct primary scopes with cross-audit, then Acceptance and Quality verdicts and a separate independent final verifier. Timeout is no verdict. Fixes invalidate affected review/verification; re-freeze and re-run, never silently inherit PASS.
9. Commit only the approved, verified changes with the pack repository's self-audit hook installed. Preserve unrelated pre-existing dirty changes. Verify Git status, commit contents and candidate identity after commit. A content review before commit is not automatically exact-tag release signoff.
10. Tag/publish/distribute only if explicitly authorized. Verify each external write by reading back its exact target. Record release fingerprint, exact commit/tag, artifacts/checksums and deployment scope in excluded evidence or a non-self-referential release record.

## Commands and evidence

Use Python ≥3.10; this macOS installation uses python3.11 for pack tools. The canonical local runner is:

    bash /Users/yuwang/.hermes/skills/software-development/scripts/run-pack-audit.sh

Run external sync against explicit paths when outside the default maintained layout. Repository paths and totals come from live discovery, not this runbook's examples. Follow autonomous-multi-agent/references/live-e2e-acceptance.md for actual agent spawning; the runner checks recorded freshness but does not spawn agents itself.

Report separately: source changes, deterministic tests, live runtime validation, installed/enabled controls, exact-candidate review and release publication. A version string, local signature, test count or historical score alone proves none of the later stages.

## Pitfalls

- Blanket replacement rewrites historical facts and can invalidate release attribution.
- Freezing before version/doc/template writes makes subsequent reviews stale.
- Candidate fingerprints embedded in hashed candidate files cannot remain stable.
- A successful sync script can hide obsolete prose or unsupported assurance claims.
- Active runtime processes may retain old guard functions after source edits; fresh-process tests do not reload the current session.
- Requiring commit before the audit while the repository's self-audit hook requires the audit creates a circular prerequisite. Audit the frozen working candidate first, then commit with that hook and verify identity.
- Do not broaden acceptance to historical mirrors or other profiles without user authority.
