# Shared Packet Minimums

Use this reference for the common minimum packet skeleton reused by helper skills.

## Shared Base Packet

Preserve, at minimum, enough truth for:
- work item identity (`task`, `task id`, `issue`, or equivalent local identifier)
- scope or target surface
- governing behavior or acceptance basis
- current evidence, symptom, or state relevant to the helper
- checks, validation target, or runner when applicable
- blockers or missing prerequisites when already known
- required output or verdict format when the helper depends on one
- explicit `next` or repair direction when packet repair is required

## Shared Repair Rule

If the minimum packet is incomplete, do not improvise hidden context.
First test whether the missing truth already exists in the user's request or canonical user artifact and can be adopted directly.
Use the shared packet-repair canon only for fields that are actually missing, stale, conflicting, superseded, or non-dispatchable, and leave the helper-specific blocking gate explicit.

## Canonical Input Adoption Rule

When user-provided authority already satisfies the shared base packet or the active helper's local additions, adopt that material as the canonical packet basis instead of rewriting a planner/controller/helper-authored duplicate.
Minimal normalization is allowed only to add:
- local identifiers or stable task ids
- review boundary or batch id
- packet basis or revision pointer
- TDD / check / verdict control fields
- explicit `next`

Do not rewrite already-sufficient user wording merely to make it sound more formal or more workflow-shaped.

## Local Additions Rule

Each helper should list only the additions specific to its method.
Do not restate the full shared base packet unless doing so prevents ambiguity.

Examples of local-only additions:
- review helper: diff surface, review type, verdict format
- debugging helper: reproduction path, active hypothesis
- TDD helper: RED precondition, test runner
- fast-path helper: local validation target, fast-route surface
- subagent helper: dispatch boundary, controller-visible state, evidence handoff
