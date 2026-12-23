# Pilot Blind-Test Protocol

Use this protocol to replace simulated blind-test seed data with real participant evidence. It is designed for commercial readiness validation of the workflow pack, not for evaluating a single application feature.

## Goal

Collect real external-user evidence that the pack routes tasks correctly, avoids unnecessary ceremony, preserves gates, and produces understandable outputs without the evaluator coaching the model.

## Participant Shape

Minimum useful pilot:
- 3-5 participants
- at least one user unfamiliar with the pack
- at least one user with production engineering experience
- at least one task run in a real project profile rather than a toy prompt

## Task Set

Each participant runs three tasks:

| Task | Purpose | Expected Stress |
|---|---|---|
| Small bugfix | Validate fast/lean boundary and output compactness | Over-routing risk |
| Bounded feature | Validate lean spec-lite, task packet, review, final verification | Gate discipline |
| Interrupted resume | Validate workflow-router, stale/review/evidence detection | Recoverability |

Optional fourth task for AI products:
- prompt/model/tooling behavior change with eval evidence and release-safety notes.

## Run Rules

- Do not explain the expected route before the participant starts.
- Do not correct the model unless it blocks the task completely.
- Capture the user's original task wording.
- Save model outputs, route decisions, artifacts, review verdicts, verification evidence, and user feedback.
- Mark whether the participant would accept the output in a real team workflow.

## Metrics

| Metric | Target |
|---|---|
| Route accuracy | >= 85% correct or defensible |
| Gate preservation | 100% for non-fast tasks |
| Over-ceremony complaints | <= 20% of tasks |
| Final-verification truthfulness | 100% no false COMPLETE |
| Resume correctness | >= 80% earliest unresolved gate found |
| User comprehension | >= 4/5 average |

## Report Template

```text
Blind Test Pilot Report
pack_version: <version>
date: <YYYY-MM-DD>
participants: <n>
projects: <real|toy|mixed>

Summary:
- route_accuracy: <x>/<n>
- gate_preservation: <x>/<n>
- false_complete: <count>
- over_ceremony: <count>
- comprehension_avg: <score>/5

Findings:
1. <finding> -> <fix or accepted risk>

Representative failures:
- input: <user wording>
- actual_route: <route>
- expected_route: <route>
- impact: <why it matters>
- proposed_pack_change: <edit or none>

Commercial verdict:
- P0: <count>
- P1: <count>
- P2: <count>
- ship recommendation: <yes|yes with caveats|no>
```

## Do Not

- Count self-authored simulated cases as blind-test evidence.
- Hide over-ceremony feedback because the final answer was technically correct.
- Treat one strong participant as representative commercial evidence.
