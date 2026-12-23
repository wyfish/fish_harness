     1|# CLAW-Inspired Migration Summary
     2|
     3|## Purpose
     4|
     5|This document records the stabilized migration outcome for `software-development/` after reviewing `https://github.com/ultraworkers/claw-code`.
     6|
     7|Status: historical reference for maintainers. Runtime authority remains the live skills and current shared canon files.
     8|
     9|The goal was not to clone claw-code's runtime, CLI, or implementation surface.
    10|The goal was to absorb its most reusable operating ideas into a Hermes-native engineering workflow pack.
    11|
    12|## Source Repository Studied
    13|
    14|- Repository: `ultraworkers/claw-code`
    15|- URL: `https://github.com/ultraworkers/claw-code`
    16|
    17|## Core Ideas Imported
    18|
    19|The migration retained the following ideas as the most reusable ones for Hermes skills:
    20|
    21|1. Explicit controller-visible truth state
    22|2. Readiness-first execution
    23|3. Packet-first delegation
    24|4. Transport is not truth
    25|5. Recovery before escalation
    26|6. Structured gate outcomes
    27|7. Resume-safe operation
    28|8. Compression without loss of truthfulness
    29|
    30|## Explicit Non-Goals
    31|
    32|This migration does not create:
    33|- a claw-code runtime clone
    34|- a parity layer
    35|- a runtime wrapper
    36|- a CLI adapter over claw-code
    37|- a Rust-port-in-Hermes implementation
    38|
    39|The pack remains Hermes-native.
    40|
    41|## Public Runtime Mental Model
    42|
    43|This is the final public runtime model for `software-development` v2:
    44|
    45|- 1 default entry:
    46|  - `claw-inspired-operator`
    47|- 2 routers:
    48|  - `engineering-fast-slow-router` for new work
    49|  - `engineering-workflow-router` for resumed or in-flight lean/full work
    50|- 3 lanes:
    51|  - `fast-path-execution`
    52|  - `lean-disciplined-execution`
    53|  - full lane = `design-spec` -> `task-planning` -> implementation
    54|- 2 gates:
    55|  - `dual-review`
    56|  - `final-verification`
    57|
    58|Compatibility/reference skills are retained for migration and documentation, but they are not part of the public runtime execution model.
    59|
    60|## Runtime Interpretation
    61|
    62|### Default entry
    63|`claw-inspired-operator` is the only default execution controller.
    64|It runs preflight, selects the correct router, follows the selected route, preserves required gates, and stops only at a truthful pause or verified completion.
    65|
    66|### Routers
    67|`engineering-fast-slow-router` classifies new work into `fast`, `lean`, or `full`.
    68|`engineering-workflow-router` determines the next lawful phase inside an existing lean/full lifecycle.
    69|
    70|### Lanes
    71|`fast-path-execution` is the smallest safe execution lane for tightly bounded low-risk work.
    72|`lean-disciplined-execution` is the compact but fully gated lane for medium-small non-trivial work.
    73|The full lane starts at `design-spec`, continues through `task-planning`, and then enters bounded implementation.
    74|
    75|### Gates
    76|`dual-review` is the mandatory task-level review gate.
    77|`final-verification` is the completion gate before any overall completion claim.
    78|
## Compatibility and Reference Surfaces

The following surface may still exist for documentation or shared-reference maintenance reasons:
- `workflow-shared-references`

It is not a runtime entrypoint.
It should not be presented as part of the primary execution model.

    89|## Naming and Positioning Rules
    90|
    91|Use these descriptions consistently:
    92|- `claw-inspired-operator` is the single default execution entry
    93|- `engineering-fast-slow-router` is the new-work router
    94|- `engineering-workflow-router` is the in-flight phase router
    95|- the pack has three execution lanes: fast, lean, full
    96|- the pack has two gates: review and final verification
    97|- compatibility/reference skills are outside the runtime mental model
    98|- the pack imports claw-code operating ideas, not its runtime surface
    99|- logs, tool chatter, and agent confidence are evidence inputs, not truth
   100|
Avoid these descriptions:
- multiple top-level execution entries
- `workflow-shared-references` as an execution controller
- claw-code clone

   108|- parity layer
   109|- direct port of the claw-code repo
   110|
   111|## Practical Effect On Daily Use
   112|
   113|After migration, the pack should feel like:
   114|- one controller-first engineering workflow
   115|- one public runtime model that is easy to teach and remember
   116|- one system where delegation is packetized and reviewable
   117|- one system where interruption and resume are normal rather than improvised
   118|- one system where completion claims are evidence-backed instead of conversational
   119|- routine execution that stays low-token by default
   120|
   121|Routine execution should stay low-token: default to compact state, load only the next required router/lane/gate skill, and treat orientation/helper layers as off-path unless the task is explicitly about workflow explanation, audit, or pack repair.
   122|
   123|## Remaining Follow-On Work
   124|
   125|The highest-value follow-on work is now:
   126|- keeping auxiliary docs aligned with the public runtime model
   127|- preventing compatibility surfaces from reappearing as co-equal runtime structure
   128|- continuing terminology cleanup across non-runtime support docs
   129|
   130|## One-Sentence Summary
   131|
   132|`software-development/` now applies claw-code's most reusable controller disciplines inside Hermes through one default entry, two routers, three lanes, and two gates, without pretending to clone claw-code's runtime.