# P0 Optimization and Verification Report — 2026-07-14

Release candidate: `v3.2.0-p0.1`

## Scope

- `/Users/yuwang/.hermes/skills/software-development/`
- `/Users/yuwang/ai_tools/portable-dev-pack/`
- external training/workflow documents under `/Users/yuwang/ai_tools/`

## Implemented P0 controls

1. Portable installer parses options before or after the project path and fails
   closed on unknown/extra arguments before writing.
2. Schema-v1 manifest records only created/overwritten files with installed
   checksums; skipped user files remain unowned. Safe uninstall aborts on user
   modification or unsafe manifests, restores overwritten files, and removes
   only unchanged created files. Mid-install failure rolls back atomically.
3. Required CI checks no longer use `|| true`; canonical E2E runner is used and
   JSON mode exits non-zero on failure.
4. Both packs include LICENSE, NOTICE, THIRD_PARTY_NOTICES and current SECURITY
   boundaries. obra/superpowers is pinned to revision
   `d884ae04edebef577e82ff7c4e143debd0bbec99`, MIT.
5. The multi-Agent control plane has a repeatable 22-assertion harness. Its
   scope explicitly excludes agent spawning and durable orchestration claims.
6. INSTALL/release docs use root entry `software-development`, six routes and
   five gates. External score documents distinguish engineering method,
   controlled delivery and public product maturity.
7. Both distributions are local Git repositories with annotated tag
   `v3.2.0-p0.1`, reproducible tar archives and SHA-256 records.

## Runtime evidence

- Portable: 135/135 script checks + 15/15 E2E = 150/150, zero failures.
- Installer lifecycle: 5/5.
- Multi-Agent control plane: 22/22.
- Structural audit: 9/9.
- Hardening audit: 8/8.
- Internal integrity: 5/5.
- References: 41 skills, 0 broken.
- Templates: 0 mismatches, 0 errors.
- Syntax: 92 Python files compile; 4 shell files pass `bash -n`.
- External document sync: no changes required.
- Portable count sync: 27 scripts, 15 E2E, 150 total; zero drift.

## Release artifacts

- `software-development/dist/software-development-v3.2.0-p0.1.tar.gz`
- `software-development/dist/SHA256SUMS`
- `portable-dev-pack/dist/portable-dev-pack-v3.2.0-p0.1.tar.gz`
- `portable-dev-pack/dist/SHA256SUMS`

## Residual blockers for public-scale commercialization

- No remote release hosting, protected branch, external CI run or signed
  provenance/attestation has been demonstrated.
- A monitored product security/support address and lifecycle/EOL policy remain
  required.
- Real non-maintainer customer pilots must replace simulated-seed evidence.
- OS/Python/shell/Hermes compatibility needs a real matrix run.
- Per-task model selection, durable Agent scheduling and Coordinator failover
  remain platform/runtime roadmap items, not claims of this release.

Internal tests do not waive these blockers.
