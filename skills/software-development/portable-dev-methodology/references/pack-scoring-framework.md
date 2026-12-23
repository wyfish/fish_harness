# Portable Dev Pack — Scoring Framework

Reusable 8-dimension scoring framework for auditing the portable-dev-pack.
Apply this whenever the user asks about pack quality, wants to raise the
score, or after a major version bump.

## Dimensions

| # | Dimension | Max | What It Measures |
|---|-----------|-----|------------------|
| 1 | **Methodology Coverage** | 25 | Completeness of 6-lane + 4-gate documentation in METHODOLOGY.md |
| 2 | **Script Completeness** | 20 | Do scripts cover all methodology gates + operational needs |
| 3 | **Documentation Quality** | 15 | Accuracy of prose counts, bilingual completeness, file tree realism |
| 4 | **Test Coverage** | 15 | Depth of test suite (syntax/help/version vs behavioral/E2E) |
| 5 | **Install Experience** | 10 | install.sh quality: --update, --dry-run, FORCE_UPDATE, auto-discovery |
| 6 | **CI/CD Readiness** | 5 | --json support, ci-integration.md template, actual GHA workflow |
| 7 | **Tool Compatibility** | 5 | Number + quality of tool adapters |
| 8 | **Security/Governance** | 5 | SECURITY.md, CONTRIBUTING.md, CHANGELOG, plugins.json |

Total: 100

## Audit Protocol

1. Count actual scripts: `ls scripts/*.py | wc -l` (exclude shared_defs + test_suite for "functional scripts" count)
2. Count templates, tool adapters, docs
3. Run `python3 scripts/test_suite.py --quick --json` — record pass/fail count
4. Grep ALL prose docs for count mentions and compare to reality
5. Check METHODOLOGY.md section coverage (8 lanes, 5 gates, TDD, delta specs, DB migration, recovery, brownfield, verification scripts table, tool adapters)
6. Check README.zh-CN file tree vs actual installed files
7. Check install.sh for --update, --dry-run, FORCE_UPDATE, auto-discovery
8. Check for .github/workflows/ CI config existence
9. Assign scores per dimension, compute total

## Prose Count Drift — Common Locations

When script count changes (e.g., 13 → 16), check ALL of these:

| File | Pattern to grep |
|------|----------------|
| `AGENTS.md` | `[0-9]+ lightweight Python scripts` |
| `README.md` | `[0-9]+ verification scripts`, `[0-9]+ lightweight`, `all [0-9]+ scripts` |
| `README.zh-CN.md` | `[0-9]+` near script listings |
| `METHODOLOGY.md` | Any script count mentions |
| `METHODOLOGY.zh-CN.md` | Any script count mentions |
| `QUICKSTART.md` | Any script count mentions |
| `QUICKSTART.zh-CN.md` | Any script count mentions |
| `USAGE.md` | Any script count mentions |
| `USAGE.zh-CN.md` | Any script count mentions |
| `CHANGELOG.md` | Version entry script counts |

Also check the **file tree** in README.zh-CN (often only lists a subset).

## Known Pitfalls Discovered in Audits

- **README.zh-CN file tree stales first.** EN README gets the new scripts listed because English docs are the primary target. The ZH file tree in README.zh-CN is a manual copy and frequently lags behind actual installed content. Always verify it after adding scripts.
- **METHODOLOGY.md lags AGENTS.md.** When new verification scripts or tool adapters are added, AGENTS.md gets updated first (it's what AI reads). METHODOLOGY.md must be manually synced for each new section. It is NOT auto-synced.
- **sync-external-docs.py is bounded, not semantic.** It synchronizes structured metrics and detects selected present-tense prose patterns. Arbitrary prose claims still require a targeted sweep across explicitly maintained surfaces.
