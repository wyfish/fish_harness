```text
TDD outcome:
- task: <scope>
- packet_readiness: <ready | needs repair | not applicable>
- resume_state: <canonical | conflicted | not applicable>
- red_status: <observed | invalid | not run>
- green_status: <pass | fail | not run>
- refactor_status: <clean | introduced regression | skipped>
- blocking_gate: <none | TDD packet | red verification | implementation | regression | review>
- evidence_status: <not started | partial | sufficient | insufficient>
- canonical_outcome: <confirmed | conflicted | needs reconciliation>
- next: <explicit next step>
```
