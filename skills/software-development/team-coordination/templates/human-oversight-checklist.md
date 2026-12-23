# Human Oversight Checklist

Use during `dual-review` for sensitive tasks. The agent runs automated checks first, then escalates to human sign-off when any triggering condition is met.

## Triggering Conditions

Escalate to human review when ANY of the following are true:

- [ ] Auth/permissions logic changed (login, roles, API keys, JWT, OAuth)
- [ ] Payment, billing, or usage metering changed
- [ ] PII or user data handling changed (including new logging of PII)
- [ ] External dependency added or upgraded to a major version
- [ ] Change surface exceeds 200 lines (excluding tests and config)
- [ ] Schema/data migration with risk of data loss
- [ ] New API endpoint exposed to the internet
- [ ] Rollback plan not clearly documented
- [ ] Subagent exercised judgment under ambiguous acceptance criteria

## Escalation Flow

```
Task Complete
  → Agent runs dual-review (acceptance + automated quality checks)
     → PASS? → Check Human Oversight Checklist
        → Any trigger TRUE? → Escalate to Human (via team-coordination)
           → Human PASS → Merge-ready
           → Human FAIL → Return to implementation with specific findings
        → All triggers FALSE → Merge-ready (agent verdict is sufficient)
     → FAIL? → Return to implementation
```

## Review Scope Documentation

```text
human_review_scope: <task-id or change-set description>
changed_files:
  - <path/to/file>
risk_surface: <auth | payment | pii | dependency | migration | api | other>
agent_verdict: <acceptance: PASS/FAIL, quality: PASS/FAIL>
human_review_verdict: PASS | FAIL | PASS_WITH_COMMENTS
human_comments: <specific findings or approval notes>
reviewer: @<name>
review_date: YYYY-MM-DD
next: <merge | fix findings | rerun review>
```

## Agent Task Handoff (for subagent-driven-development)

When a task triggers Human Oversight, the controller MUST include in the task packet:

```text
human_oversight:
  required: true
  reason: <specific trigger condition>
  escalation: after agent dual-review passes
  expected_turnaround: <e.g., 4 hours for auth, 24 hours for deps>
```

## Waivable Conditions

The following conditions MAY be waived by the tech lead when ALL are true:
- Change is purely additive (no existing code modified)
- Change is behind a feature flag default-off
- Rollback is documented (one command)

Waiver must be recorded in the review packet as `human_oversight_waived: true` with approver name and timestamp.