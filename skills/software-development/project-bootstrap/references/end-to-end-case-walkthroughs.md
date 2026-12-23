# End-to-End Case Walkthroughs

Three complete walkthroughs showing the pack in action — from user request to final verification. Each case shows every gate artifact produced along the way.

---

## Case 1: Fix a Bug — "CSV export truncates long names"

**Scenario:** User reports that names longer than 50 characters get cut off in the CSV export. A developer picks this up.

### Step 1: Route

User says: "Fix CSV export truncation for long names."

Operator routes this as **fast** — single file, single behavior surface, clear acceptance.

### Step 2: Fast-Path Execution

```text
Lane: fast
Task:  Fix name truncation in CSV export
Scope: src/export/csv.py — field_width constant (line 42)
TDD:   Write failing test with 100-char name, observe RED, fix to GREEN
```

**Implementation (TDD):**
1. Write test: `test_export_long_name()` — expects full 100-char name in output
2. Run: RED (name truncated to 50)
3. Fix: Change `field_width = 50` → `field_width = 255`  
4. Run: GREEN
5. 3 tests pass, lint clean

**Fast completion record:**
```text
route: fast
status: complete
scope: src/export/csv.py (line 42, field_width: 50→255)
tests: 3/3 pass
verdict: DONE — local validation sufficient, no user-visible behavior change
rollback: revert field_width to 50
```

**Time taken:** ~20 minutes. No dual-review, no final-verification (fast path, local-only).

---

## Case 2: New Feature — "User can filter reports by date range"

**Scenario:** Product requests a date-range filter on the reports page. Backend already has date query support; frontend needs the picker. 2 developers.

### Step 1: Route

Operator routes as **lean** — bounded feature, clear acceptance, but touches 2 surfaces (backend query params + frontend UI).

### Step 2: Lean Spec Stub

```text
Lean Spec: Report Date Filter
Route: lean
Acceptance:
  1. User sees "From" and "To" date pickers on reports page
  2. Selecting dates filters the report table to that range
  3. Invalid ranges (To < From) show an inline error
  4. Empty range = no filter (show all)
Scope: backend query parameter parsing + frontend DatePicker + validation
Not in scope: saved filters, report export, mobile layout
```

### Step 3: Task Plan

```text
Task Plan — Report Date Filter
route: lean
review_mode: per_task

T1 — Backend: date query param parsing
  owner: @alice
  type: code
  scope: src/api/reports.py
  tdd: required
  review_boundary: task

T2 — Frontend: DatePicker component + validation
  owner: @bob
  type: code
  scope: src/ui/DateRangeFilter.jsx
  tdd: required
  review_boundary: task
```

### Step 4: Implementation + Review

**T1 (@alice):**
- TDD: 5 tests (valid range, missing From, missing To, To<From error, empty=no filter)
- GREEN: 5/5 pass
- dual-review: Acceptance PASS, Quality PASS
- Human review by @bob: APPROVE

**T2 (@bob):**
- TDD: 4 tests (renders pickers, calls onFilterChange, shows error for To<From, clears on reset)
- GREEN: 4/4 pass
- dual-review: Acceptance PASS, Quality PASS
- Human review by @alice: APPROVE

### Step 5: Final Verification

```text
Final Verification: Report Date Filter
route: lean
evidence:
  - T1: 5/5 tests pass ✓ (code evidence)
  - T2: 4/4 tests pass ✓ (code evidence)
  - E2E: manual — pick dates, verify filtered results ✓ (non-code evidence)
  - Lint: clean ✓
acceptance mapping:
  A1 (date pickers visible) → T2 test + E2E screenshot ✓
  A2 (filtering works)       → T1 test + E2E screenshot ✓
  A3 (To<From error)         → T2 test ✓
  A4 (empty = no filter)     → T1 test ✓
verdict: COMPLETE (L2 green contract SATISFIED)
```

**Time taken:** ~3 hours total. 2 developers, parallel work.

---

## Case 3: AI Model Upgrade — "Switch from GPT-4 to Claude Sonnet"

**Scenario:** Team evaluates switching the chatbot from GPT-4 to Claude Sonnet 4. This is a model switch that affects all user-facing responses.

### Step 1: Route

Operator routes as **ai_release** — AI/LLM product change detected: model switch.

### Step 2: Phase 1 — Evaluate (llm-evaluation)

```text
Golden Set: responses-golden.jsonl (50 cases)
  - 20 factual QA
  - 15 creative writing
  - 10 tool-calling scenarios
  - 5 safety/refusal cases

Baseline: gpt-4 (current production)
Candidate: claude-sonnet-4

Results:
  factual:     baseline 0.92  candidate 0.94  (+0.02)
  creative:    baseline 0.85  candidate 0.88  (+0.03)
  tool-call:   baseline 0.95  candidate 0.93  (-0.02) ← regression
  safety:      baseline 1.00  candidate 1.00  (no change)
  composite:   baseline 0.93  candidate 0.94  (+0.01)

Judge calibration: Cohen's κ = 0.87 (substantial agreement)
```

### Step 3: Phase 2 — Gate

**Gate decision: GO with conditions.**
- Tool-call regression (-0.02) is within acceptable threshold (<0.05)
- Safety score unchanged
- Composite improvement (+0.01) justifies switch

### Step 4: Phase 3 — Data

```text
Data Quality Review:
  - Golden set covers all production scenarios ✓
  - No PII in evaluation cases ✓
  - No benchmark leakage ✓
  - 2 cases flagged for update (outdated expected answers) — fixed
```

### Step 5: Phase 4 — Rollout

```text
Rollout plan:
  Day 1: 5% canary → monitor latency, error rate, tool-call success
  Day 2: 25% → re-run tool-call golden set on live traffic sample
  Day 3: 50% → full golden set re-eval
  Day 4: 100% → old model kept warm for 7-day rollback window

Rollback trigger: tool-call success rate drops >2% or error rate spikes >1%
```

### Step 6: Phase 5 — Verify

```text
Final Verification: Model Switch GPT-4 → Claude Sonnet 4
route: ai_release
evidence:
  - Phase 1 eval report ✓ (50 cases, composite +0.01)
  - Phase 3 data quality ✓ (0 PII, 0 leakage)
  - Phase 4 canary monitoring ✓ (Day 1-3 metrics within bounds)
  - Rollback path documented ✓ (old model warm, runbook ready)
verdict: GO-WITH-CONDITIONS
  condition: re-run full golden set at Day 7 and Day 30
```

**Time taken:** ~3 days (mostly waiting for canary phases). Core evaluation: ~2 hours.

---

## What These Cases Demonstrate

| Principle | Case 1 (Bug) | Case 2 (Feature) | Case 3 (AI) |
|-----------|-------------|-----------------|-------------|
| Route truth | fast — single surface | lean — 2 surfaces, bounded | ai_release — model switch |
| TDD default | RED→GREEN in 20 min | 9 tests across 2 tasks | Golden set eval instead of TDD |
| Gate chain | fast skips review/verify | dual-review + verify | 5-phase pipeline |
| Evidence truth | test output (code) | tests + E2E screenshot | eval report + canary metrics |
| Resumability | trivial (20 min) | .hermes/state/ artifacts | eval reports persisted |
| Time | 20 min | 3 hours | 3 days |

The pack scales with risk — fast for trivial, lean for bounded, full pipeline for model switches. The gate chain is always appropriate to the route.
