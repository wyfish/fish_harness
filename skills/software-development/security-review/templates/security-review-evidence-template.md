# Security Review Evidence Template

Use this template for pre-merge security review, release security sign-off, and audit evidence packs.

```text
Security Review Evidence
artifact_id: SEC-<YYYYMMDD>-<short-id>
reviewer: <agent|human>
scope:
  repo: <repo/path>
  branch_or_commit: <branch|sha>
  diff_basis: <base..head>
  surfaces_changed:
    - <dependency|auth|input|config|infra|secrets|none>

scanner_results:
  dependency_scan:
    command: <pip-audit|npm audit|govulncheck|cargo audit|not-applicable>
    result: PASS | FAIL | NOT RUN | NOT APPLICABLE
    critical_high_findings: <count>
    artifact: <path or pasted summary>
  secret_detection:
    command: <gitleaks|trufflehog|diff regex|not-applicable>
    result: PASS | FAIL | NOT RUN | NOT APPLICABLE
    artifact: <path or pasted summary>
  static_or_semantic_scan:
    command: <semgrep|codeql|manual checklist|not-applicable>
    result: PASS | FAIL | NOT RUN | NOT APPLICABLE
    artifact: <path or pasted summary>

manual_review:
  injection_check: PASS | FAIL | NOT APPLICABLE
  auth_surface: PASS | FAIL | NOT APPLICABLE
  config_infra: PASS | FAIL | NOT APPLICABLE
  data_exposure: PASS | FAIL | NOT APPLICABLE
  multi_tenant_boundary: PASS | FAIL | NOT APPLICABLE

findings:
  blocking:
    - id: <SEC-1>
      severity: critical | high | medium | low
      file_line: <file:line>
      issue: <what is wrong>
      required_fix: <what must change before merge>
  non_blocking:
    - id: <SEC-N>
      severity: medium | low
      note: <risk or follow-up>

waivers:
  - finding_id: <id>
    reason: <why waiver is acceptable>
    expires: <date>
    owner: <human owner>

verdict: PASS | FAIL | CONDITIONAL
next: <merge|fix blockers|rotate secret|run missing scanner|document waiver>
```

Rules:
- Never paste real secrets into this artifact; use `[REDACTED]`.
- A failed secret detection result is always blocking until the exposed credential is rotated and history exposure is handled.
- `NOT RUN` requires a reason; `NOT APPLICABLE` requires a scope explanation.
