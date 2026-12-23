---
name: incident-response
description: "Triage, mitigate, and close production incidents."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [incident-response, production, operations, reliability, postmortem, rollback]
    related_skills: [observability-standards, release-management, hotfix-execution, security-review]
---

# Incident Response

## Role

Production incident response workflow for software systems. Use it when a live service, customer-facing workflow, data pipeline, deploy, security boundary, or operational dependency is degraded or suspected to be degraded.

This skill prioritizes mitigation and truth preservation. It does not replace `systematic-debugging` for root-cause investigation, `release-management` for rollback mechanics, `security-review` for vulnerability handling, or `observability-standards` for monitoring design; it coordinates those skills during an incident.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-do-not-rules.md`
## Enter When

- A production service, endpoint, job, integration, or customer workflow is down, degraded, or producing incorrect results
- Alerts fire and require human action
- A deploy, migration, config change, or dependency change may have caused production impact
- Security-sensitive or data-integrity impact is suspected
- The user asks for incident triage, mitigation, status update, rollback decision, or postmortem

Do not use for purely local development failures unless they affect a production-like environment or operational readiness.

## Severity Classification

Classify severity before broad investigation. Reclassify when impact evidence changes.

| Severity | Customer Impact | Response |
|---|---|---|
| SEV0 / Critical | Total outage, data loss/corruption, active security breach, payments blocked | Immediate incident command, page owners, mitigate now, executive/customer comms |
| SEV1 / High | Major feature unavailable, high error rate, material latency, data pipeline blocked | Incident owner, rapid mitigation, scheduled updates, postmortem required |
| SEV2 / Medium | Partial degradation, workaround exists, limited customer segment affected | Owner assigned, mitigate or schedule fix, lightweight postmortem if repeated |
| SEV3 / Low | Minor bug, no material customer impact, noisy alert | Ticket, tune alert or fix in normal flow |

If severity is uncertain, start one level higher and downgrade only with evidence.

## Incident Packet

Capture the minimum state needed for coordination and auditability:

```text
Incident Packet
incident_id: <timestamp or tracker id>
severity: SEV0 | SEV1 | SEV2 | SEV3
status: investigating | mitigating | monitoring | resolved | postmortem_pending
owner: <incident commander / responsible person>
started_at: <time + timezone>
impact: <who/what is affected, magnitude, duration if known>
symptoms: <alerts, logs, user reports, metrics>
suspected_trigger: <deploy/config/migration/dependency/unknown>
mitigation_options: <rollback, feature flag, failover, hotfix, disable job, comms>
current_action: <narrowest next action>
comms_channel: <where updates are posted>
next_update_due: <time>
```

Do not wait for root cause before creating this packet. Incidents need coordination before certainty.

## Response Flow

### 1. Stabilize and Assign

- Name an incident owner / commander.
- Establish severity and update cadence.
- Identify affected service, customer segment, and current blast radius.
- Freeze unrelated deploys or risky changes on the affected surface.
- Start an evidence log: timestamps, commands, metric snapshots, decisions.

### 2. Mitigate First

Prefer the safest reversible mitigation over deep investigation when customer impact is active.

Common mitigations:
- rollback the last deploy via `release-management`
- disable a feature flag or risky integration path
- pause a worker, cron job, migration, or backfill
- fail over to healthy dependency or region
- scale capacity if the failure is resource saturation
- temporarily degrade a non-critical feature to restore core flow

Decision rule:
- If the suspected recent change is reversible and rollback risk is lower than continued impact, rollback first and investigate after stabilization.
- If data corruption, security compromise, or destructive migration is suspected, stop writes or isolate the surface before rollback or hotfix.

### 3. Investigate Narrowly

After immediate mitigation is selected or underway:
- Use `observability-standards` evidence: logs, metrics, traces, health checks, alerts.
- Use `systematic-debugging` for root-cause investigation.
- Test one hypothesis at a time.
- Keep investigation separate from mitigation status.

**Hotfix handoff:** When root cause is confirmed and a code fix is the next step for SEV0/SEV1:
- Load `hotfix-execution` — the dedicated emergency lane for production fixes
- Hand over the incident packet (as hotfix brief seed), root cause evidence, and rollback path
- Hotfix-execution handles: fix → dual-review → final-verification at L2 → deploy (L4 production verification, or an explicit deferred 24h obligation) → post-fix obligations
- Hotfix-execution hands BACK with fix evidence + post-fix test obligation (24h)
- Then resume here at "Monitor and Resolve"

### 4. Communicate

Use a consistent cadence. Every update should include:
- current severity and status
- known impact
- mitigation in progress or completed
- next update time
- what customers/operators should do, if anything

Internal update template:

```text
Incident Update <time>
severity: <SEV>
status: investigating | mitigating | monitoring | resolved
impact: <known impact + uncertainty>
action: <current mitigation or investigation step>
next_update: <time>
owner: <name>
```

Customer-facing updates must be factual, short, and avoid speculative root cause until confirmed.

### 5. Monitor and Resolve

An incident is not resolved when a fix is deployed. It is resolved when evidence shows the customer-impacting symptom is gone and the system is stable for an appropriate monitoring window.

Minimum resolution evidence:
- key alert recovered or silenced for the right reason
- error/latency/success metrics back to expected range
- affected customer flow verified
- no active data integrity or security concern remains untriaged
- rollback/hotfix/config mitigation is documented

### 6. Postmortem and Follow-Through

Postmortem required for SEV0/SEV1 and repeated SEV2.

Postmortem minimum:
- summary and timeline
- customer impact
- trigger and contributing factors
- detection gap, if any
- what went well / poorly
- action items with owners and due dates
- prevention, detection, and response improvements

Action items should map to the pack:
- missing alert -> `observability-standards`
- unsafe deploy/rollback -> `release-management`
- missing test -> `test-driven-development` or `e2e-testing`
- security gap -> `security-review`
- migration issue -> `database-migration`
- runbook gap -> `documentation-standards`

## Output

During active incidents, prefer compact status updates over long analysis:

```text
Incident Status
severity: <SEV>
status: <investigating|mitigating|monitoring|resolved>
impact: <current truth>
action: <current mitigation/investigation>
blocked_by: <none or blocker>
next_update: <time>
next: <narrowest next action>
```

After resolution, produce a postmortem or postmortem stub with explicit action items.

## Pitfalls

1. **Debugging deeply while customers are still impacted.** Root cause matters, but mitigation comes first. If rollback or feature-flag disablement can safely restore service, do that before architectural archaeology.

2. **Declaring resolved on deploy instead of evidence.** A fix deployed is only a hypothesis. Resolution requires recovered metrics, verified user flow, and no known ongoing data/security impact.

3. **Speculating in customer communications.** Say what is known, what is affected, what is being done, and when the next update will arrive. Do not publish unconfirmed root cause.

4. **Losing the timeline.** Incidents become unreviewable when timestamps and decisions are reconstructed from memory. Capture actions and observations as they happen.

5. **Postmortem action items without owners.** “Improve monitoring” is not an action item. “Add p95 latency alert for checkout, owner @alice, due Friday” is.

## Do Not

- delay safe mitigation while searching for perfect root cause
- claim resolution without monitoring evidence
- hide uncertainty or skipped checks in incident status
- run destructive rollback, migration, or data repair without an explicit safety decision
- blame individuals in postmortems; document system causes and actionable improvements
> Cross-cutting rules (completion-without-evidence): see [shared-do-not-rules.md](../workflow-shared-references/references/shared-do-not-rules.md) (§4).
