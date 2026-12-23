# Commercial Operating Policy Templates

Use these lightweight policies when adopting the software-development pack in a commercial team. Copy into `docs/policies/` or your team handbook and customize owners, systems, and retention periods.

## Definition of Done Policy

A work item is done only when:

- accepted scope still matches the approved route/spec/plan
- all implementation tasks have review coverage or an explicit lawful batch verdict
- every acceptance criterion maps to concrete evidence
- skipped or unavailable checks are disclosed
- docs/runbooks/migrations/releases are verified with their own evidence type
- final-verification verdict is COMPLETE

## Review Policy

- Acceptance review runs before quality review.
- Review must cover the current revision; post-review edits invalidate coverage unless remapped.
- Security review is required for merge-boundary work that changes auth, dependency surface, user input, data handling, secrets, CI/CD, infrastructure, or public API behavior.
- Review batching is allowed only when one bounded change set shares one acceptance basis and one truthful keep/rework decision.

## Release Policy

Every production release should preserve:

- release version or change identifier
- approved spec/plan or accepted fast-path basis
- CI evidence
- required review evidence
- security/compliance evidence when applicable
- deployment strategy
- rollback/fallback path
- post-deploy verification
- owner and timestamp

Use `release-management/templates/release-gate-record-template.md` for the release record.

## Incident Policy

- Customer-impacting degradation enters `incident-response` before normal feature routing.
- Mitigation has priority over root-cause perfection.
- Status updates must include current state, customer impact, mitigation, owner, and next update time.
- SEV0/SEV1 and repeated SEV2 require postmortem/action items.
- Incident fixes return to normal workflow after stabilization.

## Compliance Evidence Retention Policy

Retain audit-facing evidence in a stable path such as `docs/evidence/<YYYY-MM>/<change-id>/`:

- acceptance criteria and final evidence matrix
- CI/test/lint/security outputs
- review verdicts and current revision identifiers
- release gate record and rollback plan
- incident/postmortem records when applicable
- data deletion/access-control/audit-log evidence for regulated changes

Recommended retention:

| Evidence | Minimum retention |
|----------|-------------------|
| Routine feature evidence | 90 days or one release cycle |
| Release gate records | 1 year |
| Security/compliance evidence | Contract/regulatory period, usually 1-7 years |
| Incident postmortems | 1 year minimum |
| Audit logs | Compliance-required period |

## Exception Policy

If a gate is waived, record:

- waived gate/check
- reason
- residual risk
- owner
- approver
- expiration or follow-up date

Do not silently waive required review, evidence, security, or release gates.
