# Subagent Review Packet Template

```text
Review Packet
reviewed_task: <task id or batch id>
reviewed_revision: <commit/hash/diff marker if available>
authority_basis: <spec/plan/user request>
review_scope: <files/surfaces to inspect>
acceptance_questions:
  - <criterion mapped to implementation evidence>
quality_questions:
  - <correctness, simplicity, edge cases, security, consistency>
required_checks: <commands/results to verify or rerun>
verdict_required: ACCEPTANCE PASS|FAIL first, then QUALITY PASS|FAIL
return_evidence: <blocking findings, non-blocking notes, stale/remap status>
```
