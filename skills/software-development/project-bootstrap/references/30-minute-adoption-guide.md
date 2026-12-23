# 30-Minute Adoption Guide

Use this guide to introduce the software-development workflow pack to a team without making them read every skill.

## Agenda

| Minute | Topic | Outcome |
|---|---|---|
| 0-5 | Why the pack exists | Team understands it prevents skipped design/review/verification, not that it adds ceremony for its own sake |
| 5-10 | Eight routes | fast, exploratory, investigation, lean, full, hotfix, ai_release, audit with one example each |
| 10-15 | Gates | design, plan, dual-review, final-verification; fast/lean compact modes |
| 15-20 | Live demo | Run one tiny fast task and one lean task stub |
| 20-25 | Team policy | Choose solo-fast, team-standard, or regulated mode |
| 25-30 | First pilot | Pick one feature, owner, evidence path, and retrospective date |

## Talking Points

- Start with `claw-inspired-operator`; do not manually pick skills unless the next gate is obvious.
- Fast is for cheap local work, not for all small-looking work.
- Lean is the default for bounded product work.
- Full is for architecture, sequencing, migration, security, or rollout tradeoffs.
- Exploratory work produces a result and reroute decision, not production completion.
- Final verification is where the pack refuses false completion.

## First Demo

1. Tiny typo or message change -> expect fast/ultra-small output.
2. One bounded feature -> expect lean compact spec/task/review/final verification.
3. Show one missing-evidence example -> expect NOT YET COMPLETE.

## Team Decisions to Make

- Where are specs/plans/reviews stored?
- What CI checks are mandatory before review?
- Which tasks require E2E evidence?
- Who can approve full-route design specs?
- What evidence must be retained for customer-facing changes?
- Which operating mode applies by default: solo-fast, team-standard, or regulated?

## Adoption Success Criteria

After one week, the team should be able to show:
- at least one completed fast task with compact evidence
- at least one lean task with review and final verification
- one example where the pack correctly refused or delayed completion
- one retrospective item turned into a pack/process improvement
