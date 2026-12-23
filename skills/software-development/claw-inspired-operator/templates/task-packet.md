# Task Packet Template

Use this for bounded non-trivial implementation work.

```text
Task
- id: <task id>
- canonical_input_ref: <user request | issue | spec | plan | packet>
- authority_basis: <direct user authority | normalized plan/spec authority>
- objective: <brief objective>
- scope: <files/modules/areas>
- packet_basis_revision: <current basis revision or pointer>
- supersedes: <prior packet/artifact or none>
- acceptance: <explicit acceptance criteria>
- checks: <required checks>
- done: <definition of done>
- review_boundary: <task | RB1>
- next: <explicit next step>
```

Rules:
- include exact scope boundaries
- include required checks before dispatch
- include `review_boundary` whenever work is planned to review as part of a lawful batch
- repair the packet before dispatch if any field is unclear
