     1|## Codex / Kimi / Hermes Defaults
     2|
     3|Core runtime model:
     4|1. Use `claw-inspired-operator` as the single default execution entry and controller.
     5|2. Route new work with `engineering-fast-slow-router`.
     6|3. Route resumed or in-flight lean/full work with `engineering-workflow-router`.
     7|4. Use three execution lanes:
     8|   - `fast-path-execution`
     9|   - `lean-disciplined-execution`
    10|   - full lane = `design-spec` -> `task-planning` -> implementation
    11|5. Use two gates:
    12|   - `dual-review`
    13|   - `final-verification`
    14|
    15|Core execution defaults:
    16|6. Keep the lightest safe lane, but do not collapse required gates.
    17|7. Treat logs, diffs, and tool chatter as evidence inputs, not truth.
    18|8. Do not claim completion without evidence-backed verification.
    19|9. Default ordinary state should stay compact: `route`, `phase`, `active`, `blocked_by`, `next`.
    20|10. Expand only when recovery, delegation, review, or final verification truth depends on more detail.
    21|11. If checks or review fail, repair the narrowest confirmed cause, rerun the blocked check or gate, and repair any broken persistence boundary before continuing.
    22|12. If evidence conflicts, keep the outcome explicit as conflicted or needing reconciliation rather than smoothing it over.
    23|13. For feature, bugfix, and behavior-change implementation, use TDD by default unless explicitly waived.
    24|
    25|Compatibility note:
    26|- `workflow-shared-references` is reference-only; `claw-inspired-operator` is the sole execution controller.
    27|- None of them should be treated as runtime peers of `claw-inspired-operator`.
    28|
    29|Execution summary:
    30|Use one default entry, two routers, three lanes, and two gates. Keep ordinary reporting compact, preserve truthful gates and evidence, and continue until a real pause or evidence-backed completion.