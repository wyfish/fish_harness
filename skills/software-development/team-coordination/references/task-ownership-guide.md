# Task Ownership Guide

When the pack's `task-planning` produces tasks for a team:

## Assigning Tasks

```text
Task Plan: CSV Export Feature (team of 3)
=========================================

T1: Backend CSV generation endpoint
  owner: @alice
  estimate: 4h
  depends_on: none
  review_by: @bob (human) + dual-review

T2: Frontend export button + download
  owner: @bob
  estimate: 3h
  depends_on: T1 (can start after API contract defined)
  review_by: @alice (human) + dual-review

T3: Column selection UI
  owner: @carol
  estimate: 5h
  depends_on: T1
  review_by: @alice (human) + dual-review

T4: Integration test + docs
  owner: @alice
  estimate: 2h
  depends_on: T1 + T2 + T3
  review_by: @bob (human) + dual-review
```

**Ownership conventions:**
- Exactly one owner per task. Shared ownership = nobody owns it.
- Owner is responsible for implementation AND for getting review.
- Tasks that depend on each other must declare the dependency explicitly.
- Independent tasks CAN run in parallel — state this explicitly.

## Working on Someone Else's Task

If you need to contribute to a task you don't own:
1. Comment on the task thread first
2. Create a sub-branch from the owner's feature branch
3. Open a PR into the owner's branch, not `main`
4. Owner reviews and merges the sub-PR, then continues
