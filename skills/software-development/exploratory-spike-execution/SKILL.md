---
name: exploratory-spike-execution
description: "Time-boxed exploratory spikes: reduce uncertainty, decide."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, exploratory, spike, prototype, experiment]
    related_skills: [claw-inspired-operator, engineering-workflow-router, lean-disciplined-execution, design-spec]
    allowed-tools: [write_file, patch, terminal, read_file, search_files, execute_code, browser_navigate, browser_console, browser_snapshot, browser_click, browser_type, process, todo]  # no session_search, skill_manage — exploratory spikes are disposable
---

# Exploratory Spike Execution

## Role

Exploratory lane for uncertainty-reduction work.
Use when the primary goal is to learn, compare, or de-risk through a bounded experiment rather than deliver production-ready implementation.

This skill supersedes the old standalone `spike` skill. All spike/experiment work now routes through this unified exploratory lane.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-lane-context.md`
## Enter When

Use this lane when any are true:
- feasibility must be tested before truthful implementation planning
- two or more libraries, approaches, or interfaces must be compared by experiment
- a minimal prototype is the shortest truthful step to reduce uncertainty
- observed runtime behavior is needed to clarify requirements or design direction
- the intended output is a keep/discard or promote decision, not production completion

### No-Brief Mode (Lightweight Exploration)

Use when the exploration goal is loosely defined — just investigate, think, or
compare options without committing to formal artifacts. No brief required.

**Activation:** State the topic. The exploration begins without a brief artifact.

**When to use:**
- "How does the current auth system work?"
- "What would it take to switch from Redis to Kafka?"
- "Compare these three libraries for CSV export"
- Any open-ended investigation where writing a brief would be premature

**When NOT to use:**
- Clear hypothesis and success criteria → use full exploratory with brief
- Work will likely produce production code → route to lean instead
- Stakeholders need a formal decision document → use full exploratory

**Runtime contract:**
- Investigate codebase, read files, search patterns, compare options
- No artifacts required — lightweight closeout with keep/discard/next decision
- Can transition to full exploratory (with brief) or lean/full when direction clears

**Closeout:**
- If insights crystallize → transition to lean/full with recommendation
- If bounded experiment needed → transition to full exploratory with brief
- If topic exhausted → lightweight closeout: "keep investigating X, discard Y, next: Z"
- No formal result artifact required for no-brief closeout

## Required Flow

1. confirm exploratory route authority from the router
2. create or repair exploration authority
3. run a time-boxed experiment
4. capture observed result and decision
5. either stop, run one bounded follow-up experiment, or upgrade to `lean` or `full`

## Exploration Authority

Full exploratory mode requires an `exploration brief`. No-Brief Mode is the explicit exception: state the topic and preserve only the lightweight closeout (keep/discard/next); do not later imply that a formal brief existed.

A full brief must preserve:
- objective
- hypothesis
- approach
- timebox
- evidence target
- keep/discard decision rule
- canonical next

The brief may stay compact.
Do not inflate it into a design spec.

## Spike Decomposition (Given/When/Then)

When the exploration has multiple independent questions, decompose into 2-5 bounded spikes. Frame each as Given/When/Then:

| # | Spike | Validates (Given/When/Then) | Risk |
|---|-------|----------------------------|------|
| 001 | websocket-streaming | Given a WS connection, when LLM streams tokens, then client receives chunks < 100ms | High |

**Spike types:**
- **standard** — one approach answering one question
- **comparison** — same question, different approaches (shared number, letter suffix `a`/`b`/`c`)

**Order by risk.** The spike most likely to kill the idea runs first.

**Skip decomposition** only if the user already knows exactly what they want to spike — treat their idea as a single spike.

## Research Step (per spike)

Before building, research enough to pick the right approach:

1. Surface competing approaches if there is real choice (table: Approach, Tool/Library, Pros, Cons, Status)
2. Pick one and state why. If 2+ are credible, build quick comparison variants within the spike.
3. Skip research for pure logic with no external dependencies.

Use `web_search` to find candidates, `web_extract` to read docs, `terminal` to check installed versions.

## Runtime Rules

- keep experiments minimal, bounded, and disposable by default
- optimize for learning per minute and learning per token
- prefer direct evidence that answers the hypothesis
- bias toward something interactive: a runnable CLI, a minimal HTML page, a small web server, or a unit test with recognizable assertions — not just a log line that says "it works"
- depth over speed: test edge cases, follow surprising findings; a verdict is only trustworthy when the investigation was honest
- record only the smallest context needed for truthful resume
- use `todo` only when the exploration has multiple bounded steps
- do not expand into broad implementation under exploratory cover
- do not harden, polish, or generalize prototype code unless that work is itself part of the hypothesis
- if a first experiment answers the question, stop rather than ceremonial over-exploration
- if a follow-up experiment is needed, restate only the changed hypothesis or decision rule delta
- exploratory is for uncertainty reduction, not for bypassing implementation discipline

## Comparison Spikes

When two approaches answer the same question, build them back to back, then do a head-to-head:

| Dimension | Approach A | Approach B |
|-----------|-----------|-----------|
| Quality | ... | ... |
| Setup complexity | ... | ... |
| Performance | ... | ... |

Declare a winner with rationale. If neither clearly wins, state the tradeoff.

## Result Rules

The default outcome is an `exploration result`, not a completion claim.

**Verdict taxonomy (use one per spike):**
- **VALIDATED** — the core question was answered yes, with evidence
- **PARTIAL** — it works under constraints X, Y, Z; document them
- **INVALIDATED** — doesn't work, for this reason. This is a successful spike.

Use the shared base outcome schema and add only the exploratory result delta: hypothesis/experiment summary, verdict, keep-discard-inconclusive decision, and recommendation.

If the result justifies implementation:
- upgrade to `lean` when bounded implementation is now clear
- upgrade to `full` when design authority is now needed for broader work
- if reroute is not yet authorized, use the shared exploratory reroute-ready hold shape instead of pretending the primary exploratory question is still unresolved
- any additional exploration after implementation is already recommended must be framed as a new bounded follow-up question or comparison delta

Do not treat exploration evidence as production verification.

## Closeout Rule

Before closing the exploratory lane, confirm:
- the hypothesis was tested or truthfully left inconclusive
- the evidence target was reached or the shortfall is stated
- the keep/discard decision is explicit
- the next route or stop decision is explicit

This closeout replaces production-style final verification for pure exploratory work.

## Status Policy

Use the shared status canon.
Keep only the exploratory-local phase/activity values:
- `route: exploratory`
- `phase: exploration`
- `active: brief | experiment | result | reroute`

When exploratory evidence already supports implementation but reroute is still waiting on explicit user authorization, prefer the shared `Exploratory reroute-ready hold block` with `active: reroute`.

When low-token mode is active, prefer compact status blocks per `workflow-shared-references/references/compact-output-policy.md`. Preserve route truth and uncertainty-reduction evidence — compress transitions and narrative.

## Handoff Rules

Upgrade out of exploratory when:
- the uncertainty reduction goal is satisfied
- implementation is now the truthful next step
- broader design authority is now required

Stay exploratory only while learning is the main work product.

### Lean Implementation Handoff

When exploratory result is VALIDATED and the next route is `lean`, produce a minimal handoff artifact before rerouting:

1. **Validated approach summary**: what worked, core mechanism, and key evidence
2. **Spike constraints / known limits**: what the spike did NOT test (edge cases, scale, failure modes)
3. **Artifact advisory**: which spike artifacts are advisory prototypes vs discard-on-touch (e.g., spike code is disposable; spike config or API contract discovery may inform the lean spec)
4. **Lean spec seed**: the narrowest spec basis — objective, acceptance criteria discovered during the spike, and any non-obvious implementation constraint

This handoff becomes the lean execution authority input. The lean lane operator (`lean-disciplined-execution`) may adopt, refine, or replace it — but should not discard spike-validated acceptance criteria without explicit reason.

## Frontier Mode (What to Spike Next)

When spikes already exist and the user asks what to spike next, load `references/frontier-mode.md` for discovery patterns (integration risks, data handoffs, gaps, alternatives) and proposal format.

## Pitfalls

1. **Letting the spike drift past its timebox.** A spike that runs for 3 days is no longer a spike — it's an unplanned implementation. Set a hard time limit before starting, and close out when it expires even if the answer is INCONCLUSIVE. An inconclusive spike with a clear next question is better than an open-ended exploration.

2. **Treating spike code as production code.** Spike code should be disposable by default. If the spike result is VALIDATED and you upgrade to lean, rewrite the implementation from the approved spec, not from the spike code. The spike proved feasibility; the implementation proves correctness.

3. **Skipping the closeout.** Every spike must close with an explicit verdict (VALIDATED/PARTIAL/INVALIDATED), an explicit keep/discard decision, and an explicit next route or stop decision. An unclosed spike leaves the project in an ambiguous state.

## Do Not

- use this lane when the route is clearly `fast`
- use this lane when the route is clearly `lean` implementation
- use this lane when the route is clearly `full` and the truthful next step is design, not experiment
- use exploratory work after broad implementation is already authorized and uncertainty is no longer the main problem
- require a full design artifact before a truthful spike
- claim production completion from exploratory evidence alone
- convert exploratory code into production authority without rerouting
- let exploratory work drift without an explicit timebox or stop condition
