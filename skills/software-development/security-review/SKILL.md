---
name: security-review
description: Review code for security vulnerabilities before merge.
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [security, review, scanning, dependencies, secrets, injection, auth]
    related_skills: [dual-review, final-verification, compliance-audit, release-management, data-quality-review]
    allowed-tools: [read_file, terminal, search_files, patch]  # analysis-only — NO write_file
---

# Security Review

## Role

Security review capability. When it is the entire read-only task, enter through the `audit` route (scope → evidence → findings → report). When it reviews an implementation candidate, layer it into the owning lane's independent/quality review; it is not a replacement for `dual-review`.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-do-not-rules.md`
## Enter When

- Pre-merge or pre-release security review
- Dual-review quality pass needs security-specific checks
- New dependency introduced
- Auth or permission logic changed
- User input surfaces modified
- CI/CD pipeline is being set up and needs security scanning
- Periodic security audit of the codebase

## Five Security Dimensions

### 1. Dependency Scanning

Run the narrowest relevant scanner for the project:

**Python:**
```bash
pip-audit                    # check known vulnerabilities in installed packages
pip-audit --requirement requirements.txt
safety check --full-report   # alternative
```

**Node.js:**
```bash
npm audit --audit-level=high
npm audit fix                # auto-fix non-breaking patches
```

**Go:**
```bash
govulncheck ./...
```

**Rust:**
```bash
cargo audit
```

**Decision rules:**
- Critical/CVSS 9+: block merge, fix immediately
- High/CVSS 7-8.9: file issue, fix within 24 hours
- Medium/CVSS 4-6.9: file issue, fix within sprint
- Low/CVSS <4: note, fix when convenient

### 2. Secret Detection

Check that no secrets, keys, or tokens leaked into the diff:

```bash
# Pre-commit check (fastest path)
git diff --cached | grep -iE '(api_key|secret|password|token|private_key|-----BEGIN)'

# Full repo scan with gitleaks (install if needed)
gitleaks detect --source . --verbose

# truffleHog alternative
trufflehog filesystem .
```

**Red flags in diff:**
- `AWS_SECRET_ACCESS_KEY`, `GITHUB_TOKEN`, `DATABASE_URL` with credentials
- JWT secrets, encryption keys, API keys in source
- Private key blocks (`-----BEGIN RSA PRIVATE KEY-----`)
- `.env` files accidentally staged

**If found:** stop review immediately, rotate the exposed credential, remove from git history, then resume review.

### 3. Injection Prevention

Check the changed surfaces for these injection classes:

**SQL Injection:**
- Look for raw string formatting in queries: `f"SELECT * FROM ... WHERE id = {user_input}"`
- Verify parameterized queries or ORM usage for ALL user-controlled inputs
- Check dynamic table/column/group-by names — these often escape ORM protection

**Command Injection:**
- Look for `os.system()`, `subprocess.call(shell=True)`, `exec()`, `eval()`
- Verify user input is never concatenated into shell commands
- Check for `shlex.quote()` or equivalent escaping when shell commands are unavoidable

**XSS (Cross-Site Scripting):**
- Frontend: verify user-generated content rendered with proper escaping (React's JSX is safe by default except `dangerouslySetInnerHTML`)
- Backend HTML templates: check for unescaped interpolation (`{{{ }}}` in Handlebars, `| safe` in Jinja2)
- API responses: verify `Content-Type` headers and X-Content-Type-Options

**Path Traversal:**
- Check file paths built from user input: `os.path.join(base, user_provided_name)`
- Verify `os.path.realpath()` or equivalent normalizes before file access
- Ensure user input cannot escape the intended directory boundary

**Deserialization:**
- Look for `pickle.loads()`, `yaml.load()` (unsafe), `jsonpickle`
- Verify untrusted data is never deserialized with unsafe loaders
- Prefer `json.loads()` or `yaml.safe_load()`

### 4. Auth Surface Review

When auth or permission logic changed:

- [ ] New endpoints checked for authentication middleware
- [ ] Permission checks are server-side (never trust client-side auth checks)
- [ ] Session tokens use secure/HttpOnly/SameSite flags
- [ ] Password/credential changes require current password re-authentication
- [ ] Rate limiting exists on login, password reset, and token endpoints
- [ ] JWT tokens have reasonable expiry and are verified on every request
- [ ] No hardcoded roles or bypass conditions (e.g., `if is_admin or debug_mode`)

### 5. Configuration & Infrastructure

- [ ] Default credentials changed from vendor defaults
- [ ] Debug mode disabled in production config
- [ ] CORS origins are explicit, not wildcard `*`
- [ ] HTTPS enforced (HSTS header, redirect HTTP → HTTPS)
- [ ] Sensitive config read from env vars or secret manager, not hardcoded
- [ ] Error messages do not leak stack traces or internal paths to users

## Review Flow

1. **Pre-scan:** run dependency scanner and secret detector on the diff. Also run the built-in `scripts/security_enforcer.py` for zero-dependency fast checks.
2. **Injection walk:** walk each changed input surface through the 5 injection classes
3. **Auth walk:** if auth/permission files changed, walk the auth checklist
4. **Config walk:** check config changes against the infrastructure checklist
5. **Verdict:** explicit PASS or FAIL for each dimension
6. **Track SLA:** for any findings CRITICAL or HIGH, register with `scripts/vulnerability_sla_tracker.py` to enforce remediation timelines

### Vulnerability SLA Tracking (v2.8)

The pack includes automated SLA tracking for vulnerability remediation. Findings from any scanner can be imported and tracked against severity-based deadlines.

```bash
# Track a single finding with SLA
python3 security-review/scripts/vulnerability_sla_tracker.py add \
    --id CVE-2024-1234 --severity HIGH \
    --package requests --current 2.31.0 --fixed 2.32.0 \
    --file requirements.txt --owner "@sec-team"

# Import from scanner output
pip-audit --format json > audit.json
python3 security-review/scripts/vulnerability_sla_tracker.py import --source pip-audit --file audit.json

# Check SLA compliance (non-zero exit on breach)
python3 security-review/scripts/vulnerability_sla_tracker.py check

# View all open findings with SLA deadlines
python3 security-review/scripts/vulnerability_sla_tracker.py list

# Mark as fixed when remediation is complete
python3 security-review/scripts/vulnerability_sla_tracker.py update \
    --id CVE-2024-1234 --status FIXED --note "Upgraded to requests 2.32.0"

# Generate monthly SLA compliance report
python3 security-review/scripts/vulnerability_sla_tracker.py report --since 2026-01-01
```

**SLA deadlines:**
| Severity | CVSS | Fix within |
|----------|------|------------|
| CRITICAL | 9.0+ | 24 hours |
| HIGH | 7.0-8.9 | 7 days |
| MEDIUM | 4.0-6.9 | 30 days |
| LOW | <4.0 | 90 days or accept risk |

**State machine:** OPEN → ACKNOWLEDGED → IN_PROGRESS → FIXED → VERIFIED. If SLA window expires, status auto-flips to BREACHED on next `check`.

### Periodic Security Scanning CI

Run these checks on a schedule — NOT just on PR merge. Weekly scans catch newly disclosed CVEs in already-merged code. Full GitHub Actions workflow, pre-commit hook configuration, and CI integration: `references/ci-weekly-security-scan.md`.

Quick reference: `vulnerability_sla_tracker.py check` returns non-zero on SLA breach; integrate into your CI pipeline to block releases with overdue fixes.

## Security Enforcer (v2.7 — Built-in, Zero Dependencies)

Before the full security-review, **MUST run** `scripts/security_enforcer.py` as a fast pre-commit gate. Unlike pip-audit/gitleaks which require external tools, this script uses regex-based detection for the most common security issues and runs in any environment.

```bash
# Full source directory scan
python3 scripts/security_enforcer.py --source-dir . --json

# Diff-only scan (pre-commit hook style)
python3 scripts/security_enforcer.py --source-dir . --checks secrets,injection

# Specific check categories
python3 scripts/security_enforcer.py --source-dir . --checks auth,config
```

**Checks categories:**
- `secrets`: AWS keys, GitHub tokens, JWT secrets, hardcoded passwords, DB connection strings
- `injection`: SQL f-strings, os.system(), subprocess shell=True, eval/exec, pickle/yaml deserialization, XSS patterns
- `auth`: debug flag bypass, hardcoded admin, routes without auth decorators
- `config`: CORS wildcard, DEBUG=True, ALLOWED_HOSTS wildcard, insecure cookies

Returns PASS/FAIL/NOT_VERIFIED verdicts. FAIL means blocking findings (HIGH severity). NOT_VERIFIED means a requested dependency scan could not run and must not be treated as a security PASS. MEDIUM severity findings are non-blocking warnings.

## Output

Use the shared base outcome schema. For commercial, audit-facing, or release-bound changes, record evidence with `templates/security-review-evidence-template.md`. Add only the security-local delta:

```text
Security Review: PASS | FAIL

Dependency Scan:   PASS | FAIL | NOT RUN
Secret Detection:  PASS | FAIL | NOT RUN
Injection Check:   PASS | FAIL | NOT APPLICABLE
Auth Surface:      PASS | FAIL | NOT APPLICABLE
Config/Infra:      PASS | FAIL | NOT APPLICABLE

Blocking Issues: <count>
  - <issue description, file, line, severity>

Non-Blocking Notes: <count>
  - <note>
```

## Verdict Rules

- Any FAIL in Dependency Scan (critical/high), Secret Detection, or Injection Check → overall FAIL, block merge
- Auth Surface or Config/Infra FAIL → overall FAIL if changes touch those surfaces
- NOT RUN is acceptable only when the dimension does not apply to the change (e.g., no new deps → NOT RUN for dependency scan)
- NOT APPLICABLE is for injection/auth/config when the diff surface has no relevant code

## Pitfalls

1. **Assuming a clean npm audit/pip-audit means the code is secure.** Dependency scanning catches known CVEs in third-party code. It does not catch injection vulnerabilities, broken auth, or misconfigurations in YOUR code. Always run the full five dimensions, not just the scanner.

2. **Trusting client-side validation as a security boundary.** `if (!isAdmin) { redirect('/') }` in JavaScript is not security. The server must independently verify every permission. Client-side checks are UX, not security.

3. **Fixing a secret leak by just removing the file from the current commit.** The secret is still in git history. After removing the file, you must: rotate the credential immediately, rewrite git history (git filter-branch or BFG), and verify the secret no longer appears in any branch or tag.

## Do Not

- Let a PASS on four dimensions hide a FAIL on the fifth
- Treat `npm audit fix` or `pip-audit --fix` as always safe — breaking changes exist

> Cross-cutting rules (skip-gates, static-over-runtime): see [shared-do-not-rules.md](../workflow-shared-references/references/shared-do-not-rules.md) (§1, §5).

## Templates

- `templates/vulnerability-sla-template.md`: SLA record template for HIGH/CRITICAL findings. Validated by `security_enforcer.py --deps --sla`.