# File Architecture — portable-dev-pack

Migrated from SKILL.md (2026-07-28).

```
portable-dev-pack/
├── AGENTS.md                   # Universal AI rules (auto-read by most tools)
├── ENTERPRISE.md               # Enterprise deployment: teams, multi-agent, CI/CD, compliance
├── METHODOLOGY.md              # Full reference (EN + ZH)
├── QUICKSTART.md               # 5-minute guide (EN + ZH)
├── README.md                   # Usage guide (EN + ZH)
├── CHANGELOG.md                # Version history
├── CONTRIBUTING.md             # Contribution guide
├── SECURITY.md                 # Security policy
├── plugins.json                # Plugin manifest
├── portable                    # Unified CLI (installed to project root)
├── manifest.yaml               # Canonical count source (single source of truth)
├── tools/                      # 9 tool adapters (7 core 9.4-9.9 + 2 IDE 8.4-9.0)
├── templates/                  # 16 templates
└── scripts/                    # 30 .py files total (27 functional + shared_defs + test_suite + sync-counts)
    ├── shared_defs.py          # Single source of truth (imported by all, includes verify_test_evidence())
    ├── install.sh              # One-command installer (--migrate, --split, --update)
    ├── test_suite.py           # Self-test suite (--quick, --changed, --json, --e2e)
    ├── sync-counts.py          # Count integrity: scan filesystem + docs, report/fix drift
    ├── workflow-watchdog.py    # Cron watchdog: detect git commits bypassing workflow (.state/ artifacts)
    ├── gate-enforce.py         # Gate enforcement (CI / explicit) + anti-fabrication (verify_test_evidence)
    ├── gate-watch.py           # File watcher: auto-verify on .state/ changes
    ├── context-pack.py         # Pack .state/ for paste-into-API workflows
    ├── split-rules.py          # Split AGENTS.md for size-limited tools
    ├── state-backup.py         # Snapshot/restore .state/ for sandbox recovery
    ├── audit-chain.py          # SHA-256 tamper-evident audit log (SOC2)
    ├── compliance-report.py    # Auto-generated SOC2/ISO 27001 reports
    ├── depend-audit.py         # Dependency CVE scan via OSV.dev API
    ├── mobile-gate-check.py    # Mobile gate: platform fields, accessibility, force-unwrap
    ├── build-verify.py         # APK/IPA signing + size tracking
    ├── miniprogram-gate-check.py # Mini program gate: spec, release, code, size
    └── ... (12 other functional scripts)
```
