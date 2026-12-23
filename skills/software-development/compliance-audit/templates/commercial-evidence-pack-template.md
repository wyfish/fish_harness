# Commercial Evidence Pack Template

Use this template when a customer, auditor, investor, or internal risk team asks for proof that a software delivery process is controlled.

```text
Commercial Evidence Pack
pack_id: CEP-<YYYYMMDD>-<project>
project: <name>
release_or_scope: <version, PR range, feature, audit period>
prepared_by: <person/agent>
prepared_at: <timestamp + timezone>
confidentiality: internal | customer-confidential | audit-confidential
```

## 1. Scope

- Product/system:
- Repository:
- Release / feature / audit period:
- In-scope services:
- Out-of-scope services:
- Regulated data classification:

## 2. Change Evidence

| Item | Artifact |
|---|---|
| Approved spec/design | <path or URL> |
| Task plan | <path or URL> |
| PRs / commits | <links or SHAs> |
| CI runs | <links> |
| Release record | <path or URL> |
| Rollback plan | <path or URL> |

## 3. Quality Evidence

| Control | Evidence | Status |
|---|---|---|
| Unit/integration tests | <command output or CI link> | PASS / FAIL |
| E2E smoke/regression | <trace/report/screenshot> | PASS / FAIL / N/A |
| Performance/SLO check | <report> | PASS / FAIL / N/A |
| Contract/API compatibility | <report> | PASS / FAIL / N/A |
| Final verification matrix | <path> | PASS / FAIL |

## 4. Security and Compliance Evidence

| Control | Evidence | Status |
|---|---|---|
| Security review | <security-review output> | PASS / FAIL |
| Secret scan | <tool output> | PASS / FAIL |
| Dependency scan | <tool output> | PASS / FAIL |
| Access control impact | <none / review path> | PASS / N/A |
| Audit log coverage | <query/result path> | PASS / FAIL / N/A |
| Data retention/deletion impact | <review path> | PASS / N/A |

## 5. Operational Evidence

| Control | Evidence | Status |
|---|---|---|
| Observability exists | <dashboard/alert/runbook links> | PASS / FAIL |
| Incident owner/channel known | <link or record> | PASS / FAIL |
| Runbook updated | <path> | PASS / N/A |
| Post-deploy verification | <metrics/logs/checks> | PASS / FAIL |

## 6. Exceptions and Residual Risk

| Exception | Severity | Owner | Due Date | Accepted By |
|---|---|---|---|---|
| <gap> | low/medium/high | <owner> | <date> | <approver> |

## 7. Sign-off

```text
engineering_owner: <name/date>
security_owner: <name/date or N/A>
operations_owner: <name/date or N/A>
compliance_owner: <name/date or N/A>
customer_delivery_owner: <name/date or N/A>
```
