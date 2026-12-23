# Pre-Dispatch Validator Test Suite

Test cases for `autonomous-multi-agent/scripts/pre_dispatch_validator.py`. Run after any change to the validator or the plan.json schema.

## Running

```bash
python3 autonomous-multi-agent/scripts/pre_dispatch_validator.py <plan.json>
python3 autonomous-multi-agent/scripts/pre_dispatch_validator.py <plan.json> --json
python3 autonomous-multi-agent/scripts/pre_dispatch_validator.py <plan.json> --phase 1
```

## Test Cases (10)

### Case 1: Clean — two disjoint tasks
Two parallel-eligible tasks with no overlapping files or resources.
- **Input**: T1(`files=["src/backend/api.py"]`), T2(`files=["src/frontend/App.jsx"]`)
- **Expected**: exit 0, output contains "CLEAN"

### Case 2: File overlap — BLOCKER
Two parallel tasks share a file.
- **Input**: T1(`files=["src/shared/utils.py", "src/backend/api.py"]`), T2(`files=["src/shared/utils.py"]`)
- **Expected**: exit 1, output contains "BLOCKED", conflict type "file_overlap"

### Case 3: DB table overlap — BLOCKER
Two parallel tasks touch the same database table.
- **Input**: T1(`db_tables=["users","sessions"]`), T2(`db_tables=["users","invoices"]`)
- **Expected**: exit 1, output contains "BLOCKED", conflict type "db_table_overlap"

### Case 4: API contract overlap — WARNING only
Two parallel tasks share an endpoint but exit 0 (warnings only).
- **Input**: T1(`endpoints=["POST /api/auth"]`), T2(`endpoints=["POST /api/auth", "GET /api/profile"]`)
- **Expected**: exit 0, output contains "WARNINGS"

### Case 5: Mixed parallel + serial — clean
One parallel task, one serial task with same files (serial tasks excluded from checks).
- **Input**: T1(parallel_eligible=true), T2(parallel_eligible=false, depends_on=["T1"], same files)
- **Expected**: exit 0, output contains "CLEAN"

### Case 6: JSON output mode
Validator produces valid JSON.
- **Input**: any valid plan with --json flag
- **Expected**: exit 0, stdout is valid JSON with `verdict`, `conflicts`, `blockers`, `warnings` fields

### Case 7: Malformed plan — missing tasks array
Plan JSON has no "tasks" key.
- **Input**: `{"route": "lean"}` (no tasks)
- **Expected**: exit 2

### Case 8: Non-existent file
Plan file does not exist on disk.
- **Input**: `/nonexistent/plan.json`
- **Expected**: exit 2

### Case 9: Phase filtering
Only tasks in the specified phase are checked.
- **Input**: Phase 1 has T1+T2 (clean), Phase 2 has T3 (shares files with T2 but different phase)
- **Expected**: `--phase 1` → exit 0, CLEAN; `--phase 2` → exit 0 (single task)

### Case 10: Alternate field naming
Validator recognizes `changed_files` as equivalent to `files`.
- **Input**: T1(`changed_files=["src/shared/lib.py"]`), T2(`changed_files=["src/shared/lib.py"]`)
- **Expected**: exit 1, BLOCKED

## Regression Pattern

When modifying the validator:
1. Run all 10 cases
2. Expect 10/10 PASS
3. If any case breaks, the validator change introduced a regression
