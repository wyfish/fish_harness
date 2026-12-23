<!-- TRIAGED 2026-08-20: describes cross_task_validator.py, which were deleted in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# Phase 3a: Cross-Task Semantic Validation (v3.0)

After collecting individual task results, validate that the combined outputs are semantically consistent. Individual subagents test their own code — cross-task validation catches integration bugs before review.

## Run Validation

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Validation Categories

| Category | Severity | Detection |
|----------|----------|-----------|
| api_conflict | BLOCKER | Same endpoint defined by multiple tasks |
| semantic_conflict | BLOCKER | Same type/function exported by multiple tasks with incompatible signatures |
| type_missing | WARNING | Type imported by one task but not exported by any |
| invariant_divergence | WARNING | Inconsistent error handling, auth patterns, or pagination across tasks |

## What It Checks

- **API contracts** — Does T1's `/api/users` endpoint match what T2's frontend expects? Multi-language: Python FastAPI/Flask, JS Express, TS Next.js, Go Gin
- **Type consistency** — Does T1 export `User {email: string}` and T2 import `User {email: string}`? Detects type drift across task boundaries
- **Behavioral invariants** — Do all tasks follow the same error format, auth pattern, pagination convention?
- **Semantic conflicts** — Did two tasks independently define the same function with different signatures?

## Verdict

BLOCKER-level issues prevent proceeding to review. WARNING-level issues are noted but don't block.

## Pitfall: False Positives

The validator uses regex-based pattern matching — it can misidentify API endpoints (commented-out code, string literals containing `@app.get`), flag types that are intentionally re-exported, or report invariant divergence for legitimate architecture decisions (different error formats for internal vs external APIs). Treat BLOCKER findings as signals to investigate, not automatic truth. Verify each finding manually before blocking review.

## Pitfall: Tuple Unpacking Bug

> *(cross_task_validator.py deleted 2026-08-20 — API-contract conflict checking is covered by pre_dispatch_validator)*

## Validation Rules

1. **API contract consistency.** If Task T1 exposes `POST /api/orders` with schema S1, and Task T2 calls `POST /api/orders` with schema S2, S1 must be a superset of S2.
2. **Type compatibility.** If T1 exports `Order` type and T2 imports it, the exported and imported types must match (field names and types).
3. **Data flow integrity.** If T3 consumes output from T1+T2, verify the combined inputs cover all required fields.
4. **Import path validity.** All cross-task imports must resolve against the merged file tree.

## Pitfalls
1. **False positive on intentionally divergent types.** API v1→v2 migrations intentionally change schemas. Mark these as `expected_diff` in plan.json.
2. **Regex-based matching misses semantic conflicts.** Two tasks may both define `status: string` with different allowed values. Cross-task validator catches structural but misses semantic conflicts.
3. **Large repo timeout.** Cross-task validation scans all changed files across all tasks. For >50 files, restrict to `changed_files` only — skip full repo scan.
