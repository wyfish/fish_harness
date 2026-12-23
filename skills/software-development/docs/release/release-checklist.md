# Release Checklist

Use this checklist before declaring the pack publishable. A passing internal
pack audit is necessary but does not prove public commercial readiness.

## Source and artifact identity

- [ ] Source is in a Git repository with a reviewed release commit
- [ ] Versioned tag points to that exact commit
- [ ] Release archive is reproducible and immutable
- [ ] SHA-256 checksum is published; signature is published when required
- [ ] `CHANGELOG.md` and compatibility statement match the tag

## Parse, structure and behavior

- [ ] Every `SKILL.md` frontmatter parses
- [ ] Related skills, references and templates resolve
- [ ] `./scripts/run-pack-audit.sh` passes
- [ ] Root `software-development` is the single public entry
- [ ] `claw-inspired-operator` is the sole execution controller
- [ ] Eight routes are documented: fast, exploratory, investigation, lean, full, hotfix, ai_release, audit
- [ ] Lean/Full five gates are preserved: Spec, Plan, Independent Review, Dual Review, Final Verification
- [ ] Independent Review contains grep/AC mapping, compile/build, logic and runtime evidence
- [ ] L0–L3 enforcement chain remains documented and tested

## Product lifecycle

- [ ] Clean install and documented option ordering pass
- [ ] Update backs up every overwritten managed file
- [ ] Rollback restores the last installer backup
- [ ] Uninstall removes only manifest-recorded files and preserves user files
- [ ] Unknown installer options fail non-zero
- [ ] Supported OS, Python, shell and Hermes versions are stated

## Legal and security

- [ ] `LICENSE`, `NOTICE`, and `THIRD_PARTY_NOTICES.md` ship in every artifact
- [ ] Every adapted source has a pinned revision and verified SPDX license
- [ ] `SECURITY.md` matches the current version and actual network behavior
- [ ] Network-enabled commands and dependency metadata disclosure are explicit
- [ ] Security contact is monitored and not a placeholder
- [ ] Dependency, secret and release-integrity checks pass

## Repeatable verification

- [ ] Portable `python3 scripts/test_suite.py --e2e` passes without ignored failures
- [ ] Multi-Agent `python3 autonomous-multi-agent/tests/run_validation.py` passes
- [ ] CI contains no fail-swallowing `|| true` on required gates
- [ ] External documentation sync reports no drift
- [ ] Independent reviewers verify acceptance, quality and runtime behavior

## Commercial evidence

- [ ] Real external pilot evidence replaces simulated seeds
- [ ] Install, upgrade, rollback and uninstall are exercised by a non-maintainer
- [ ] Support channel, lifecycle/EOL policy and response targets are published
- [ ] Cost/telemetry/privacy behavior is disclosed
- [ ] Internal methodology scores are not marketed as public product readiness

A missing legal, security, artifact-identity, or customer-data control is a
release blocker and cannot be waived by an internal test score.
