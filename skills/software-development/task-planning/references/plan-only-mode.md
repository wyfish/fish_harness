# Plan-Only Mode

Use this mode when the user explicitly wants planning without execution. The task plan is written to disk and the session stops — no implementation follows.

**Activation:** User says "plan only", "just plan", "don't execute", or similar explicit pause-after-planning request. If the user wants direct execution, proceed normally through the gate chain to implementation.

**Runtime contract:**
- Inspect context as needed
- Write a concrete plan file to `.hermes/state/plan.md` (or `.hermes/plans/YYYY-MM-DD_HHMMSS-<slug>.md` for Plan-Only non-multi-agent mode)
- Do not execute implementation work
- Do not mutate project files except the plan artifact

**Plan content:** goal, current context, proposed approach, step-by-step plan, files likely to change, tests/validation, risks/tradeoffs/open questions. If the plan may feed the pack later, include explicit task boundaries, likely gates, and next-step readiness. For multi-agent dispatch, also include owner, parallel_eligible, depends_on, and reviewer fields per §Must Produce.

**Plan persistence path rule:** When multi-agent coordination is active (plan contains owner fields for different agents), persist to `.hermes/state/plan.md` at the canonical path referenced by `team-coordination`. For single-agent Plan-Only mode, the timestamped `.hermes/plans/` path is acceptable.

**Output:** After saving, report what was planned, the saved path, and whether the plan appears ready for execution handoff.
