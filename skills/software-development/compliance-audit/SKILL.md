---
name: compliance-audit
description: "Use when auditing for regulatory compliance (SOC2, GDPR, HIPAA)."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [compliance, audit, soc2, gdpr, hipaa, data-privacy, audit-trail]
    related_skills: [security-review, observability-standards, documentation-standards, release-management]
---

# Compliance Audit

## Role

Compliance audit capability. For a read-only assessment, use it inside the `audit` route (scope → evidence → findings → report); findings that need changes create separately classified implementation work. For implementation work, use normal routing and layer compliance evidence into its required reviews and verification. Builds on `security-review` and `observability-standards` — compliance is security + evidence + process.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Preparing for SOC2 Type II, GDPR, HIPAA, or PCI DSS audit
- Implementing data retention or deletion policies
- Reviewing access control for compliance
- Setting up audit logging for regulated systems
- Customer or enterprise prospect requests a security questionnaire

## Five Compliance Dimensions

### 1. Data Handling

Map every data store and classify the data:

```
Data Inventory
==============
| Store | Data Type | Classification | Retention | Deletion |
|-------|-----------|---------------|-----------|----------|
| PostgreSQL users table | email, name, bcrypt hash | PII | Account lifetime + 30 days | Hard delete |
| S3 order-exports | order details, shipping address | PII | 90 days | Lifecycle policy |
| Redis sessions | session tokens | Session | 24 hours | TTL expiry |
| CloudWatch logs | request paths, user IDs | PII (if user ID in path) | 30 days | Log retention policy |
```

**Required for each data store:**
- Classification: PII / PHI / PCI / Confidential / Public
- Encryption at rest: yes/no/how
- Encryption in transit: TLS version
- Access control: who can read/write
- Retention policy: how long, what happens after
- Deletion procedure: exact commands or automated policy

### 2. Access Control

Review who can do what:

```
Access Matrix
=============
| Role | Users table | Orders table | Admin panel | Production SSH |
|------|-------------|--------------|-------------|----------------|
| Developer | Read (staging only) | Read (staging) | No access | No access |
| On-call | Read (production, break-glass) | Read (production) | No access | Yes (break-glass, audited) |
| Admin | Read/Write | Read/Write | Full access | No access |
| Support | Read (masked PII) | Read | Limited | No access |
| CI/CD pipeline | Read/Write (migrations) | Read/Write (migrations) | No access | No access |
```

**Required:**
- Principle of least privilege enforced
- Production access is break-glass with audit log
- No shared accounts or default credentials
- Access reviewed quarterly (remove ex-employees, stale roles)
- Multi-factor authentication on all human accounts

### 3. Audit Trail

Every significant action must be logged with these fields:

```json
{
  "timestamp": "2025-06-15T10:30:00.123Z",
  "actor": "user:alice@example.com",
  "action": "order.created",
  "resource": "order:ord_789",
  "ip_address": "203.0.113.42",
  "user_agent": "Mozilla/5.0 ...",
  "changes": {
    "status": ["pending", "confirmed"]
  },
  "reason": "Payment confirmed via Stripe webhook"
}
```

**Required audit events:**
- Authentication (login, logout, failed login, password change, MFA change)
- Authorization changes (role grant, permission change, access revocation)
- Data mutations (create, update, delete) on regulated data
- Admin actions (any action from an admin role)
- Configuration changes (feature flag toggle, env var change)
- Data exports or bulk reads

**Audit log requirements:**
- Immutable: append-only, no edits or deletes
- Tamper-evident: checksums or blockchain-style chaining
- Retained for compliance period (SOC2: 1 year minimum, GDPR: varies)
- Searchable: by actor, action, resource, time range
- Exportable: for auditor review

### 4. Change Management

Every production change must be traceable:

```
Change Record: Deploy v1.3.0
=============================
Change ID: CHG-2025-0615-001
Requested by: @alice
Approved by: @bob (tech lead)
PR: #142
CI run: https://github.com/org/repo/actions/runs/12345
Security review: PASS (security-review #2025-0615)
Database migration: 003_add_user_timezone (tested forward/reverse)
Deploy time: 2025-06-15 10:30 UTC
Deploy method: Blue-green, switched at 10:32 UTC
Post-deploy verification: All health checks green
Rollback available: Yes (switch back to blue)
```

**Required for every deploy:**
- Change ticket or PR linked
- Approver identified
- Security review verdict
- Database migration verified
- Deploy method documented
- Post-deploy verification completed
- Rollback path documented

### 5. Vendor & Dependency Management

```
Vendor Inventory
================
| Vendor | Service | Data Shared | DPA Signed | SOC2 Report | Review Date |
|--------|---------|-------------|------------|-------------|-------------|
| AWS | Cloud hosting | PII (encrypted at rest) | Yes | SOC2 Type II | 2025-03-15 |
| Stripe | Payment processing | Payment tokens only | Yes | SOC2 Type II | 2025-04-01 |
| Sentry | Error tracking | Stack traces (no PII) | Yes | SOC2 Type II | 2025-02-10 |
```

**Required:**
- Data Processing Agreement (DPA) for every vendor that touches PII
- Annual review of vendor security posture (SOC2 report, penetration test)
- Dependency inventory with versions and vulnerability status
- Process for removing a vendor and purging their data access

## Framework Mappings

### SOC2 Trust Service Criteria Mapping

| TSC | Pack Coverage |
|-----|---------------|
| CC1 (Control Environment) | team-coordination, claw-inspired-operator |
| CC2 (Communication) | team-coordination, documentation-standards |
| CC3 (Risk Assessment) | security-review (CVSS classification), design-spec (risk/tradeoffs) |
| CC4 (Monitoring) | observability-standards, release-management (post-deploy verification) |
| CC5 (Control Activities) | dual-review, final-verification, ci-cd-integration |
| CC6 (Logical Access) | security-review (auth surface), compliance-audit (access matrix) |
| CC7 (System Operations) | release-management, database-migration |
| CC8 (Change Management) | compliance-audit (change management section) |
| CC9 (Risk Mitigation) | security-review (dependency scanning), performance-testing |

### GDPR Data Subject Rights Checklist

| Right | How to Fulfill |
|-------|---------------|
| Right of Access | Export user data endpoint, documented in runbook |
| Right to Rectification | User settings page or support process |
| Right to Erasure | Hard-delete procedure with cascade verification |
| Right to Restriction | Feature flag "processing_restricted" per user |
| Right to Portability | Machine-readable export (JSON/CSV) |
| Right to Object | Opt-out mechanism, documented in privacy policy |

**72-hour breach notification:** If PII is exposed, notify the supervisory authority within 72 hours. Have the notification template ready before you need it.

## Audit Preparation Checklist

Before an external audit:

- [ ] Data inventory is current and accurate
- [ ] Access matrix reviewed and de-provisioned stale accounts
- [ ] Audit logs are immutable, searchable, and complete for the audit period
- [ ] Change records exist for every production deploy in the audit period
- [ ] Vendor DPAs are signed and current
- [ ] Vulnerability scan results are available and remediated
- [ ] Incident response runbook is tested and current
- [ ] Business continuity / disaster recovery plan is tested
- [ ] Employee security training records are current
- [ ] Penetration test report is available and findings are remediated

## Commercial Evidence Pack

When preparing for enterprise customers, investor diligence, or external audit evidence requests, produce `templates/commercial-evidence-pack-template.md` rather than sending loose screenshots or chat summaries. For internal operating rules, copy `templates/commercial-operating-policy-templates.md` into the team's handbook and customize owners, retention periods, and exception policy.

Minimum evidence pack contents:
- scope and confidentiality classification
- change evidence: spec, plan, PRs/commits, CI, release, rollback
- quality evidence: tests, E2E, performance/contract checks, final-verification matrix
- security/compliance evidence: security review, secret/dependency scans, access-control impact, audit log coverage
- operational evidence: observability, runbook, incident channel, post-deploy checks
- exceptions with owner, due date, and approver

## Pitfalls

1. **Treating compliance as a one-time audit instead of continuous practice.** SOC2 Type II requires evidence that controls worked over a period (usually 6-12 months). You can't cram for it.

2. **Audit logs that are just INFO-level application logs.** Audit logs must be a separate, immutable stream with structured fields. Regular logs can be rotated or lost; audit logs must survive.

3. **Not testing the deletion procedure.** "We can delete user data" is not the same as having a tested, verified deletion procedure that actually cascades through all data stores.

4. **Shared developer accounts for production access.** Every production action must be attributable to an individual. "The dev team" is not an actor.

5. **Assuming your cloud provider handles all compliance.** AWS is SOC2 compliant; your application running on AWS is not automatically compliant. You own the application-layer controls.

## Do Not

- Start compliance work the week before an audit
- Store PII in logs (user IDs in URLs, email addresses in error messages)
- Let audit log retention be shorter than the compliance-required period
- Grant production access without an audit trail
- Assume "we're too small to need compliance" if you have enterprise customers asking for it