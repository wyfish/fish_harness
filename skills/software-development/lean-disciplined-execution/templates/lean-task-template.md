# Lean Task Template

Use the full task packet when lean work needs explicit bounded decomposition.
If lean spec-lite direct execution applies and one bounded execution unit is enough, prefer the single task stub below.

## Full Lean Task Packet

### Task <T1>: <title>
canonical_input_ref: <user request | issue | spec | plan | packet>
authority_basis: <direct user authority | normalized plan/spec authority>
Objective: <what this task achieves>
Scope: <exact files/modules/area>
Acceptance:
- <acceptance criterion>
- <acceptance criterion>
Required checks:
- `<command or check>`
- `<command or check>`
Definition of done:
- <done condition>
Task-level verification hook: <what evidence must exist before dual review and what remains for final verification>
Pre-review evidence:
- <evidence expected before dual review>
Final-verification carry-forward:
- <evidence or claim to re-check at final verification>
next:
- <explicit next step>

### Implementer Notes
Purpose: <why this task matters>
Inputs:
- <spec excerpt>
- <relevant files or modules>
Deliverables:
- <expected outputs>
Dependencies:
- <none or task ids>
packet_readiness:
- <ready | needs repair>
Dispatch boundary:
- Worker may decide locally: <bounded local choices>
- Must escalate back to controller: <scope/acceptance/check changes>
Expected evidence handoff:
- For review: <artifacts/checks/file facts>
- For final verification: <carry-forward artifacts or none>
Recovery hint:
- <likely failure mode and narrowest repair or none>

## Single Task Stub

Use when all are true:
- lean spec-lite direct execution is already justified
- one bounded execution unit is enough
- additional task decomposition would mostly restate known facts
- dual review and final verification can still evaluate the work clearly

```text
[lean-task-stub]
canonical_input_ref: <user request | issue | spec | plan | packet>
authority_basis: <direct user authority | normalized plan/spec authority>
task: <single bounded task>
target: <local target or scope>
acceptance_slice_ref: <slice id | none>
acceptance_basis: <reference or compact statement>
definition_of_done: <short done condition>
tdd: required | waived:<reason> | not_applicable:<reason>
next: <execute | review | repair>
```

Add `required_checks:` only when the expected validation is not already obvious from the acceptance basis or execution context.
Reference stable spec/request facts compactly instead of repeating them verbatim.
Omit any stub field whose value would be `none`, obvious from `canonical_input_ref`, or duplicated by `acceptance_slice_ref`, unless omission would break review, final-verification, or resume truth.
