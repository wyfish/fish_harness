---
name: design-spec
description: "Full-route design-spec gate: approved design, stop or hand off."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, design, spec]
    related_skills: [task-planning]
---

# Design Spec

## Role

This is the full-route design gate.
It produces an approved design artifact before broad implementation.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-lane-context.md`
## Enter When

- full-route work requires design before broad implementation
- approved design is missing, stale, conflicted, or superseded

## Must Produce

One concise design artifact containing only decision-relevant content needed for approval, planning, and later verification.
Default to the minimum viable full-route spec, not a comprehensive design document.

Required content:
- objective
- non-goals when boundary clarity matters
- current context only for facts that materially affect design choice or implementation sequencing
- constraints only when they materially limit options or implementation
- options considered only when multiple viable approaches exist or a rejected approach would likely be revisited
- recommended approach
- decision record
- risks / tradeoffs only for items that could change implementation, rollout, or verification behavior
- open questions only if unresolved and still relevant to approval or planning
- acceptance criteria: stable IDs and observable outcomes, each with a recoverable `source_ref` to the original request, issue, or explicit confirmation; distinguish source quotations from derived interpretation
- assumptions separately, never relabeled as user-approved requirements; unresolved material intent needs authority repair
- verification notes only when verification shape is non-obvious or architecture-sensitive

Optional content:
- artifact identity and current revision only when lineage, supersession, or approval freshness would otherwise become unclear
- `authority_source`, `authority_revision`, `approval_source`, and `approval_state` when approval truth affects planning, resume, or auditability

## Spec Format

Choose the format that fits the change. Templates are in `templates/`.

### Standard Spec (Greenfield)
For new features, systems, or modules with no existing behavior to modify.
Describe the complete intended behavior with requirements and scenarios.

### Delta Spec (Brownfield)
For changes that modify, extend, or remove existing behavior. Use `templates/delta-spec-template.md`:

- **ADDED Requirements**: New behavior — each requirement MUST have at least one scenario
- **MODIFIED Requirements**: Changed behavior — show before→after with old/new scenarios
- **REMOVED Requirements**: Deprecated behavior — explain why and provide migration path

For brownfield/legacy project adaptation patterns (characterization tests, Strangler Fig,
DB migration joint gate, risk escalation), see `references/brownfield-legacy-guide.md`.
- **Unchanged (Out of Scope)**: Explicitly list what stays the same to prevent scope creep

Delta specs avoid restating the entire spec — only the parts that change.
Reference base specs from archive rather than duplicating static content.

| Scenario | Format |
|----------|--------|
| New feature, no existing behavior | Standard Spec |
| Modifying existing feature | Delta Spec |
| Extending existing system | Delta Spec (ADDED only) |
| Deprecating behavior | Delta Spec (REMOVED only) |
| Bug fix (behavior was wrong→correct) | Delta Spec (MODIFIED) |

If the user already provided a sufficiently complete design authority, treat it as canonical input rather than rewriting it into a parallel spec voice.
Add only the minimum missing structure or labels needed to preserve approval truth, planning handoff, review truth, and resume clarity.
Exclude background explanation, tutorial prose, and implementation-detail inventory unless they directly change a decision, task split, or verification obligation.

## Spec-Shortcut Mode

When the route is `full` but the design itself is already well-understood, use spec-shortcut mode to bypass the full design-spec gate and produce only the minimum design artifact needed for lawful task-planning handoff.

**Enter spec-shortcut when all are true:**

- The user has already provided explicit design authority (architecture choice, technology decision, interface contract)
- No competing approaches need formal comparison before planning
- The task is complex or broad enough to require `task-planning` decomposition, but not a genuine architectural deliberation
- A full design-spec would mostly restate already-settled facts rather than discover new design truth

**Spec-shortcut artifact minimum:**

```text
Design Shortcut (full-lane compact)
objective: <one sentence>
approach: <already-decided architecture/technology/interface>
acceptance criteria: <explicit, verifiable>
non-goals: <only when boundary clarity matters for task split>
risks: <only non-obvious risks that change task ordering or verification>
canonical next: task-planning
```

**What spec-shortcut does NOT skip:**

- Explicit acceptance criteria (must be verifiable)
- Design-to-plan handoff (the shortcut artifact is the canonical design authority for task-planning)
- Approval truth — if the user didn't already provide it, the shortcut must still capture it
- All downstream full-lane gates (task-planning, two independent cross-reviews,
  dual-review, and independent final-verification)

**What spec-shortcut DOES skip:**

- Options comparison matrix (no real alternatives exist)
- Architecture diagrams or detailed context sections
- Risk/tradeoff expansion beyond what changes task planning
- Decision record prose when the decision is already captured in "approach"

**Ejection conditions** — exit spec-shortcut and enter full design-spec when:

- During task decomposition, a genuine design ambiguity surfaces
- The approach needs to be compared against alternatives before committing
- Stakeholder approval is missing and the decision requires formal documentation

## Approval Rule

Do not proceed to `task-planning` until the design artifact is approved or a documented authority source makes approval current for this class of work.
If the approved artifact is materially edited, treat approval as `stale` or `reapproval required` until approval truth is restored.
Use the approval materiality rubric from the shared canon instead of superficial diff size.

## Persistence Rule

Keep the approved design artifact recoverable for planning, review, and resume.
If it becomes stale, missing, conflicted, or superseded, repair or replace it before broad continuation.
If a newer design supersedes an older one, preserve enough lineage truth to identify the current canonical revision.
When work upgrades from lean to full, the approved design artifact becomes the current execution authority and prior lean spec/plan artifacts are no longer sufficient authority on their own unless explicitly rebuilt or remapped from the new design.

## Output

Use the smallest truthful status from the shared canon.
Follow the shared status escalation rules; use the shared stress or resume block when compact output would lose approval truth, artifact lineage, revision truth, or other resume-critical gate truth.
Expose only the minimal gate delta needed for handoff: `phase: spec`, `active: design_gate`, `blocked_by`, and `next`.

## Design Compression Rules

- write only what changes approval, task planning, implementation shape, sequencing, rollout, or verification
- prefer compact bullets over explanatory paragraphs unless paragraph form is the shortest truthful way to preserve a tradeoff
- do not create sections that would contain only generic restatement or obvious implementation detail
- if one design axis is already fixed, reference it briefly instead of elaborating it
- when one option is clearly dominant and no real alternative remains, record that fact briefly instead of fabricating an options matrix
- collapse non-goals, constraints, risks, and verification notes to single-line bullets when that preserves truth
- if `Proposed Approach` + `Decision Record` + `Acceptance Criteria` already preserve approval truth and give task-planning enough execution-shaping information, allow the full-route spec to stop there unless additional sections are needed to prevent ambiguity
- stop once another worker could derive task packets without needing architectural archaeology

## Pitfalls

1. **Writing a design spec that mirrors implementation instead of guiding it.** The spec should describe what behavior must exist, not how to build it. If your spec reads like pseudocode, you're writing implementation, not design.

2. **Approving a spec whose acceptance criteria are unverifiable.** "The system should be fast" is not a criterion. "p95 latency < 200ms at 100 req/s" is. Every acceptance criterion must map to a concrete measurement or observation.

3. **Letting the design spec grow to cover every possible future use case.** Design for what you know now. Future-proofing without concrete requirements produces over-engineered designs that are harder to change when the real future arrives.

4. **Skipping the "non-goals" section when scope is contested.** If the team disagrees about what's in scope, the non-goals section is the most important part of the spec. It makes the boundary explicit.

5. **Treating approval as a one-time event.** If the design is materially edited after approval, the old approval is stale. Re-approval is not bureaucracy — it's protecting against scope creep that nobody noticed.

## Do Not

- start broad implementation
- enter this gate when a time-boxed experiment is the truthful next step for reducing uncertainty; route to exploratory first
- turn the design artifact into a long essay by default
- rewrite already-sufficient user design authority just to normalize tone or format
- hide acceptance criteria in prose
- skip option context when real alternatives exist
- preserve sections whose only purpose is formal completeness rather than implementation-driving truth
- leave multiple plausible design revisions without naming the canonical one
