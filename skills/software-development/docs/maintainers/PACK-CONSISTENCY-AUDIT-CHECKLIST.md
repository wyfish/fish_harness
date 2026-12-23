     1|# Pack Consistency Audit Checklist
     2|
     3|Use this checklist after patching software-development skills to catch regressions in the single-entry, low-token, gated workflow design.
     4|
## Entry Purity
- [ ] `claw-inspired-operator` is the only primary execution controller
- [ ] `workflow-shared-references` is reference-only
- [ ] no deleted compatibility surface remains in active docs/checklists/templates
- [ ] no other skill describes itself as a top-level execution entry
- [ ] maintainer/reference docs explicitly mark themselves as non-runtime guidance when discussing historical structure

    13|## Router Purity
    14|- [ ] new-work routing points to `engineering-fast-slow-router`
    15|- [ ] resumed lean/full routing points to `engineering-workflow-router`
    16|- [ ] no third runtime router is introduced
    17|- [ ] complexity-upgrade triggers are documented for route escalation
    18|
    19|## Runtime Load Discipline
    20|- [ ] routine execution does not preload orientation/reference skills
    21|- [ ] `low-token-execution-mode` is treated as policy, not a competing route
    22|- [ ] support skills do not replace the controller or bypass gates
    23|- [ ] maintainer/reference docs do not imply extra routine runtime loading beyond controller + next required router/lane/gate
    24|
    25|## Gate Integrity
    26|- [ ] full route still requires `design-spec` -> `task-planning` -> `dual-review` -> `final-verification`
    27|- [ ] fast and lean routes still end in truthful final verification
    28|- [ ] no skill claims completion without `final-verification`
    29|
    30|## Artifact Truthfulness
    31|- [ ] design-spec requires acceptance criteria and decision context
    32|- [ ] task plans require bounded tasks and explicit TDD status
    33|- [ ] non-code tasks are labeled truthfully
    34|- [ ] final verification maps acceptance criteria to evidence
    35|- [ ] skipped or unavailable checks require disclosure
    36|
    37|## Residue Cleanup
    38|- [ ] no broken skill names remain in active docs/templates
    39|- [ ] no compatibility skill is shown as a normal execution peer in examples
    40|- [ ] no duplicated pack-topology explanation is required during routine execution
    41|
    42|## Sign-off
    43|```text
    44|Consistency audit
    45|- result: <pass | fail>
    46|- regressions: <none | list>
    47|- follow_up: <none | required patches>
    48|```
    49|