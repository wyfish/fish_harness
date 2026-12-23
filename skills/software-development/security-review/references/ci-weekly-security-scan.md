# CI Weekly Security Scan — GitHub Actions

Run these checks on a schedule — NOT just on PR merge. Weekly scans catch newly disclosed CVEs in already-merged code.

```yaml
name: Weekly Security Scan
on:
  schedule:
    - cron: '0 6 * * 1'  # Every Monday 6 AM UTC
  workflow_dispatch:       # Manual trigger

jobs:
  security-scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.12'

      - name: Install dependencies
        run: |
          pip install pip-audit safety
          pip install -r requirements.txt

      - name: Dependency audit
        run: |
          pip-audit --format json > audit.json || true
          python3 security-review/scripts/vulnerability_sla_tracker.py import --source pip-audit --file audit.json

      - name: Secret scan
        run: |
          curl -sSfL https://github.com/gitleaks/gitleaks/releases/download/v8.18.0/gitleaks_8.18.0_linux_amd64.tar.gz | tar xz
          ./gitleaks detect --source . --verbose --report-format json --report-path gitleaks.json || true

      - name: Security enforcer
        run: python3 security-review/scripts/security_enforcer.py --source-dir . --json

      - name: SLA compliance check
        run: |
          python3 security-review/scripts/vulnerability_sla_tracker.py check
          # Non-zero exit if SLA breaches exist

      - name: Notify on breach
        if: failure()
        run: |
          echo "⚠️ Security SLA breach detected. Check vulnerability_sla.json for details."
```

## Pre-commit Hook

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: security-enforcer
        name: Security Enforcer
        entry: python3 security-review/scripts/security_enforcer.py --source-dir . --checks secrets,injection
        language: system
        pass_filenames: false
        always_run: true
```
