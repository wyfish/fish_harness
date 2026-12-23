---
name: ci-cd-integration
description: "CI/CD setup, pipeline config, wiring tests into CI."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ci, cd, pipeline, github-actions, gitlab-ci, testing, automation]
    related_skills: [security-review, test-driven-development, final-verification, e2e-testing]
---

# CI/CD Integration

## Role

CI/CD setup and maintenance helper. Use when wiring automated quality checks into the project pipeline. Does not replace `test-driven-development` or `security-review` — it automates their execution.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-do-not-rules.md`
## Enter When

- Setting up CI for a new project or repository
- Adding automated tests, lint, or security scans to an existing pipeline
- Diagnosing a CI failure that reproduces locally but not in CI (or vice versa)
- Configuring pre-commit hooks for local quality gates
- Adding deployment/staging automation

## Pipeline Minimums

Every project should have these automated checks on every push/PR:

| Gate | Tool (Python) | Tool (Node.js) | Tool (Go) | Tool (Rust) |
|------|--------------|----------------|-----------|-------------|
| Format | `ruff format --check` | `prettier --check` | `gofmt -l` | `cargo fmt --check` |
| Lint | `ruff check` | `eslint` | `golangci-lint run` | `cargo clippy -- -D warnings` |
| Type | `mypy` | `tsc --noEmit` | (built-in) | (built-in) |
| Test | `pytest` | `vitest` / `jest` | `go test ./...` | `cargo test` |
| Security | `pip-audit` | `npm audit` | `govulncheck ./...` | `cargo audit` |
| Build | `python -m build` | `npm run build` | `go build ./...` | `cargo build --release` |

Run format and lint first — fast feedback. Tests next. Security and build last.

## GitHub Actions Template

Place at `.github/workflows/ci.yml`:

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  quality:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12"]

    steps:
      - uses: actions/checkout@v4

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip

      - name: Install dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -e ".[dev,test]"

      - name: Format check
        run: ruff format --check .

      - name: Lint
        run: ruff check .

      - name: Type check
        run: mypy src/

      - name: Test
        run: pytest -v --tb=short

      - name: Security scan
        run: pip-audit

  build:
    runs-on: ubuntu-latest
    needs: quality
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install build && python -m build
```

**Key decisions:**
- `matrix` for multi-version testing — always test oldest and newest supported versions
- `needs: quality` on build job — don't waste CI minutes on build if tests fail
- `cache: pip` — cut install time by 60-80%
- `ruff` over `flake8` + `isort` + `black` — one tool, 10-100x faster

## Workflow-Pack Audit CI Template

When this software-development skill pack is edited in a repository, wire the pack audit into CI using `templates/software-skill-pack-audit.yml`. It runs the commercial hardening audit script and blocks regressions in:
- frontmatter and version consistency
- stale `related_skills`
- shared reference index drift
- operator dispatch reachability
- mandatory section presence
- malformed tables, missing support files, poisoned stubs, and title drift

**Full pack CI workflow** — `.github/workflows/software-skill-pack-audit.yml` is the maintained workflow; `templates/pack-ci-workflow.md` explains its configured CI shape, not a hosted run. Install `pyyaml pytest markdown-it-py`: the existing bilingual coverage test imports `markdown_it`. Each Python 3.10–3.13 × Ubuntu 22.04/macOS 14 matrix job invokes the single owning `run-pack-audit.sh` once. The workflow binds the runner's supported versioned PATH names to the setup-python matrix interpreter; it does not assume a new runner CLI or environment option. The runner owns structural/hardening, internal-integrity, reference, template, pytest, capability-matrix, ordinary Multi-Agent and live-E2E freshness checks. Do not append those controls again; keep compilation separate only while it is not owned by the current runner. The legal release-surface step is unchanged. External-document checks run only in a release workspace where the explicitly controlled `ai_tools` paths exist. Reconcile template excerpts with the maintained workflow after owner interfaces stabilize; configured matrix targets and local fixtures are not hosted CI results.

The pack-only pre-commit hook checks an existing complete audit with `bash scripts/run-pack-audit.sh --check`; it never reruns controls. Match the audited candidate and actual Git index, including file type/executable mode and `GIT_INDEX_FILE`. Serialize completion-record read/check/write to prevent older runs overwriting a newer RUNNING record; missing, failed, interrupted or changed evidence blocks rather than auto-runs tests. A source edit does not update an installed hook: verify the explicitly authorized installation separately. This local reuse is not L3, identity or release sign-off.

This is the commercial-readiness bridge from “manual audit after edits” to “auditable release process.” When editing this local pack tree, the workflow has also been installed at `.github/workflows/software-skill-pack-audit.yml`; run `./scripts/run-pack-audit.sh` locally. See `./docs/ci-audit-workflow.md`.

## GitLab CI Template

Place at `.gitlab-ci.yml`:

```yaml
stages:
  - quality
  - build

variables:
  PIP_CACHE_DIR: "$CI_PROJECT_DIR/.cache/pip"

quality:
  stage: quality
  image: python:3.12
  cache:
    paths:
      - .cache/pip
  before_script:
    - pip install -e ".[dev,test]"
  script:
    - ruff format --check .
    - ruff check .
    - mypy src/
    - pytest -v --tb=short
    - pip-audit

build:
  stage: build
  image: python:3.12
  needs: [quality]
  script:
    - pip install build
    - python -m build
  artifacts:
    paths:
      - dist/
```

## Pre-Commit Hooks

Install and configure for local fast-fail:

```bash
pip install pre-commit
```

`.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.5.0
    hooks:
      - id: ruff-format
      - id: ruff
        args: [--fix]

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.6.0
    hooks:
      - id: check-yaml
      - id: check-toml
      - id: check-json
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: detect-private-key       # catches accidental key commits
      - id: check-added-large-files
        args: [--maxkb=500]

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.10.0
    hooks:
      - id: mypy
        args: [--ignore-missing-imports]
```

Install hooks:
```bash
pre-commit install                  # runs on git commit
pre-commit install --hook-type pre-push  # runs on git push (heavier checks)
pre-commit run --all-files          # run manually on everything
```

## CI Debugging

When CI fails but local passes:

1. **Environment mismatch:** compare Python/Node version, OS. CI is usually ubuntu-latest; your local may be macOS.
2. **Missing env vars:** CI may not have secrets configured. Check `Settings → Secrets and variables → Actions`.
3. **Cache poison:** delete CI cache and rerun.
4. **File casing:** Linux is case-sensitive, macOS typically isn't. `import Foo` works on Mac, fails on CI.
5. **Ordering dependence:** test that passes due to leftover state from a previous test. Run with `--random-order` or `--shuffle` to detect.
6. **Timeout:** CI runners are slower. Increase test timeouts or split slow tests with `--durations=10`.

## Pipeline Design Rules

- Fast gates first: format → lint → test → security → build
- Fail fast: if format fails, don't run tests
- Parallelize: use `strategy.matrix` for independent jobs (multi-version, multi-OS)
- Cache aggressively: pip cache, npm cache, go module cache, cargo cache
- Keep pipeline under 10 minutes for fast feedback; split long-running tests into a separate workflow

## Pack Health: Shared-Reference Integrity Check

When this pack's shared references (`workflow-shared-references/references/`) are edited, renamed, or reorganized, run the canonical pack-local audit:
```bash
# from the pack root
./scripts/run-pack-audit.sh
```
This validates cross-reference consistency along with all other runner-owned controls once. For teams actively editing the pack, consider adding it to a weekly cron or pre-release checklist. A stale shared-reference file silently degrades all dependent skills without loud failures — periodic audit is the only defense.

## Pitfalls

1. **Letting a red CI stay red.** A failing CI pipeline that everyone ignores trains the team to ignore CI. If a failure is a flaky test, fix or quarantine the test. If it's a real failure, fix it. Never let CI stay red for more than one working day.

2. **Not pinning versions in CI.** `ubuntu-latest` and `actions/setup-python@v5` without a pinned Python version means your CI environment can change underneath you. Pin major versions: `python-version: "3.12"`, `ubuntu-22.04`.

3. **Running npm audit fix --force in CI.** `--force` applies breaking changes. A CI pipeline that auto-applies breaking dependency changes is more dangerous than one that reports vulnerabilities and lets a human decide.

## Do Not

- Run `npm audit fix --force` or `pip install --upgrade` blindly in CI
- Use `ubuntu-latest` without pinning the Python/Node version — drift will break your pipeline silently

> Cross-cutting rules (skip-gates, commit-secrets, completion-without-evidence): see [shared-do-not-rules.md](../workflow-shared-references/references/shared-do-not-rules.md) (§1, §2, §4).