# Subagent Playbook

Use this playbook when dispatching implementation or review work to `delegate_task` workers.

## Preflight

- Confirm the task boundary is current against the workspace.
- Confirm the acceptance basis, scope, checks, and definition of done are explicit.
- Confirm the worker does not need hidden transcript context.
- Confirm no unsafe overlap with another in-flight task.

## Implementation Dispatch

Send one explicit packet per worker. Include goal, context, files/surfaces, constraints, out-of-scope items, expected evidence, and allowed local decisions.

## Review Dispatch

Use a different worker for review when practical. Acceptance review happens before quality review. The implementer summary is evidence to inspect, not a verdict to trust.

## Reconciliation

Normalize returned evidence into controller-visible state: task id, implemented scope, checks run, review verdicts, blockers, and next. Verify any shared-file or external side-effect claims before marking complete.
