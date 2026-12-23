---
name: lean-disciplined-execution
description: "Bounded non-trivial work: short spec, small plan, review, verify."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, lean, engineering, execution]
    related_skills: [claw-inspired-operator, engineering-workflow-router, task-planning, dual-review, final-verification]
---

# Lean Disciplined Execution

## Role

Lean execution lane for bounded but non-trivial software-development work.
Use when fast mode is too weak, but full design-heavy routing would be unnecessary overhead.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `compact-lane-context.md`

## Enter When

Use this lane when:
- the task is implementation work with bounded scope
- a short approved spec is enough
- tasks can be kept small and reviewable
- the work still needs explicit review and final verification

## Required Flow

1. confirm lean route authority from the router
2. create or repair lean execution authority
3. derive the smallest lawful executable task plan or task stub
4. execute tasks one at a time
5. dispatch **one independent reviewer** with **one** packet: it returns grep/compile/logic/runtime evidence plus the acceptance and quality verdicts (blocking findings only can fail; non-blocking are follow-ups)
6. persist that packet as the three review artifacts (same reviewer identity, distinct review ids) — this satisfies the review gate without a second and third dispatch
7. run `final-verification` — lean uses `parent-script` mode because the gate re-executes the Green inputs, so the parent may author the verdict as long as `verifier_id` differs from the implementer; full, hotfix and ai_release require a separate independent subagent

Slim does not apply to lean, even when `.hermes/state/precommit-mode.json` selects
`{"mode":"slim"}`. Steps 5–7 remain required: one independent review packet with
acceptance and quality verdicts, then parent-script final verification at L2.
Use `gate_enforcer` and the canonical required artifacts, not the slim five-check
helper; never fabricate review artifacts. See
`workflow-shared-references/references/commit-gate-slim.md`.

## Lean Compact Mode

When acceptance and intended behavior are already explicit enough, lean artifacts may compact progressively to avoid restating already-settled facts. Use compact mode when all are true:
- route is still truthfully `lean`, not `fast`
- acceptance basis is already explicit and stable (from request, approved artifact, issue text, or router output)
- a fuller spec or plan would mostly repeat already-settled facts
- Independent Review, dual-review, and independent final-verification can still evaluate the work without guessing hidden intent

**Compaction levels** (use the lightest level that preserves truth):

| Level | Spec | Plan | When |
|-------|------|------|------|
| Standard | Full lean spec | Full task plan | Default — acceptance needs explicit capture |
| Spec-stub | Spec stub only | Full task plan | Acceptance is explicit, spec would restate known facts |
| Full-compact | Spec stub | Task stub | One bounded acceptance slice, one natural keep/rework boundary, separate prose would add no truth |

**Spec stub minimum:** objective, acceptance basis, key constraint or non-goal only if needed, canonical next.

**Task stub minimum:** task identity or local target, acceptance basis reference, definition of done, TDD status and reason when needed, next.

**Ejection conditions** — exit compact mode when any are true:
- changed surfaces are meaningfully disjoint and would benefit from separate keep/rework decisions
- acceptance contains more than one independent keep/rework boundary
- compact mode would force review to approve unrelated risks together
- likely repair would require partial rollback or selective rework
- acceptance becomes interpretive rather than direct

**Mechanical compaction selection** (prefer over subjective judgment):

Run this decision tree to pick the compaction level — do not rely on intuition alone:

1. Count the number of independent acceptance criteria in the user's request or spec basis.
   - 0 or 1 → candidate for Full-compact
   - 2–3 → candidate for Spec-stub
   - 4+ → Standard (full lean spec)

2. Count the number of distinct file surfaces or behavior units the change touches.
   - 1 surface, 1 behavior unit → Full-compact is likely safe
   - 1 surface, 2–3 behavior units → Spec-stub; full-compact risks hidden coupling
   - 2+ surfaces → Standard; do not compact

3. Check if any acceptance criterion is subjective ("looks good", "feels right", "user-friendly").
   - Any subjective criterion → Standard; compaction hides interpretive acceptance

4. Apply the highest level from the three checks above.
   - If check 1 says Full-compact but check 2 says Spec-stub → use Spec-stub
   - If any check says Standard → use Standard

5. After selecting, verify: can a subagent reviewer map every acceptance criterion to
   concrete evidence using ONLY the compact artifact + the user's original request?
   - If NO → upgrade one level (Full-compact → Spec-stub → Standard)

Compact mode collapses artifact prose but **never** collapses gates. Independent Review, dual-review, and independent final-verification remain mandatory regardless of compaction level. A compact path that skips review is undocumented ad hoc execution.

## Lean Artifact Set

Minimum artifacts (four, not eleven):
- lean execution authority (`lean spec` or `lean spec stub`)
- lean task plan or task stub (with `implementer_id`)
- one review packet as three review artifacts: independent evidence (grep/compile/logic/runtime) + acceptance verdict + quality verdict, each carrying `covered_files`/`scope_fingerprint` and finding counts
- `verification.json` (L2 Green replay, `verifier_id` distinct from the implementer, `verification_mode`)

Artifacts may stay compact, but must remain resumable.

## Runtime Rules

- keep tasks small enough for direct review
- keep task granularity large enough that review cost does not become structurally distorted by needless micro-splitting
- use `todo` for multi-step execution and keep exactly one task in progress
- prefer delta updates over repeated summaries
- avoid governance-only restatement of already-known facts
- if acceptance, constraints, or task boundaries are already explicit and stable, reference them compactly instead of rewriting them
- repair stale or conflicting artifacts before broad continuation
- escalate to richer status only when compact output would lose resume truth
- do not skip the review packet or final verification to stay lean
- do not split one reviewer into three dispatches, and do not re-review a scope that did not change
- do not fail a review on a non-blocking finding; record it as a follow-up
- when several microsteps belong to one bounded change set, prefer one lawful review batch over many review gates unless separate acceptance or quality truth would be lost

## Status Policy

Use the shared `Compact status block` for ordinary recoverable progress.
Use the shared `Resume conflict compact block` when stale approval, review remap, verification remap, superseded packets, plan-basis mismatch, or conflicting evidence would otherwise be hidden but a structured compact repair state is still sufficient.
Escalate to the shared stress block only when the resume-conflict block still cannot preserve lawful gate truth or safe resume truth.

## Handoff Rules

If lean execution becomes materially under-specified, blocked by unresolved design choices, or repeatedly reworked due to planning uncertainty, reroute through `engineering-workflow-router` and upgrade to `full` when required.

If lean execution becomes trivially bounded, a reroute to `fast` is allowed only when all are true:
- the current scope is now truthfully fast-route work
- no lean-only authority, review obligation, or verification obligation would be lost by the downgrade
- no existing lean artifact lineage would become ambiguous
- the downgrade does not hide stale packets, review freshness issues, or unresolved acceptance or evidence truth

If those conditions do not all hold, remain in `lean` and complete the existing lean gate chain.

## Pitfalls

1. **Treating lean as "fast with a spec."** Lean still requires the independent review packet (acceptance + quality + runtime evidence) and final verification. They are one dispatch plus one script, not four ceremonies; skipping them defeats the purpose, and inflating them to four also defeats it.

2. **Using compact mode when acceptance is not actually explicit enough.** Compact mode requires that acceptance and intended behavior are already explicit. If the implementer would need to interpret what "done" means, you need a proper lean spec, not a stub.

3. **Expanding scope mid-execution without updating the lean spec and plan.** A lean feature that grows during implementation is no longer lean. If new acceptance criteria appear, update the spec and revalidate the plan before continuing.

4. **Downgrading to fast to avoid review obligations.** If lean artifacts (spec, plan, review coverage) already exist, downgrading to fast erases their lineage. Stay lean and complete the gate chain unless the scope is truthfully fast and all four downgrade conditions hold.

5. **Letting compact mode collapse into undocumented execution.** Compact mode collapses spec/plan prose but NOT the gates. Independent Review, dual-review, and independent final-verification are still mandatory. A compact path that skips review is just ad hoc execution.

## Do Not

- use lean when the route is clearly `fast`
- use lean when the route is clearly `full`
- use lean when design uncertainty is still high enough that `design-spec` must lead
- turn lean into undocumented ad hoc execution
- expand scope without updating lean spec and task plan authority