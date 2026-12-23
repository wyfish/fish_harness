# Exploration Brief: <title>

Use for spike, prototype, or experiment work where the goal is to reduce uncertainty rather than complete production implementation.

## Brief

```text
[exploration-brief]
objective: <what uncertainty or decision this experiment is meant to reduce>
hypothesis: <what you expect to prove, disprove, or compare>
approach: <minimal experiment shape in 1-3 lines>
timebox: <30m | 2h | half-day | other bounded limit>
evidence_target: <benchmark | runtime behavior | logs | demo path | comparison notes>
keep_or_discard_decision_rule: <what result means keep, discard, or inconclusive>
next: <run experiment>
```

Rules:
- keep it short
- name the unknown, not a full implementation plan
- prefer one hypothesis per brief unless comparison is the actual experiment
- if comparing options, state the comparison axis directly in `hypothesis` or `keep_or_discard_decision_rule`
