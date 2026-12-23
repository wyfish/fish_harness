# CI Audit Workflow

This pack includes a repository-local CI workflow and local audit runner so structural and hardening regressions are blocked automatically.

## Files

- `.github/workflows/software-skill-pack-audit.yml`
- `./scripts/run-pack-audit.sh`
- `workflow-pack-acceptance-suite/scripts/commercial-hardening-audit.py`

## Local Run

```bash
cd ~/.hermes/skills/software-development
./scripts/run-pack-audit.sh --tier routine
```

Expected result:

```text
VERDICT structural: PASS <actual controls>
VERDICT hardening: PASS <actual structural controls>
DOCUMENTATION LINT: <advisory observations>
RESULT: STRUCTURAL CHECKS PASS
Template Consistency Check: 0 mismatches
pytest: all tests passed
```

Routine is the default and has no Live bundle requirement. `check-inventory-counts.py` alone owns canonical version/inventory checks; wording lint is advisory, while real structural/contracts/guard/test failures still block. The runner respects allowed TMPDIR (fallback `$HOME/.hermes/cache/scratch`) and disables bytecode. Fixture isolation—not an OS-temp workaround—keeps simulated guard roots independent of the real operator home.

For an explicit release use `PACK_EVIDENCE_STATE=/absolute/authorized/state bash scripts/run-pack-audit.sh --tier release`. Missing/stale/invalid/wrong-candidate Live bundles fail closed. Bundle integrity is not identity attestation; executed Track B cases and authorized external distribution checks remain separate release obligations. Neither ordinary doc drift nor routine PASS authorizes Live/commercial/production claims, external sync or publication.

## Pre-commit: reuse completed audit / 提交前复用

`bash scripts/run-pack-audit.sh --check` never runs controls or tests. The pack-only hook keeps its authorization check, then uses this check-only path rather than rerunning the audit. 整套审计只由 runner 执行；hook 仅核对，不自动补跑。

A normal audit replaces the prior record with RUNNING before controls. Only a completed aggregate PASS with the candidate unchanged becomes `.hermes/state/pack-audit.json`; failure/interruption cannot reuse the previous PASS. The commit-specific fingerprint excludes the entire root `.hermes/` operational tree equally from worktree and index (including ignored auxiliary commit messages); other source files remain bound even when Git ignores them. This does not change the global Green/review fingerprint contract. The check binds the canonical content fingerprint plus Git-relevant file type/executable mode, root, audit tier and Python/test dependency versions, then compares the actual Git index to the audited content. Record read/check/write transactions share a local advisory lock, so an older completion cannot overwrite a newer RUNNING record. Missing/corrupt/changed records, different environment or partial staging block. Source changes require a new audit; unchanged commits reuse it. Routine cannot substitute for release. 本地记录不是签字、身份认证、正式 L3 或发布验收；候选改变/部分暂存失败时明确提示先审计，不能信旧 PASS。

Install the exact `scripts/pre-commit-hook.sh` into `.git/hooks/pre-commit` only with explicit hook-write authority; changing the source does not update an installed copy. No hooks are disabled or bypassed by this optimization.

## GitHub Actions

The workflow runs on pull requests, pushes to `main`, and manual dispatch. It installs Python/YAML dependencies, then calls `./scripts/run-pack-audit.sh`. That runner owns all pack-local structural/hardening, internal integrity, reference, template, and pytest controls, so CI does not repeat them as separate steps.

## Porting to Another Repo

If the pack is mirrored under `skills/software-development/`, either:

1. copy `.github/workflows/software-skill-pack-audit.yml` and adjust the script path, or
2. use `ci-cd-integration/templates/software-skill-pack-audit.yml` directly.

Do not put credentials in the workflow. The audit is local and needs no secrets.
