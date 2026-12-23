# Review Packet Template

Use this for task-level review or lawful review-batch review.

```text
Review packet
- canonical_input_ref: <user request | issue | spec | plan | packet>
- authority_basis: <direct user authority | normalized plan/spec authority>
- review_boundary: <task | review_batch>
- task: <task id | none when using batch>
- reviewed_batch_id: <batch id | none>
- included_microtasks: <task ids/substeps | none>
- review_type: <acceptance | quality>
- goal: <brief task goal or shared batch goal>
- acceptance: <task acceptance criteria or shared batch acceptance basis>
- review_surface: <files/modules changed>
- reviewed_scope: <task scope or reviewed batch scope>
- checks_run: <checks and results>
- limits: <known limitations or assumptions>
- required_output: <pass/fail verdict plus fixes>
```

Rules:
- do not run quality review before acceptance review passes
- if using a review batch, preserve the smallest truthful boundary label and included scope needed for resume and final verification
