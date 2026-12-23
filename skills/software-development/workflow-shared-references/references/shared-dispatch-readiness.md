# Shared Dispatch Readiness

Use this reference for minimum readiness checks before execution dispatch, review dispatch, or final-verification entry.
Do not expand this into a long checklist unless a local skill truly needs more.

## Minimum readiness truth

Confirm only what is needed for the current dispatch:
- authority_basis: <known | missing | stale | conflicted>
- target_scope: <known | missing | too broad>
- acceptance_basis: <known | missing | conflicted | not applicable>
- checks_or_evidence: <known | partially known | unknown | not applicable>
- blocker_type: <none | authority | approval | environment | command_runner | plan_packet | review | evidence>
- next: <lawful next step>

## Rules

- if authority, scope, or acceptance basis is missing, stale, or conflicted, repair that before meaningful execution
- if checks or evidence expectations are unknown for behavior-changing work, repair readiness before claiming dispatch-ready
- keep the readiness report to the smallest truthful delta
- do not restate spec, plan, or packet content when a compact readiness diagnosis is enough
