---
name: release-management
description: "Cutting releases: versioning, changelogs, deploy, rollback."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [release, versioning, changelog, deployment, rollback, semver]
    related_skills: [final-verification, ci-cd-integration, database-migration, incident-response]
---

# Release Management

## Role

Release lifecycle manager. Use when versioning, changelog-writing, deploying, or rolling back. This is not a gate — it integrates with `final-verification` for release-readiness checks.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-do-not-rules.md`
## Enter When

- Cutting a new release (version bump + changelog + tag)
- Choosing a deployment strategy for a high-risk change
- Writing or updating CHANGELOG.md
- Diagnosing a failed deployment
- Executing a rollback

## Semantic Versioning

Follow [semver.org](https://semver.org): MAJOR.MINOR.PATCH

| Bump | Trigger |
|------|---------|
| MAJOR | Breaking API change. Consumers must update their code. |
| MINOR | New backwards-compatible feature. |
| PATCH | Backwards-compatible bug fix. |

**Pre-release suffixes** for non-production releases:
- `1.2.0-alpha.1` — internal testing, unstable
- `1.2.0-beta.1` — external testing, feature-complete
- `1.2.0-rc.1` — release candidate, final verification

Decide the bump by checking the changelog entries since the last tag:

```bash
git describe --tags --abbrev=0        # last tag
git log $(git describe --tags --abbrev=0)..HEAD --oneline
```

- If any commit message contains `BREAKING:` → MAJOR
- Else if any feature (`feat:` or new capability) → MINOR
- Else → PATCH

## Changelog

Maintain `CHANGELOG.md` at the repo root. Follow [Keep a Changelog](https://keepachangelog.com) format:

```markdown
# Changelog

## [1.3.0] - 2025-06-15

### Added
- CSV export supports column selection (#142)
- Rate limiting on login endpoint (#155)

### Changed
- Default session timeout increased from 30m to 2h (#148)

### Deprecated
- Legacy XML export format. Migrate to CSV. Will be removed in 2.0.

### Fixed
- Duplicate charge prevention when double-clicking Pay Now (#139)
- Timezone handling in scheduled reports (#144)

### Security
- Upgraded dependency X to v2.1.0 to fix CVE-2025-1234 (#150)
```

**Rules:**
- Most recent release at top
- Link each entry to its PR/issue number
- Group under Added / Changed / Deprecated / Removed / Fixed / Security
- Breaking changes must appear prominently

**Generating from commits:**
```bash
git log $(git describe --tags --abbrev=0)..HEAD --oneline --no-merges
```

## Release Checklist

Before cutting a release, confirm. For commercial or audit-facing releases, record this as `templates/release-gate-record-template.md`.

If the release directory has no Git metadata, use `references/local-release-bootstrap.md` to create a backed-up local baseline, tag the final evidence commit, archive from that tag, verify checksums, and preserve the boundary between local artifact identity and real public release infrastructure.

- [ ] All tests pass on the release branch (CI green)
- [ ] `pip-audit` / `npm audit` returns zero critical/high vulnerabilities
- [ ] `CHANGELOG.md` updated with this release's entries
- [ ] Version bumped in `pyproject.toml` / `package.json` / `Cargo.toml`
- [ ] Database migrations tested forward and reverse on staging
- [ ] Breaking changes documented with migration guide
- [ ] Release branch created: `release/v1.3.0`
- [ ] Git tag created: `git tag -a v1.3.0 -m "Release v1.3.0"`
- [ ] Tag pushed: `git push origin v1.3.0`
- [ ] Release gate record created using `templates/release-gate-record-template.md` when auditability matters

**Release branch workflow:**
```bash
git checkout -b release/v1.3.0 main
# bump version, update changelog
git add pyproject.toml CHANGELOG.md
git commit -m "chore: bump version to 1.3.0"
git push origin release/v1.3.0
# After CI passes and review:
git tag -a v1.3.0 -m "Release v1.3.0"
git push origin v1.3.0
git checkout main
git merge release/v1.3.0
git push origin main
```

## Deployment Strategies

Choose based on risk and infrastructure:

### Rolling Deploy (low-risk, standard)

Replace instances one at a time. Zero downtime. Works when new version is backwards-compatible.

**Precondition:** new code works with old database schema (migrations already run or backwards-compatible).

### Blue-Green Deploy (medium-risk)

Two identical environments. Deploy to inactive (green), verify, switch traffic. Instant rollback by switching back.

**Use when:** you need instant rollback, or the change has uncertain production behavior.

**Rollback:** switch traffic back to blue. No code revert needed.

### Canary Deploy (high-risk)

Route a small percentage of traffic (1-5%) to the new version. Monitor for errors, latency, business metrics. Increase gradually over hours.

**Use when:** the change is high-risk, affects critical paths, or has unknown performance characteristics.

**Rollback:** set canary percentage to 0.

### Feature Flags (highest-risk code changes)

Ship code dark behind a flag. Enable for internal users, then a percentage, then all.

**Use when:** the change is invasive and can't be verified in staging alone, or you need to decouple deploy from release.

## Rollback Decision Tree

1. **Is it a deploy issue or a code issue?**
   - Deploy failed mid-way: re-run deploy
   - New code has a bug: rollback

2. **How severe?**
   - P0 (data loss, auth broken, payments failing): rollback immediately
   - P1 (feature broken, degraded UX, but core paths work): canary back to 0%, fix forward
   - P2 (minor bug, edge case): fix forward in next patch

3. **Can we fix forward faster than rolling back?**
   - Rollback takes <5 min: prefer rollback
   - Fix takes <30 min: prefer fix forward
   - Data was mutated: prefer rollback + data repair

**Rollback command (blue-green):**
```bash
# Switch load balancer back to blue
kubectl patch service myapp -p '{"spec":{"selector":{"version":"blue"}}}'
```

**Rollback command (git tag):**
```bash
git checkout v1.2.0   # last known good tag
# deploy from this commit
```

## Post-Deploy Verification

After every deploy, confirm within 5 minutes:

- [ ] Health check endpoint returns 200
- [ ] Error rate in monitoring dashboard is stable or lower
- [ ] Key business metric (signups, payments, API calls) is unchanged
- [ ] Database migration completed without errors
- [ ] No new Sentry/error-tracking alerts

If any check fails, initiate rollback.

## Pitfalls

1. **Forgetting to bump the version before tagging.** The tag says v1.3.0 but the code still reports v1.2.0. Confuses debugging. Always bump in code first, then tag.

2. **Deploying without running migrations first.** New code hits old schema → crashes. Run migrations before deploy, or ensure new code tolerates old schema.

3. **No rollback plan for data migrations.** Schema can be reversed; mutated data may need manual repair. Always know how to repair data before deploying a data migration.

4. **Tagging from the wrong branch.** Tag should point to the release branch commit, not main HEAD (which may have moved). Always `git checkout release/v1.3.0` before tagging.

5. **Skipping CHANGELOG because "the commits are self-documenting."** They aren't. A changelog is for users, not developers.

6. **Tagging before the release evidence is final.** A later audit report or legal notice then exists in the working tree but not in the tagged artifact. Commit final evidence first, verify `HEAD == tag commit`, then build the archive from the tag.

7. **Equating a local checksum with public release provenance.** A Git tag plus SHA-256 record is useful local identity evidence, but it does not replace a remote, protected CI, artifact signing, SBOM/provenance attestation, monitored support, or customer validation.

## Do Not

- Bump major version for a non-breaking change because "it feels big"
- Deploy on Friday afternoon
- Let a release branch live more than 48 hours — it accumulates drift

> Cross-cutting rules (ship-without-rollback, completion-without-evidence): see [shared-do-not-rules.md](../workflow-shared-references/references/shared-do-not-rules.md) (§3, §4).