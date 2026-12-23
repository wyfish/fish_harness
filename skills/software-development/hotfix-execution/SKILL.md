---
name: hotfix-execution
description: "Urgent SEV0/SEV1 fixes: narrowest fix, dual-review, L2 fix + L4 deploy."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, hotfix, incident, emergency, production]
    related_skills: [incident-response, dual-review, final-verification, release-management, systematic-debugging]
---

# Hotfix Execution

## Role

Emergency execution lane for SEV0/SEV1 production fixes. Use ONLY when an active production incident requires an immediate code fix. This is the narrowest lawful path from incident to fix — skip all deliberation that can be deferred, but keep all safety that cannot.

This lane does NOT replace `incident-response` (coordination), `release-management` (deployment mechanics), `dual-review` (review safety), or `final-verification` (completion evidence). It provides the minimum-gate execution contract for urgent fixes.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-lane-context.md`
## Enter When

ALL of these must be true:
- Active SEV0 or SEV1 incident is confirmed (severity from `incident-response`)
- Mitigation is already underway (rollback, feature-flag disable, or traffic drain)
- A code fix is the narrowest truthful next step to resolve the root cause
- The fix is urgent enough that normal lane routing would cause unacceptable delay
- Incident owner explicitly authorizes the hotfix

Do NOT enter when:
- Severity is SEV2 or SEV3 — route through normal `fast-path-execution` or `lean-disciplined-execution`
- Mitigation is not yet in place — stop and stabilize first
- Root cause is unknown — use `systematic-debugging` first, then hotfix
- The fix would touch more than one bounded behavior surface — escalate to `lean-disciplined-execution`
- The fix touches auth, billing, or data-mutating paths where re-review latency is justified — use lean

## Hotfix Contract

### What Hotfix Skips
- `design-spec` — urgency overrides deliberation
- No router exemption: incident severity informs `engineering-workflow-router`; it still classifies/resumes the fix through the sole controller
- `task-planning` — single task, no decomposition needed
- Broad TDD only with explicitly recorded urgency waiver and binding ≤24h regression obligation

Canonical gate/phase/level truth: `workflow-shared-references/references/route-contracts.json`. If `production_ai_behavior_change: true`, retain AI eval, safety, data/registered skip and staged rollout checks in addition to hotfix gates. Preserve earlier implementation authority and safety obligations when escalating/de-escalating; incident urgency does not erase them.

### What Hotfix Keeps (non-negotiable)
- `dual-review` — acceptance + quality review. Urgency does not excuse broken code.
- `final-verification` at L2 for the fix, with L4 production verification on the deploy — production fixes demand the highest evidence level, and that level sits on the deploy, not on the fix contract, which stays package-level
- `release-management` post-deploy verification
- Postmortem handback to `incident-response` with action items

### What Hotfix Adds
- Post-fix test obligation: TDD-waived fixes must have a test written within 24 hours
- Postmortem action item for why the fix couldn't use normal routing

## Required Flow

```
incident-response (severity SEV0/1, stabilised) → controller/router classification
        │
        ▼
hotfix-execution (this skill)
  1. confirm hotfix eligibility
  2. create hotfix brief (spec stub from incident packet)
  3. implement narrowest fix
  4. dual-review (acceptance + quality)
  5. final-verification at L2 (the fix contract)
  6. deploy via release-management, with L4 production verification (or `deployment.l4_deferred` bound to the 24h obligation)
  7. post-fix obligations (test within 24h, postmortem items)
        │
        ▼
incident-response (resume: resolve or monitor)
```

## Hotfix Brief (replaces design-spec / task-planning)

Minimum artifact — derive from the incident packet. Copy `templates/hotfix-brief-template.md` and fill in:

```text
Hotfix Brief: <incident_id>
============================
incident: <link to incident packet>
root_cause: <confirmed cause from systematic-debugging>
fix: <one-sentence description of the narrowest change>
surface: <exact file(s) and behavior unit>
risk: <what could go wrong with the fix>
rollback: <exact command or flag to undo the fix>
acceptance: <how to verify the fix resolves the incident>
post_fix_test_due: <timestamp, within 24h>
owner: <incident owner>
```

## Execute

1. **Confirm eligibility** — all Enter When conditions hold
2. **Create hotfix brief** — from incident packet, keep it minimal
3. **Implement** — smallest possible change, one surface, one behavior goal
4. **Dual-review** — mandatory. Run acceptance review (does the fix resolve the incident?) then quality review (is the fix correct, simple, safe?)
5. **Final verification** — L2 green contract for the fix: every test in the affected package/module passes with candidate-bound execution evidence. Base-branch freshness, recovery context and flake quarantine are L4 inputs that belong to the deploy verification (or to the explicit `l4_deferred` obligation), not to this step. If UNSATISFIED, completion stays NOT YET COMPLETE.
6. **Deploy** — follow `release-management` for deployment strategy, then verify production at L4 or set `deployment.l4_deferred` and let the tracked 24h obligation carry that bar

## TDD Waiver

TDD waiver must be explicit and authorized for the urgent incident. It carries a binding obligation:

- Within 24 hours of hotfix completion, a regression test covering the root cause must be committed
- The post-fix test obligation is tracked in the postmortem action items
- If 24 hours pass without the test, the incident stays open with a `post_fix_test_missing` blocker

Record the waiver explicitly:

```text
tdd: waived (hotfix, SEV0/SEV1)
tdd_reason: urgency — fix validated by manual reproduction + post-deploy verification
post_fix_test_obligation: add regression test for <root_cause> — due <timestamp>
```

**Track operational obligation history** using the existing helper below. It is not the new exit artifact producer. Also create `regression-obligation.json` from actual owner/task/times: `owner`, `task_ref`, `created_at`, `due_at` ≤24h, unexpired `status: TRACKED`, or `status: COMPLETE` with real `execution_ref`. Do not claim the helper automatically creates this artifact or an automatic scheduler enforces it.

Existing helper:
```bash
python3 hotfix-execution/scripts/track_post_fix_obligation.py record \
  --incident-id <incident_id> \
  --task "add regression test for <root_cause>" \
  --due "$(date -u -v+24H +%Y-%m-%dT%H:%M:%S)" \
  --state-dir .hermes/state/
```

When the regression test is committed, resolve the obligation:
```bash
python3 hotfix-execution/scripts/track_post_fix_obligation.py resolve \
  --incident-id <incident_id> --state-dir .hermes/state/
```

Check for overdue obligations (exit 1 = overdue, exit 2 = none tracked):
```bash
python3 hotfix-execution/scripts/track_post_fix_obligation.py check \
  --state-dir .hermes/state/
```

## Machine Exit Evidence

Before implementation: `incident.json` with `incident_id`, `severity: SEV0|SEV1`, `confirmed: true`, `mitigation_underway: true`, `authorized_by`; context incident ID/severity agrees. `incident-brief.md` is the required brief (template may be copied under that canonical filename). Deployment: `deployment.json` has `status: DEPLOYED`, actual `candidate_fingerprint`, `deployment_ref`, `rollback_ref`, resolved `execution_ref`. The runner ref uses command argv/int exit 0/fingerprint/output_ref/output_sha256; externally read deployment target back before claiming deployed. The fix contract runs at L2 (`verification.required_level` must equal the route level) and requires bound Green inputs for the affected package/module suite, not a local prose PASS. Base-branch freshness, recovery context and flake quarantine are L4 inputs bound to the deploy (`deployment.production_verified` or explicit `l4_deferred`); they are not L2 inputs and their absence at L2 is not a gap. Local strings/hashes are not platform/deployment attestation.

## Post-Fix Handback

After final verification passes, hand back to `incident-response` with:

1. **Fix evidence**: hotfix brief, review verdicts, L2 fix-contract Green evidence, L4 deploy evidence (or the explicit deferral)
2. **Post-fix obligations**:
   - Regression test due within 24 hours (from TDD waiver) — **must be tracked via `track_post_fix_obligation.py record`**
   - Postmortem action item: why normal routing was insufficient
   - Any residual risk or monitoring escalation
3. **Incident status**: ready for `resolved` or `monitoring` transition

## Status Policy

Use the shared status canon. Hotfix-local values:

- `route: hotfix`
- `phase: hotfix_execution`
- `active: brief | implement | review | deploy | verify | post_fix`

## Escalation

Exit hotfix and route to `lean-disciplined-execution` when:
- The fix needs more than one bounded behavior surface
- Root cause reveals a design gap that needs proper deliberation
- Implementation reveals hidden coupling that makes the narrow fix unsafe

Exit hotfix and route to `full` (design-spec) when:
- The fix reveals architecture-level problems
- Stakeholder design authority is needed

If the incident is already mitigated and the fix is no longer urgent, downgrade to normal routing — there is no reason to use the hotfix lane.

## Output

Use the shared base outcome schema. Add hotfix-local delta:

```text
route: hotfix
phase: hotfix_execution
active: <brief|implement|review|deploy|verify|post_fix>
incident_id: <ref>
verdict: COMPLETE | NOT YET COMPLETE
post_fix_test_due: <timestamp or done>
postmortem_items: <count>
next: <handback to incident-response or escalate>
```

## Pitfalls

1. **Using hotfix for non-urgent work because it's "faster."** Hotfix skips design and planning — this is acceptable only when customer impact is active and severe. For SEV2+ or non-incident work, use normal routing. Abusing hotfix erodes the pack's gate discipline.

2. **Skipping dual-review because "it's an emergency."** Urgency means the review should be fast, not absent. A hotfix that breaks something else creates a second incident. Dual-review may be compact but it must produce explicit PASS/FAIL verdicts.

3. **Deploying the hotfix without a tested rollback path.** Hotfixes are by definition rushed. The rollback must be instantaneous — feature flag, previous deploy artifact, or git revert ready to go. If rollback time exceeds 5 minutes, the fix is not safe enough for hotfix.

4. **Letting the post-fix test obligation expire.** TDD is waived, not forgiven. The 24-hour regression test deadline is binding. An untested hotfix is a latent incident.

5. **Treating the hotfix as complete when the incident is still open.** Hotfix resolves the code cause. The incident resolves when monitoring evidence confirms the symptom is gone. These are separate state transitions — do not collapse them.

## Do Not

- use hotfix lane for SEV2/SEV3 or non-incident work
- skip dual-review — urgency shrinks the review, not eliminates it
- deploy without an instantaneous rollback path
- claim hotfix-complete while the incident is still open
- let the post-fix test obligation pass the 24-hour deadline
- use hotfix for multi-surface changes — escalate to lean
- enter hotfix before mitigation is underway — stabilize first, fix second