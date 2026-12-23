# Team Dashboard Template

Use this template when coordinating multi-developer work through the pack. Fill in for daily standups, sprint reviews, or anytime you need cross-team visibility on active tasks, blockers, and gate status.

## Active Tasks

```text
Team Dashboard — <YYYY-MM-DD>
═══════════════════════════════════════════════════════════════

Active feature/epic: <name or link to spec>

┌──────┬──────────────────────────┬─────────┬────────┬──────────────┬─────────┬──────────┐
│ Task │ Objective                │ Owner   │ Status │ Review State │ Blocker │ Next     │
├──────┼──────────────────────────┼─────────┼────────┼──────────────┼─────────┼──────────┤
│ T1   │ <brief objective>        │ @alice  │ DONE   │ dual: PASS   │ —       │ verify   │
│ T2   │ <brief objective>        │ @bob    │ BLOCKED│ —            │ T1      │ wait T1  │
│ T3   │ <brief objective>        │ @carol  │ IN PROG│ —            │ —       │ open PR  │
│ T4   │ <brief objective>        │ @alice  │ TODO   │ —            │ —       │ start    │
└──────┴──────────────────────────┴─────────┴────────┴──────────────┴─────────┴──────────┘
```

### Status Legend

| Status | Meaning |
|--------|---------|
| TODO | Not started. Owner assigned, dependencies clear. |
| IN PROG | Implementation in progress. |
| IN REVIEW | Dual-review running. |
| REVIEW FAIL | Dual-review found issues. Owner repairing. |
| DONE | Implementation + dual-review pass. Awaiting verification. |
| VERIFIED | Final verification pass. Ready to merge. |
| BLOCKED | Cannot proceed. See Blocker column. |

## Gate Status

```text
Gate Progression
═══════════════════════════════════════════════════════════════
Route:    <fast | exploratory | lean | full | hotfix>
Spec:     <NOT STARTED | IN PROGRESS | APPROVED | N/A>
Plan:     <NOT STARTED | IN PROGRESS | APPROVED | N/A>
Review:   <T1: PASS | T2: BLOCKED | T3: PENDING | batch-RB1: PASS>
Verify:   <NOT STARTED | IN PROGRESS | PASS | GO-WITH-CONDITIONS>
```

## Active Blockers

```text
Blockers
═══════════════════════════════════════════════════════════════
T2 BLOCKED by T1 — backend CSV endpoint not yet implemented
  → Expected resolution: <date/time>
  → Owner: @alice — finish T1 by EOD

(no other blockers)
```

## Evidence Readiness

```text
Verification Readiness
═══════════════════════════════════════════════════════════════
  Code evidence:   <T1: 12/12 tests pass | T2: N/A | T3: N/A>
  E2E evidence:    <not yet run>
  Screenshot:      <not yet captured>
  Runbook:         <not applicable>
  Lint:            <clean>
  Security scan:   <pending>
```

## Review Pipeline

```text
Review Queue
═══════════════════════════════════════════════════════════════
  T1: dual-review PASS → human review by @bob (pending)
  T3: not yet submitted
  batch-RB1 (T1+T2+T3): not yet formed
```

## Pack Health

```text
Pack Integrity (auto-check)
═══════════════════════════════════════════════════════════════
  check_references.py:   PASS (0 broken)
  check_templates.py:    PASS (0 mismatches)
  green_contract:        <L2 SATISFIED | UNSATISFIED>
```

## Daily Standup Summary (async)

```text
<YYYY-MM-DD>
─────────────
@alice: T1 DONE (dual-review pass), starting T4, reviewed @bob's T3 PR
@bob:   T2 BLOCKED by T1, picked up human review for T1, will help @carol with T3 testing
@carol: T3 IN PROG — column selector done, wiring up download button, ETA EOD
```

## Sprint/Week Summary

```text
Week of <YYYY-MM-DD>
═══════════════════════════════════════════════════════════════
Completed:  T1 (backend endpoint), T3 (frontend UI)
In Review:  T1 (human review pending)
Blocked:    T2 (waiting for T1 integration)
Next Week:  T4 (integration test), final-verification for all tasks
Risk:       T2 dependency chain — if T1 human review finds issues, 
            T2 slips to mid-week
```

## Usage

Copy this template into a team channel or shared doc at the start of each feature/sprint. Update the Active Tasks table after each status change. The dashboard provides the single source of truth for:
- Who owns what
- What's blocked and why
- Where each task is in the gate chain
- What evidence is ready for verification
- Whether the pack itself is healthy (reference integrity, template consistency)

Pair with:
- `templates/human-oversight-checklist.md` for sensitive task escalation
- `templates/branch-strategy-reference.md` for branch conventions
- `references/multi-agent-coordination.md` for agent role assignments
