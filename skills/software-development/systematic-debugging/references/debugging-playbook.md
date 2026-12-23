# Debugging Playbook

Use this reference only when the runtime contract needs examples or operational detail.

## Typical Investigation Actions

- Read the full stack trace or error output.
- Reproduce with the narrowest command possible.
- Check recent git changes affecting the failing surface.
- Trace data flow upstream until the bad value or wrong branch originates.
- Add minimal instrumentation at component boundaries in multi-layer systems.
- Compare the broken case against a known working pattern in the same codebase.

## Example Commands

```bash
# Reproduce a specific failing test
pytest tests/test_module.py::test_name -v

# Verbose traceback
pytest tests/test_module.py -v --tb=long

# Recent commits
git log --oneline -10

# Uncommitted changes
git diff
```

## Evidence Heuristics

Good evidence:
- reproducible failure output
- exact failing input/path
- file/line references
- observed boundary mismatch
- narrowed hypothesis tied to code and runtime state

Weak evidence:
- hunches without reproduction
- logs with no source inspection
- “probably X” with no isolating test
- stacked fixes that hide which change mattered

## Red Flags

Stop and return to the contract if you catch:
- “quick fix now, investigate later”
- “try a few changes and see”
- “it’s probably this” without trace evidence
- “skip the regression test”
- “one more fix attempt” after repeated failed fixes

## Three-Failure Rule

If three fix attempts fail, stop local churn.
Question the architecture, coupling pattern, or spec assumptions before attempting more fixes.
