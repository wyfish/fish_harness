# Auxiliary Skills Patch Audit — 2026-04-20

## Scope

Audit target:
`~/.hermes/skills/software-development/`

Scoped objective:
Document the recent claw-inspired consistency patches applied to these auxiliary skills only:
- `requesting-code-review`
- `systematic-debugging`
- `test-driven-development`

This is a maintainer-facing delta audit, not a full-pack re-audit.
It records what changed, why the changes matter, and what lower-priority follow-up remains.

## Background

A prior pack audit identified that the main execution spine was materially aligned, while several adjacent skills still lagged behind the controller-first, packet-first, evidence-first model.

The main concerns were:
- adjacent skills still relied on older prose-first or tool-first framing
- packet readiness was weaker outside the core operator/review/verification spine
- recovery language and canonical-state handling were inconsistent in debugging and TDD lanes
- some skills still risked being interpreted as standalone completion flows rather than gated helper lanes inside the broader pack

This patch round addressed those gaps with minimal high-value edits rather than full rewrites.

## Summary Verdict

Overall scoped result:
SUBSTANTIALLY IMPROVED.

These three auxiliary skills now align much more closely with the pack's controller truth model.
They are not identical to the top-level operator skills, but they now behave like bounded lanes inside the same operating system rather than adjacent standalone methodologies.

## Skills Reviewed

Patched skills:
- `requesting-code-review`
- `systematic-debugging`
- `test-driven-development`

Reference style and vocabulary source:
- `docs/maintainers/STYLE-GUIDE.md`

Related prior audit:
- `docs/maintainers/CLAW-CONSISTENCY-AUDIT.md`

## Cross-Skill Improvements Observed

Across the three patched skills, the following alignment improvements are now present in materially stronger form:

1. Packet minimums are explicit.
   Each skill now states a minimum packet or minimum controller-visible input set required before truthful work can continue.

2. Blocked states are explicit.
   Each skill now has a clearer "do not pretend progress exists" rule when the packet, intent, or evidence is inadequate.

3. Next allowed step is operationalized.
   The skills now guide recovery toward packet repair, reproduction, rerun, or routing back to spec/planning rather than vague continuation.

4. Evidence is treated as evidence, not as narrative confidence.
   Tool outputs, tests, logs, and review results are framed more clearly as evidence inputs that still depend on packet clarity and workflow context.

5. These skills are now better bounded as helper lanes.
   They no longer read as if they independently define project completion. They fit more cleanly under surrounding review and final-verification gates.

## Skill-by-Skill Notes

### 1. `requesting-code-review`

#### High-value changes applied

1. Added a minimum review packet concept.
   The skill now requires, in substance, a controller-visible minimum set including review type, task/change scope, acceptance intent, changed surfaces, prior checks, and expected verdict framing.

2. Added controller preflight before noisy review work.
   The skill now checks review readiness before defaulting into diff capture, checks, or reviewer dispatch.

3. Clarified gate ownership.
   The skill now more clearly acts as a quality-review helper lane unless explicitly routed otherwise. It does not silently replace the broader dual-review contract.

4. Added stale-evidence discipline.
   Review evidence is now treated as stale after code changes unless explicitly rerun and revalidated.

#### Why this matters

Before the patch, `requesting-code-review` still leaned somewhat toward a pre-commit or diff-first review pipeline.
After the patch, it behaves much more like a controller-invoked review lane that requires packet sufficiency, preserves gate ownership, and avoids carrying old review verdicts across code changes without rerun evidence.

#### Current alignment judgment

Current state:
HIGH ENOUGH FOR PRACTICAL PACK USE.

It now fits the pack's review semantics much better, especially around packet readiness, blocked states, and evidence freshness.

#### Remaining minor follow-up

Optional future improvements:
- add a formal standalone review-packet template file for this skill
- align review outcome wording even more tightly with `dual-review` artifact vocabulary

These are polish improvements, not critical blockers.

### 2. `systematic-debugging`

#### High-value changes applied

1. Added a minimum debugging packet.
   The skill now explicitly requires issue, reproduction, symptom/error, suspected surfaces, gathered evidence, current hypothesis state, and required output shape before meaningful investigation can proceed.

2. Added a controller-managed debugging lane contract.
   The skill now frames debugging as explicit phases:
   - reproduction
   - investigation
   - hypothesis test
   - implementation
   - verification

3. Added explicit blocked-state behavior when the packet is too weak.
   Instead of pretending debugging is underway, the skill now routes to packet repair with explicit readiness and evidence insufficiency language.

4. Added failure-class routing guidance.
   The skill now more explicitly maps classes like implementation defect, verification failure, environment/setup issue, packet ambiguity, unexpected scope expansion, and unknown to different recovery moves.

5. Strengthened route-back rules.
   If the problem expands beyond isolated bug repair or requires broader design change, the skill now routes back toward planning or spec rather than letting the debug lane absorb all scope growth.

6. Strengthened TDD integration.
   The skill now more clearly states that implementation should not begin without a failing regression test or equivalent reproducible check unless explicitly waived.

#### Why this matters

Before the patch, `systematic-debugging` already had strong debugging discipline, but it still read more like a standalone debugging doctrine than a recovery lane embedded in a controller-driven pack.
After the patch, it behaves much more like a first-class recovery workflow with explicit packet requirements, blocked-gate semantics, and route-back behavior.

#### Current alignment judgment

Current state:
HIGHER THAN BEFORE AND GOOD ENOUGH FOR PACK RECOVERY USE.

It now preserves much more of the controller truth model during debugging and resume scenarios.

#### Remaining minor follow-up

Optional future improvements:
- add a reusable debug outcome template artifact
- add even stronger stale-evidence language after implementation changes and reruns

Again, these are refinements rather than urgent gaps.

### 3. `test-driven-development`

#### High-value changes applied

1. Added pack alignment framing.
   The skill now explicitly states that TDD is implementation-discipline evidence, not a standalone completion verdict.

2. Added a minimum TDD packet.
   The skill now requires a task/change identifier, approved behavior or acceptance excerpt, test surface, test command, code-state note, and required output format before meaningful RED/GREEN work proceeds.

3. Added a controller-visible TDD outcome artifact.
   The skill now includes structured fields such as RED status, GREEN status, REFACTOR status, packet readiness, resume state, evidence status, blocking gate, canonical outcome, and next allowed step.

4. Strengthened approved-intent linkage.
   Tests must now be derived from approved behavior in the spec or task packet rather than reverse-engineered from whatever the current implementation already does.

5. Added invalid-RED handling.
   If RED was not truthfully observed, the skill now instructs the controller to mark the state invalid and route to repair and rerun rather than pretending TDD was satisfied.

6. Strengthened the debugging handoff boundary.
   The skill now says more clearly that bug-fix TDD remains invalid when implementation started before the failing test existed unless the path is explicitly reset.

7. Clarified that TDD completion is not project completion.
   Surrounding review and final-verification gates still apply when required by the workflow.

#### Why this matters

Before the patch, `test-driven-development` had strong doctrine but weaker integration with the pack's packet, gate, and canonical-outcome language.
After the patch, it behaves much more like a disciplined evidence-producing lane under controller supervision rather than a morally self-contained method.

#### Current alignment judgment

Current state:
HIGHER AND NOW MATERIALLY PACK-INTEGRATED.

It is now much easier to use TDD truthfully in the broader workflow without conflating "GREEN happened" with "the project is done."

#### Remaining minor follow-up

Optional future improvements:
- add a dedicated TDD outcome template file
- harmonize a few remaining phrases with the pack's most canonical status-block wording if desired

These are consistency upgrades, not major design issues.

## Net Effect On The Pack

This patch round materially reduces the biggest secondary-surface consistency gap identified in the earlier audit.

Before this round:
- primary spine: materially aligned
- auxiliary review/debug/TDD lanes: partially aligned

After this round:
- primary spine: materially aligned
- auxiliary review/debug/TDD lanes: substantially more aligned and operationally compatible with the same controller model

Practical effect for maintainers:
- less semantic drift between core and auxiliary skills
- stronger packet-first behavior outside the main operator chain
- clearer recovery routing when packet or evidence quality is weak
- fewer places where a helper lane can be mistaken for an end-to-end completion lane

## What Still Remains Outside This Scoped Patch

Not addressed in this document:
- top-level pack docs such as `README.md`, `README.zh-CN.md`, and `DESCRIPTION.md`
- any broader unification pass across all ancillary skills
- optional template extraction for the new debug/TDD/review outcome shapes

These remain reasonable next steps if the goal is pack-wide documentation and onboarding consistency.

## Recommended Next Priority

Within the same directory, the next highest-value maintenance target is:
- update top-level documentation to reflect the now-stronger controller-first, packet-first, evidence-first behavior already present in the skills

If maintainer bandwidth is limited, this can be postponed.
The runtime skills are now in a significantly better state than the docs that describe them.

## Bottom Line

This was a successful minimal high-value patch round.

`requesting-code-review`, `systematic-debugging`, and `test-driven-development` now fit the software-development pack much more cleanly as:
- controller-aware helper lanes
- packetized and recoverable workflows
- explicit blocked-state and next-step systems
- evidence-producing components that do not overclaim completion

The largest remaining gap after this scoped patch is documentation harmonization, not core workflow behavior.
