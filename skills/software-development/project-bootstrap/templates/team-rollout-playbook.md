# Team Rollout Playbook

Use this playbook to introduce the workflow pack to a team without overwhelming them.

## 30-Minute Rollout Agenda

1. **0-5 min: Why the pack exists**
   - Reduce skipped design/review/verification steps.
   - Preserve evidence so work can resume across sessions and people.
   - Make commercial readiness auditable.

2. **5-10 min: Entry point**
   - Load `project-bootstrap` for onboarding.
   - Use `claw-inspired-operator` for execution.
   - Do not ask developers to memorize every skill.

3. **10-18 min: Routes and gates**
   - Fast: tiny, low-risk changes.
   - Exploratory: spikes with timeboxes and decision rules.
   - Lean: bounded features with spec-lite and tasks.
   - Full: broad architecture or high-risk work.
   - Gates: design → plan → review → final verification.

4. **18-24 min: Evidence and reviews**
   - Every acceptance criterion needs evidence.
   - Human review and `dual-review` both matter.
   - Post-review edits invalidate stale review coverage.

5. **24-30 min: Production and commercial expectations**
   - Incidents use `incident-response`.
   - User journeys use `e2e-testing`.
   - Regulated/customer-facing work uses compliance evidence templates.

## First Pilot Recommendation

Choose a feature with:
- one frontend or API path,
- one data or validation rule,
- one meaningful test,
- low production risk,
- clear acceptance criteria.

Avoid first pilots that involve migrations, auth redesign, payments, or multi-team dependencies unless the team already knows the pack.

## Rollout Roles

```text
adoption_owner: owns process rollout and retrospectives
tech_lead: approves spec/plan for first pilot
review_lead: confirms dual-review + human review sequencing
ops_owner: confirms CI, runbooks, incident channel, rollback path
compliance_owner: confirms evidence retention if needed
```

## Common Objections

- “This is too much ceremony.”
  - Use fast or lean route; do not force full-route artifacts for small work.

- “Human review is enough.”
  - Human review and agent review catch different classes of mistakes. Keep both for merge-boundary work.

- “We do not need incident response yet.”
  - If users or customers depend on the system, define at least owner, severity, and communication channel now.

- “We can reconstruct evidence later.”
  - Commercial evidence reconstructed from memory is weak. Capture command output, revision, environment, and artifacts during execution.

## Retrospective Questions

After the first pilot, ask:
- Which gate slowed us down without adding value?
- Which evidence was missing or hard to capture?
- Did anyone need transcript context that was not in `.hermes/state/`?
- Did review freshness remain clear after edits?
- What template or checklist should become project-specific?
