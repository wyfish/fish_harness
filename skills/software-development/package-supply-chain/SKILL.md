---
name: package-supply-chain
description: "Package publishing, provenance, SBOM, licenses, signing."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [supply-chain, packages, sbom, provenance, licensing, signing]
    related_skills: [release-management, security-review, dependency-migration, ci-cd-integration, compliance-audit]
---

# Package & Supply Chain

## Role

Guide dependency and artifact supply-chain changes: package upgrades, publishing, SBOM, provenance, license review, registry controls, signing, and reproducible builds.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Publishing npm, PyPI, Maven, Gradle, Cargo, or container artifacts
- Reviewing dependency provenance, licenses, vulnerabilities, or lockfiles
- Adding SBOM, signing, attestations, trusted publishing, or registry policy

## Route Guidance

- Bounded dependency/package change → `lean`; release or build-pipeline change → `lean/full` with `release-management`.
- Secrets, trust boundaries, malicious-package risk → `security-review`.
- CI publication workflow → `ci-cd-integration`.
- External dependency replacement → `dependency-migration`.

## Minimum Contract

Record artifact identity, lockfile and transitive dependency basis, source/provenance, license obligations, vulnerability policy, registry permissions, signing/attestation, reproducibility, rollback and yanking strategy.

## Verification Checklist

- [ ] Lockfile and dependency diff are reviewed
- [ ] Direct and transitive licenses are identified
- [ ] Artifact is built from a clean, reproducible environment
- [ ] SBOM/provenance/signature evidence is retained where required
- [ ] Publish credentials use least privilege and are not in logs
- [ ] Registry, rollback, yanking, and consumer impact are defined

## Pitfalls

- A vulnerability scan without policy and provenance is not a release decision.
- Lockfile-only review can miss transitive license and artifact risk.
- Never place registry or signing credentials in source or logs.

## Do Not

- publish from an unreviewed working tree
- treat a vulnerability scanner with no policy as a release decision
- commit registry tokens or signing keys
- upgrade dependencies without testing compatibility and lockfile changes
