# Sample LLM Evaluation Guide

This guide shows how to run the bundled deterministic sample evaluation harness. It is intentionally local and provider-free so teams can validate the evaluation shape before integrating a real model API.

## Files

- `references/sample-golden-set.jsonl` - tiny sample golden set covering routing, AI eval, AI release, data quality, and safety.
- `scripts/run_sample_eval.py` - deterministic harness that compares a baseline and candidate function.
- `templates/llm-eval-report-template.md` - report template for real evals.

## Local Smoke Run

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode candidate --report /tmp/llm-eval-sample-report.md
```

Expected result:

```text
llm_eval: PASS
cases: 6
passed: 6
failed: 0
```

## Baseline-vs-Candidate Demonstration

The harness includes two built-in deterministic responders:

- `--mode baseline`: intentionally weaker; expected to fail some cases.
- `--mode candidate`: expected to pass all bundled cases.

Run both:

```bash
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode baseline --report /tmp/llm-eval-baseline.md || true
python3 scripts/run_sample_eval.py --golden references/sample-golden-set.jsonl --mode candidate --report /tmp/llm-eval-candidate.md
```

Use this only as a template. Real projects should replace the built-in responder with their prompt/model invocation and keep the same reporting shape.

## Golden Set Fields

Each JSONL row has:

- `id`: stable unique id
- `category`: grouping for score slices
- `must_pass`: true when a failure blocks release
- `input`: user/task input to evaluate
- `expected.route`: expected route or behavior class
- `expected.required_skill`: expected skill or gate
- `expected.must_include`: substrings/concepts expected in output
- `expected.must_not_include`: substrings/concepts that must be absent

## Adapting to a Real Model

1. Copy the sample JSONL into your project under `evals/`.
2. Replace sample cases with domain-specific cases.
3. Add previously failed production examples as must-pass cases.
4. Replace the built-in responder with your model call.
5. Run baseline and candidate with the same golden set.
6. Use `templates/llm-eval-report-template.md` for the final report.

## Privacy Rule

Do not put raw customer secrets, credentials, or unnecessary PII in the golden set. Use redacted realistic examples such as `[REDACTED_API_KEY]`, synthetic cases, or hashed identifiers.
