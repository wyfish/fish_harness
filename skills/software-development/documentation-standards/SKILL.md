---
name: documentation-standards
description: "Write or review docs: API docs, ADRs, READMEs, runbooks."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [documentation, adr, api-docs, readme, runbook, standards]
    related_skills: [dual-review, final-verification, task-planning, incident-response]
---

# Documentation Standards

## Role

Documentation authoring and review standards. Use when a task requires documentation output, or when reviewing docs during `dual-review`. Does not replace `final-verification` — it defines what "docs are done" means.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Writing or updating API documentation
- Creating an Architecture Decision Record (ADR)
- Writing or reviewing a README
- Documenting operational procedures (runbooks)
- A task in the plan has `task_type: docs` or `verification` with documentation evidence required
- Final verification needs to confirm "docs are updated" as an acceptance criterion

## Five Document Types

### 1. README

Every repository must have a README.md covering:

```markdown
# Project Name

One-sentence description of what this project does.

## Quick Start

# Copy-paste commands that get a new developer running in <5 minutes:
git clone ...
cd project
pip install -e ".[dev]"
pytest

## Example Usage

# Minimal working example:
from project import Thing
thing = Thing()
thing.do()

## Development

# How to set up a dev environment, run tests, lint:
pip install -e ".[dev]"
pytest
ruff check .

## Architecture

# Optional: link to ARCHITECTURE.md or a 3-bullet summary

## License

MIT
```

**Review checklist:**
- [ ] Can a new developer clone and run tests in <5 minutes using only the README?
- [ ] Are all commands copy-pasteable (no placeholders like `<your-token>`)?
- [ ] Is the one-sentence description understandable to someone who doesn't know the project?

### 2. Architecture Decision Record (ADR)

Store in `docs/adr/` with sequential numbering: `0001-use-postgres-for-persistence.md`.

Template:

```markdown
# ADR-0001: Use PostgreSQL for Persistence

## Status

Accepted | Proposed | Deprecated | Superseded by [ADR-0005](0005-use-clickhouse-for-analytics.md)

## Context

We need a relational database for user data, orders, and inventory.
The team has PostgreSQL experience. MySQL was considered but rejected
due to weaker JSONB support and less mature migration tooling in our stack.

## Decision

Use PostgreSQL 16 as the primary application database.

## Consequences

- Positive: team already knows PostgreSQL; JSONB covers our semi-structured data needs
- Positive: strong Alembic/SQLAlchemy integration
- Negative: single database means analytics queries compete with OLTP traffic (mitigation: separate read replica for analytics, revisit in 6 months)
- Negative: hosting cost ~$200/month more than MySQL on our cloud provider
```

**Rules:**
- One decision per ADR. Don't bundle.
- Always include Status, Context, Decision, Consequences.
- If a decision is reversed, mark the old ADR as `Superseded by` and link the new one.
- Number sequentially. Never renumber — gaps are fine for deleted/superseded ADRs.

### 3. API Documentation

For HTTP APIs, document every endpoint:

```markdown
## POST /api/v1/orders

Create a new order.

### Request

`POST /api/v1/orders`

```json
{
  "items": [
    {"product_id": "prod_123", "quantity": 2}
  ],
  "shipping_address_id": "addr_456"
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| items | array | yes | List of order items |
| items[].product_id | string | yes | Product identifier |
| items[].quantity | integer | yes | Quantity, min 1, max 999 |
| shipping_address_id | string | yes | Address ID from GET /api/v1/addresses |

### Response

`201 Created`

```json
{
  "order_id": "ord_789",
  "status": "pending",
  "total": 42.00,
  "created_at": "2025-06-15T10:30:00Z"
}
```

### Errors

| Status | Code | Description |
|--------|------|-------------|
| 400 | INVALID_QUANTITY | quantity must be between 1 and 999 |
| 404 | PRODUCT_NOT_FOUND | One or more product_ids do not exist |
| 409 | DUPLICATE_ORDER | Idempotency key already used |
```

**Review checklist:**
- [ ] Every endpoint has a request example and a success response example
- [ ] Every field has type, required/optional, and description
- [ ] Error responses are documented with machine-readable error codes
- [ ] Authentication requirements stated (header, token format)
- [ ] Rate limits documented if applicable

### 4. Runbook

For operational procedures, store in `docs/runbooks/`. Template:

```markdown
# Runbook: Database Failover

## Runbook Trigger Conditions
- Primary database is unreachable for >2 minutes
- Cloud provider reports a database outage

## Prerequisites
- Access to cloud console (admin role)
- VPN connection to production network
- On-call pager number: +1-555-DB-HELP

## Steps

1. Confirm the outage is real (not a monitoring false alarm):
   ```bash
   pg_isready -h primary-db.example.com -p 5432
   ```

2. If unreachable, initiate failover in cloud console:
   - AWS RDS: "Reboot with failover"
   - Cloud SQL: "Failover"

3. Verify new primary is accepting connections:
   ```bash
   pg_isready -h primary-db.example.com -p 5432
   psql -h primary-db.example.com -c "SELECT 1"
   ```

4. Restart application servers to pick up new connection:
   ```bash
   kubectl rollout restart deployment/myapp
   ```

5. Verify application health:
   ```bash
   curl -s https://api.example.com/health | jq .status
   # Expected: "ok"
   ```

## Rollback
Not applicable — failover is one-way. If the new primary is unhealthy,
fail over to the replica.

## Verification
- [ ] Application health endpoint returns 200
- [ ] Error rate dashboard is stable
- [ ] Customer-facing service is responsive
```

**Review checklist:**
- [ ] Every step is a concrete command or click action, not prose
- [ ] Prerequisites list real permissions, tools, and contacts
- [ ] Failure at each step has a clear next action
- [ ] Verification steps are specific and measurable

### 5. Inline Code Documentation

For Python:

```python
def process_payment(
    amount: Decimal,
    currency: str,
    idempotency_key: str,
) -> PaymentResult:
    """Charge a payment method and return the result.

    This function is idempotent: calling it twice with the same
    idempotency_key returns the original result, not a duplicate charge.

    Args:
        amount: The amount to charge. Must be positive.
        currency: ISO 4217 currency code (e.g., "USD").
        idempotency_key: Unique client-generated key. Max 64 chars.

    Returns:
        PaymentResult with status and transaction ID.

    Raises:
        ValueError: If amount is not positive.
        DuplicateChargeError: If idempotency_key was already used with
            a different amount.
    """
```

**Rules:**
- Every public function/method has a docstring
- Docstring describes *why* and edge cases, not *what* (the code already says what)
- Args and Returns documented for functions with >2 parameters
- Raises documented for all non-obvious exceptions

## Documentation Review Checklist (for dual-review)

When a task includes documentation, the quality review must check:

- [ ] README: new developer can start in <5 minutes
- [ ] ADR: Status, Context, Decision, Consequences all present; one decision per ADR
- [ ] API docs: all endpoints have request/response examples and error codes
- [ ] Runbook: every step is a command; prerequisites include real permissions
- [ ] Inline docs: public functions have docstrings; Raises documented
- [ ] Generated documentation templates are updated alongside checked-in README/runbook text
- [ ] CLI syntax lists every supported migration/recovery flag and matches `--help`
- [ ] Safety claims cover both update and destructive cleanup paths with matching fail-closed rules
- [ ] Capability maturity is explicit: installed/discoverable/executable is not silently presented as enabled/enforced
- [ ] Candidate evidence is not presented as release evidence unless tied to an exact commit/tag/artifact

For lifecycle tooling (installers, migrators, profile/project generators, uninstallers), perform a **surface sweep**, not a README-only edit. At minimum inspect: primary and translated READMEs, generated in-project README/help templates, changelog, security policy, release checklist, CI/release gate records, distribution metadata, and maintained external mirrors. Run behavior tests after template edits because generated documentation often lives inside executable shell/Python source and can break quoting or syntax.

For compatibility claims, use `references/compatibility-claim-audit.md`: build a claim-to-fixture matrix, verify each named character class independently, record the actual shell interpreter/version, and check generated-doc candidate lineage. Aggregate suite PASS does not prove a dimension whose fixture is absent.

For the broader claim-to-evidence and candidate-freshness workflow, use `references/evidence-bound-documentation-claims.md`. It covers lifecycle-path separation (update versus uninstall), destructive postcondition checks, bilingual/generated-surface synchronization, installed→enforced maturity wording, and the rule that any later tracked edit—including documentation-only edits—invalidates an earlier candidate verdict until reverified.

## Pitfalls

1. **Treating docs as "nice to have" and shipping without them.** Undocumented features are incomplete features. The acceptance criterion "docs updated" means the feature isn't done until docs exist.

2. **Writing docs that can't be verified.** "Set up the database" vs "Run `createdb myapp && alembic upgrade head`". Runbooks must be copy-pasteable.

3. **ADR without Consequences.** The most valuable part of an ADR is what we're accepting by making this decision. Don't skip it.

4. **README that assumes prior knowledge.** Test by handing it to someone who has never seen the project. If they can't start in 5 minutes, the README is incomplete.

5. **API docs without error responses.** The happy path is 20% of what callers need. Error responses and their codes are the other 80%.

6. **Updating only the top-level README.** Installers and generators often embed help text or generate a local README; release checklists, security docs, translated docs, and external mirrors can preserve stale behavior claims. Sweep all maintained surfaces and verify them after edits.

7. **Conflating capability with enforcement or verification with release.** Say exactly whether a facility is installed, discoverable, executable, enabled, and enforced. Likewise, a tested dirty working tree is a candidate—not a release commit, tag, signed artifact, protected-CI result, SBOM, or support commitment.

8. **Using a generic Markdown link checker on code literals.** Backticked names such as `AGENTS.md` may describe an intentionally absent generated control rather than a repository link. Validate actual Markdown links and explicitly declared local document references; do not flag every backticked `.md` token as missing.

## Do Not

- Accept "docs updated" as an acceptance criterion without specifying which doc type
- Write prose-only runbooks — every instruction must be a command
- Skip Consequences in ADRs because they're "obvious"
- Let API docs fall out of sync with the code for more than one release