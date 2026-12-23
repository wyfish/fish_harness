# Lean Spec: <title>

Use the full lean spec only when lean work still needs compact design articulation.
If acceptance and intended behavior are already explicit and stable, prefer the spec stub below.

## Full Lean Spec

canonical_input_mode: <adopted | normalized | synthesized>
canonical_input_notes: <what was accepted directly vs minimally added>

### Goal
<what will change>

### Non-goals
<what is explicitly out of scope>

### Current Context
<relevant facts about the current system or task>

### Constraints
<technical, product, workflow, or time constraints>

### Proposed Approach
<recommended design in compact form>

### Decision Record
- Chosen option: <selected approach>
- Rejected options: <nearby options and why they were rejected>
- Decisive tradeoff: <main tradeoff that determined the decision>
- Downstream planning impact: <how the compact task plan should reflect this choice>
- Downstream verification impact: <what later review/final verification must pay extra attention to>

### Risks / Tradeoffs
- <risk or tradeoff>
- <risk or tradeoff>

### Acceptance Criteria
- <observable outcome 1>
- <observable outcome 2>
- <observable outcome 3>

### Packetization Notes
- Likely task split: <1-3 tasks>
- Protected surfaces / out-of-scope areas: <areas>
- Expected verification shape: <tests / inspection / runtime / browser>
- Resume sensitivity: <low | medium | high>

## Spec Stub

Use when all are true:
- route is still truthfully `lean`
- acceptance and intended behavior are already explicit enough to execute without design interpretation
- fuller spec text would mostly restate stable facts
- review and final verification can still evaluate the work without hidden intent

```text
[lean-spec-stub]
canonical_input_mode: <adopted | normalized | synthesized>
canonical_input_notes: <what was accepted directly vs minimally added>
acceptance_slice_id: <slice id | none>
objective: <single compact objective>
acceptance_basis: <issue/request/spec reference or short acceptance statement>
constraint_or_non_goal: none | <only if needed>
next: <task stub dispatch | first task>
```

Reference already-stable request or issue facts compactly instead of rewriting them unless omission would break resume, review, or verification truth.
Omit any stub field whose value would be `none`, obvious from the accepted canonical input, or duplicated by `acceptance_slice_id`, unless omission would break resume, review, or verification truth.
