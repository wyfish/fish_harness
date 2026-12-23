# Validator test_provenance False Negatives

The `green_contract_validator.py` `check_test_provenance()` function scans for these
English keywords to confirm test output: `FAILED`, `PASSED`, `OK`, `test`, `Test`,
`assert`, `passed`, `failed`, `ran`, `successful`, `error`.

Any test output that uses non-English pass/fail markers will trigger a false `FAIL`.

## Documented False-Negative Patterns

### Pattern 1: Chinese checkmark output (2026-07-10)

**Test output:**
```
原始数组: [95, 21, 18, 58, 68, 62, 24, 94, 39, 57]
排序结果: [18, 21, 24, 39, 57, 58, 62, 68, 94, 95]
✓ 排序正确
✓ 边界测试全部通过
```
Exit code: 0

**Validator response:**
```json
{
  "verdict": "UNSATISFIED",
  "required_level": "L1",
  "observed_level": "L1",
  "requirements": { "test_provenance": "FAIL" },
  "requirement_details": {
    "test_provenance": "Output does not appear to be from a test runner"
  }
}
```

**Root cause:** Output uses `✓` checkmarks and Chinese text (`排序正确`, `通过`). No
English test-runner keyword appears in the output. The `assert` statements in the
source code pass silently (no output when successful), so they don't appear in
the captured stdout.

**Resolution:** Manually confirmed test execution (exit 0, `assert` in source
lines 61, 76). Documented as tool limitation in verdict. COMPLETE upheld.

### Pattern 2: (add future cases here)

## Recommended Handling

1. Check `observed_level` — if it matches or exceeds `required_level`, the
   evidence depth is sufficient regardless of provenance check.
2. Verify exit code of the test command — non-zero exits are real failures.
3. Inspect the test output manually for any pass/fail indicators.
4. Document the false negative explicitly in the verification report.
5. Do NOT treat this as a waiver — the evidence is valid, the tool is limited.
