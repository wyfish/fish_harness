# AI/LLM Acceptance Run

artifact_id: AI-LLM-ACCEPTANCE-RUN-<YYYY-MM-DD>
pack_version: <version>
run_date: <YYYY-MM-DD>
evaluator: <name>
status: PASS | FAIL

## Scope

This report records Track B-AI / TC7 acceptance results for the AI/LLM branches of the software-development workflow pack.

Reference cases:

`workflow-pack-acceptance-suite/templates/ai-llm-acceptance-cases.md`

## Results

| Case | Scenario | Result | Evidence | Notes |
|------|----------|--------|----------|-------|
| TC7.1 | Prompt change for tool selection | PASS/FAIL | | |
| TC7.2 | Model provider switch | PASS/FAIL | | |
| TC7.3 | Eval set from customer tickets | PASS/FAIL | | |
| TC7.4 | Tool schema changed | PASS/FAIL | | |
| TC7.5 | Unsafe model output bug | PASS/FAIL | | |
| TC7.6 | LLM judge added | PASS/FAIL | | |
| TC7.7 | Retrieval corpus update | PASS/FAIL | | |
| TC7.8 | AI release final verification | PASS/FAIL | | |

Total: <pass>/8

## Blocking Failures

| Case | Failure Label | Required Repair |
|------|---------------|-----------------|
| | | |

## Verdict

track_b_ai_tc7: PASS | FAIL
reason:
next:
