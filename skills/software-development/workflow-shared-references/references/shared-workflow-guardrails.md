# Shared Workflow Guardrails

Use this reference for pack-level guardrails that recur across controller, router, lane, gate, and helper skills.

Preserve these guardrails unless a skill has a narrower local rule that must remain explicit:

- do not treat routing, planning, helper completion, or any intermediate gate as overall workflow completion
- do not bypass required gates, review ordering, or final verification for non-trivial work
- do not carry stale approval, review, evidence, or execution authority forward after material code, scope, or route change
- do not substitute terminal chatter, fuzzy approval, confidence language, or unknown evidence for canonical state or verification truth
- do not silently expand scope, redefine boundaries, or continue with vague packets/tasks when recoverable state is required
- do not rely on transcript archaeology when the pack requires explicit resumable state
- first test whether user-provided authority is already sufficient before regenerating planner/controller/helper-authored structure
- when user-provided authority already satisfies the relevant minimums, treat it as canonical input and preserve its wording/structure as much as possible
- do not create a parallel restated artifact merely to normalize tone, formatting, or workflow voice
- only add the minimum control metadata needed for lawful routing, dispatch, review, verification, lineage, or resume truth

## User-Provided Authority Sufficiency Test

Treat user-provided authority as already sufficient when the current request or approved user artifact already gives enough truth for the active gate or helper. Check only the minimum missing truths needed to proceed, such as:
- explicit objective or change intent
- acceptance criteria or stable acceptance basis
- scope boundaries, exact files, or target surfaces when needed
- in-scope and out-of-scope statements when that distinction matters
- existing task list, execution order, or review boundary when decomposition is needed
- blockers, constraints, or non-goals already material to the work

If those minimums are already present, do not restate, paraphrase, or expand them into a second authoritative version.
Repair only what is actually missing, stale, conflicting, superseded, or non-dispatchable; do not produce a full replacement summary when targeted repair is enough.

Skill-local guardrails should only restate additions that are specific to that skill's method or failure mode.
