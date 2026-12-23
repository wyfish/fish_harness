# On-Demand Slash Activation

## Syntax and Runtime Semantics

Installed Hermes skills can be requested using `/skill-name` (for example,
`/test-driven-development`) or `/skill <name>` where supported. Slash invocation
loads skill instructions on demand into the session; it does not guarantee that
context expires after one turn. Linked references are available for progressive
disclosure, not automatically all preloaded. Runtime reference:
https://hermes-agent.nousresearch.com/docs/user-guide/features/skills

## One Entry, One Controller

Software work enters through `software-development` → `claw-inspired-operator`
→ `engineering-workflow-router`. A slash-requested capability is not another
execution entry and cannot skip classification/resume, actual engage → record,
readiness, current authority or the next registered gate.

Load only the selected lane and the next needed capability/reference. Do not
load the entire lane/canon bundle as a fallback merely because skills interact.
When a capability needs route truth, resolve that specific prerequisite through
the controller before proceeding.

## Fast Example

```text
/software-development fix the bounded CSV export delimiter
→ controller classifies/resumes fast and confirms normal/ultra eligibility
→ actual engage → record and permission check
→ edit with the applicable TDD evidence; run targeted validation
→ inline L1 self-verification (L0 only for eligible ultra)
```

`permission_enforcer.py` is a lane tool, not a slash skill. Fast does not dispatch
`independent-review`, `dual-review`, `final-verification` or a full pack suite.
Those capabilities remain legal on routes where the canonical contract requires
them; escalate lawfully rather than invoking `/final-verification` as a fast exit.

## Command Projection

`generate_required_commands.py --route fast --stage implementation --mode normal
--json` projects the selected stage from `route-contracts.json`. Supply the actual
`--state-dir`, `--candidate-root` and `--task` when available. Its output remains
`GENERATED / NOT_EXECUTED`; unresolved nonce, target and evidence are not PASS.
