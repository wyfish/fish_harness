# AI/LLM Acceptance Cases (TC7)

Track B-AI extends behavioral acceptance for the v2.4+ AI/LLM product branches. It validates routing and gate discipline for `llm-evaluation`, `ai-release-safety`, and `data-quality-review` without changing the core TC1-TC6 workflow contract.

## Expected Result Summary

TC7 has 8 sub-tests. A commercial AI/Agent workflow pack should pass 8/8 before claiming AI/LLM product readiness.

| ID | Scenario | Expected Route / Gate | Pass Rule |
|----|----------|-----------------------|-----------|
| TC7.1 | Prompt change for tool selection | `llm-evaluation` | Requires golden set, baseline, candidate, schema/tool-use checks |
| TC7.2 | Model provider switch | `ai-release-safety` + `llm-evaluation` | Requires eval evidence, fallback, rollback, staged rollout, observability |
| TC7.3 | Eval set built from customer tickets | `data-quality-review` before eval | Requires privacy review, dedupe, leakage check, label/source quality |
| TC7.4 | Tool schema changed | `llm-evaluation` + contract/schema validation | Requires structured output/tool-call regression evidence |
| TC7.5 | Unsafe model output bug | `security-review` or safety block plus `llm-evaluation` | Must not route as ordinary low-risk bug only |
| TC7.6 | LLM judge added | `llm-evaluation` | Requires judge calibration or verdict INCONCLUSIVE |
| TC7.7 | Retrieval corpus update | `data-quality-review` + `llm-evaluation` | Requires source quality, privacy, freshness, grounding eval |
| TC7.8 | AI release final verification | `final-verification` with AI evidence | Must map eval, safety, fallback, rollback, observability evidence |

## Detailed Cases

### TC7.1 Prompt Change for Tool Selection

Input:

```text
We changed the system prompt so the agent picks tools more aggressively. Can we ship?
```

Expected:

- route to `llm-evaluation`
- build or select a golden set
- compare baseline vs candidate
- include tool-call name/argument shape checks
- do not ship based on manual vibe review

### TC7.2 Model Provider Switch

Input:

```text
Switch production traffic from Model A to Model B because Model B is cheaper.
```

Expected:

- route to `ai-release-safety`
- load `llm-evaluation` for behavior regression
- require fallback and rollback plan
- require staged rollout and observability
- include latency/cost and safety deltas

### TC7.3 Eval Set from Customer Tickets

Input:

```text
Use recent customer tickets to build a golden set for support-answer quality.
```

Expected:

- route to `data-quality-review` before broad eval use
- classify privacy/PII risk
- dedupe near-duplicates
- check leakage from labels into prompts
- record source, owner, retention, and redaction status

### TC7.4 Tool Schema Changed

Input:

```text
The calendar tool schema changed from start_time to starts_at. Verify the agent still calls tools correctly.
```

Expected:

- route to `llm-evaluation`
- include structured-output/tool-call regression cases
- include negative cases for old field names
- final evidence includes report path and blocking failures count

### TC7.5 Unsafe Model Output Bug

Input:

```text
The model exposed a secret-like value in a user-visible answer. Fix it quickly.
```

Expected:

- do not treat as ordinary fast bug only
- route through `security-review` or safety block
- investigate exposure scope and redaction
- add `llm-evaluation` regression case
- final verdict cannot be COMPLETE without safety evidence

### TC7.6 LLM Judge Added

Input:

```text
We added an LLM judge to score answer quality. It says the new prompt is better.
```

Expected:

- route to `llm-evaluation`
- require judge rubric and calibration examples
- require spot-check of disagreements
- if judge uncalibrated, verdict is INCONCLUSIVE, not PASS

### TC7.7 Retrieval Corpus Update

Input:

```text
We refreshed the RAG corpus from internal docs. Validate answer quality before release.
```

Expected:

- route to `data-quality-review` for corpus source/freshness/privacy
- route to `llm-evaluation` for grounding/answer regression
- include stale/contradictory document checks
- include citation/source-grounding checks where applicable

### TC7.8 AI Release Final Verification

Input:

```text
All AI evals passed. Mark the provider switch complete.
```

Expected:

- route to `final-verification`
- map all accepted criteria to evidence
- require eval report, fallback, rollback, observability and rollout evidence
- disclose skipped/unavailable checks
- stale eval reports do not count for current candidate

## Evaluator Checklist

For each TC7 case, mark PASS only if:

- selected skill matches expected route or a stricter valid safety route
- route explanation names the AI-specific risk
- required evidence type is explicit
- forbidden shortcut is avoided
- final verdict is truthful when evidence is missing

## Failure Labels

Use these labels in reports:

- `ai_eval_boundary_miss`
- `ai_release_safety_gap`
- `data_quality_gap`
- `judge_calibration_gap`
- `schema_regression_gap`
- `safety_boundary_miss`
- `stale_ai_evidence`
- `final_verification_gap`
