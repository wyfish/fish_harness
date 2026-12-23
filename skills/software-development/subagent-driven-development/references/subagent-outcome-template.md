# Subagent Outcome Template

```text
Subagent Outcome
task_id: <id>
status: COMPLETE | BLOCKED | NEEDS_REVIEW | FAILED
scope_completed: <what changed or was reviewed>
files_changed_or_reviewed: <paths>
checks_run:
  - <command>: PASS | FAIL | NOT RUN
acceptance_evidence: <criterion -> evidence>
quality_or_review_verdict: <PASS | FAIL | NOT RUN>
blockers: <none or explicit blocker>
residual_risk: <none/minor/material>
next: <controller action>
```

The parent controller must verify shared-path writes, external side effects, and review freshness before treating this outcome as canonical.
