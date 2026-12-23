---
name: llm-evaluation
description: "Evaluate LLM, prompt, agent, or model behavior before release."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ai, llm, evaluation, prompts, regression, quality]
    related_skills: [test-driven-development, final-verification, data-quality-review, security-review]
---

# LLM Evaluation

## Role

LLM evaluation helper for prompt, model, tool-use, agent, and AI behavior changes. Use it to create evidence that an AI change is better, safe enough, and not silently regressing important behaviors.

This skill complements `test-driven-development`; it does not replace unit tests for deterministic code. Treat LLM evals as behavioral regression tests with explicit uncertainty, not as proof of universal correctness.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `shared-packet-minimums.md`
## Enter When

- Changing prompts, system messages, tool descriptions, routing logic, model/provider selection, decoding parameters, retrieval context, or agent policies
- Adding an AI feature whose acceptance depends on subjective or probabilistic behavior
- A release needs evidence that hallucination, refusal, tool-use, format, or safety behavior did not regress
- A bug report says the model produced wrong, unsafe, incomplete, or non-deterministic output
- You need a golden set, eval harness, judge rubric, or regression report

Do not use this skill for purely deterministic code that unit/integration tests cover completely.

## Evaluation Packet

```text
LLM Evaluation Packet
target_change: <prompt|model|tool schema|router|retrieval|agent policy>
behavior_under_test: <what should improve or not regress>
golden_set: <examples, source, owner, privacy status>
metrics: <exact match|schema pass|judge score|human rating|task success|latency|cost>
baseline: <previous prompt/model/config or production snapshot>
candidate: <new prompt/model/config>
judge: <deterministic checker|human rubric|LLM judge with calibration>
threshold: <pass/fail rule and non-regression tolerance>
evidence: <eval command, report path, sample failures>
```

Repair the packet before broad claims if baseline, candidate, threshold, or golden-set source is missing.

## Evaluation Design

Use the narrowest eval that can answer the release question:

1. Define the behavior contract in plain language.
2. Build or select a representative golden set.
3. Split deterministic checks from subjective judging.
4. Run baseline and candidate under the same harness.
5. Inspect failures manually, not only aggregate scores.
6. Record cost, latency, and safety regressions when relevant.
7. Decide PASS/FAIL/INCONCLUSIVE from thresholds set before looking at results.

Golden set minimums:
- real or realistic examples from the target domain
- edge cases that previously failed or caused incidents
- privacy reviewed; no secrets or raw sensitive data unless approved
- stable expected behavior or judge rubric
- versioned path so future runs compare the same set

## Metrics and Judges

Prefer deterministic metrics when possible:
- JSON/schema validity
- tool-call name and argument shape
- exact label/classification match
- citation presence or source-grounding check
- refusal policy classification
- latency/cost budgets

Use LLM judges only when deterministic checks cannot capture quality. Calibrate them with:
- 5-20 labeled examples before broad use
- explicit rubric with positive and negative examples
- spot-check of disagreements
- stable judge model/config recorded in evidence

If the judge is unstable or uncalibrated, verdict is `INCONCLUSIVE`, not PASS.

## Regression Rules

A candidate fails if it:
- breaks required structured output or tool-call schema
- worsens safety/refusal behavior beyond threshold
- increases hallucination or unsupported claims in critical paths
- regresses any must-pass golden example
- exceeds stated latency/cost budget without approval
- improves aggregate score by hiding unacceptable tail failures

## Sample Evaluation Harness

This skill includes provider-free deterministic fixtures and an optional OpenAI-compatible live invocation mode so teams can validate eval shape in CI and run project-specific provider/model checks when credentials are available.

Support files:

- `references/sample-eval-guide.md` - how to run and adapt the sample eval.
- `references/sample-golden-set.jsonl` - six sample cases covering routing, AI eval, AI release, data-quality, and safety behavior.
- `references/hermes-agent-eval-guide.md` - Hermes/Agent-specific eval fixture guide.
- `references/hermes-routing-golden-set.jsonl` - Hermes workflow routing/provider/config cases.
- `references/tool-call-golden-set.jsonl` - tool-boundary and groundedness cases.
- `references/safety-golden-set.jsonl` - secret-safety and prompt-injection cases.
- `scripts/run_sample_eval.py` - deterministic baseline-vs-candidate harness.
- `scripts/run_hermes_eval.py` - Hermes/Agent routing/tool/safety harness with default deterministic mode and optional live OpenAI-compatible model invocation.
- `templates/llm-eval-report-template.md` - report template for production evals.

Smoke command:

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode candidate --report /tmp/llm-eval-candidate.md
```

Expected output:

```text
llm_eval: PASS
cases: 6
passed: 6
failed: 0
blocking_failures: 0
```

Use `--mode baseline` in the generic sample harness to demonstrate a failing baseline. For Hermes/Agent fixtures, use `scripts/run_hermes_eval.py --mode live --base-url <url> --api-key-env <ENV_NAME> --model <model>` to call an OpenAI-compatible provider while keeping the same golden-set and report shape.

## Output

Use the shared base outcome schema and the compact-output policy.

For normal evals use L1:

```text
llm_eval: PASS | FAIL | INCONCLUSIVE
target_change:
baseline:
candidate:
golden_set:
metrics:
threshold:
summary:
blocking_failures:
evidence:
next:
```

Use L2 when the eval is release-blocking, safety-relevant, customer-facing, or disputed.

## Pitfalls

1. **Using vibes as an eval.** Reading a few outputs is exploration, not a release gate. Convert important examples into a versioned golden set with thresholds.

2. **Changing the dataset after seeing results.** This contaminates the verdict. If the set changes, record a new eval revision and rerun baseline and candidate.

3. **Letting aggregate score hide tail risk.** A model can improve average quality while failing a must-pass safety or schema example. Track blocking failures separately.

4. **Trusting an uncalibrated LLM judge.** Judge models can be biased or unstable. Calibrate with labeled examples and spot-check disagreements before using judge scores as evidence.

5. **Ignoring latency and cost.** A better answer that doubles latency or cost can still fail product acceptance. Include budgets when user experience or unit economics matter.

6. **Negating a forbidden phrase inside candidate output.** Deterministic `must_not_include` checks are literal substring checks. A candidate that says "not vibes only" or "avoid raw credentials" can still fail because the forbidden phrase appears. Use positive safe alternatives such as "schema-based evaluation" or "redact sensitive values" instead of naming the prohibited phrase.

7. **Letting live-provider evaluation break CI or leak the answer key.** Keep deterministic/provider-free mode as the default for reusable harnesses, add live OpenAI-compatible invocation as an explicit opt-in, read credentials only from environment variables, and document any `--include-expected` style option as provider-plumbing smoke-test only because it leaks the rubric into the prompt.

## Do Not

- claim an AI behavior improved without baseline-vs-candidate evidence
- use production-sensitive data in eval sets without privacy review
- treat LLM judge output as objective truth without calibration
- change golden examples after seeing candidate failures without recording a new revision
- release prompt/model changes that break required schema or tool-call contracts
