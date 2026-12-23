# TDD Playbook

Use this reference only when the runtime contract needs examples or operational detail.

## Good RED Pattern

- one behavior per test
- descriptive test name
- test the intended behavior, not internals
- use real behavior when possible rather than mock-only proof

Example:

```python
def test_retries_failed_operations_three_times():
    attempts = 0

    def operation():
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise Exception('fail')
        return 'success'

    result = retry_operation(operation)

    assert result == 'success'
    assert attempts == 3
```

## Typical Commands

```bash
# RED — observe failure
pytest tests/test_feature.py::test_specific_behavior -v

# GREEN — observe pass
pytest tests/test_feature.py::test_specific_behavior -v

# Broader regression check
pytest tests/ -q
```

## Common Anti-Patterns

- code before test
- test written after implementation
- passing-first test claimed as RED
- mock-heavy tests that never verify real behavior
- happy-path-only coverage for risky behavior changes
- refactoring during GREEN

## Rationalization Checks

Stop and return to the contract if you catch:
- “I’ll test after”
- “it’s too simple to test”
- “manual testing is enough”
- “keep the old code as reference”
- “TDD is too dogmatic here”

## Design Signal

If the test is very hard to write, the design may be too coupled or the intended API may be unclear.
Repair the design/spec boundary rather than forcing brittle tests.
