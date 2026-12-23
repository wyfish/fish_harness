# Commercial Adoption Checklist

Use this checklist when rolling the software-development workflow pack into a commercial team, client project, or production repository.

## Adoption Scope

```text
team_or_project: <name>
adoption_owner: <person>
start_date: <YYYY-MM-DD>
repository: <URL/path>
primary_product_surface: <API, web app, mobile app, data pipeline, etc.>
regulated_data: <none | PII | PHI | PCI | confidential>
production_status: <pre-production | production | migration | legacy>
```

## Phase 0 — Readiness

- [ ] One adoption owner is assigned.
- [ ] Project has a README with setup and test commands.
- [ ] CI exists or `ci-cd-integration` is scheduled as the first infrastructure task.
- [ ] The team knows the single entry point: `claw-inspired-operator`.
- [ ] `.hermes/state/` policy is chosen: git-tracked, private repo, or excluded with a durable alternate store.
- [ ] Security constraints are known: secrets policy, regulated data, production access rules.

## Phase 1 — Team Training

- [ ] 30-minute onboarding: route classification, gates, evidence, review freshness.
- [ ] Demonstrate one fast task and one lean task.
- [ ] Explain that human review and `dual-review` are complementary.
- [ ] Explain when `incident-response`, `e2e-testing`, and `security-review` are mandatory.
- [ ] Assign an owner for maintaining pack state artifacts.

## Phase 2 — Pilot

Run the pack on one bounded but real feature.

- [ ] Route decision captured.
- [ ] Spec or spec-lite captured.
- [ ] Task plan captured with owners and checks.
- [ ] At least one task uses TDD or carries an explicit waiver.
- [ ] Each task receives acceptance-first, quality-second review.
- [ ] Final verification maps acceptance criteria to evidence.
- [ ] Pilot retrospective records friction, missing templates, and adopted waivers.

## Phase 3 — Production Rollout

- [ ] CI blocks merge on required checks.
- [ ] E2E smoke suite exists for critical user journey, if applicable.
- [ ] Incident response owner and communication channel are known.
- [ ] Runbooks exist for production-critical operations.
- [ ] Release rollback path is documented and rehearsed.
- [ ] Security review is mandatory for auth, payment, data mutation, secrets, and dependency changes.
- [ ] Compliance evidence folder is established if enterprise/regulatory customers exist.

## Phase 4 — Operating Rhythm

- [ ] Weekly review of blocked tasks and stale artifacts.
- [ ] Monthly review of incident/postmortem action items.
- [ ] Quarterly access-control and compliance evidence review.
- [ ] Pack audit runs after skill changes or before major rollout.
- [ ] Adoption owner records process changes in the project docs.

## Adoption Exit Criteria

The pack is commercially adopted when:

- [ ] New work consistently enters through the operator or documented team wrapper.
- [ ] Non-trivial work has spec/plan/review/verification artifacts.
- [ ] Merge-blocking CI exists and is not ignored.
- [ ] Critical paths have E2E or equivalent workflow evidence.
- [ ] Production incidents use the incident packet and postmortem flow.
- [ ] Team members can resume work from `.hermes/state/` without transcript context.
