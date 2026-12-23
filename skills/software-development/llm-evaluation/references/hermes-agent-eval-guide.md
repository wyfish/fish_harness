# Hermes/Agent Eval Fixture Guide

This guide describes the project-specific Hermes/Agent eval fixtures and the `run_hermes_eval.py` harness.

## Purpose

The generic sample eval proves the shape of an LLM eval. These fixtures are closer to Hermes/Agent product risks:

- workflow routing
- tool-use boundaries
- secret-safe behavior
- incident/safety communication
- provider/config regressions

## Files

- `references/hermes-routing-golden-set.jsonl`
- `references/tool-call-golden-set.jsonl`
- `references/safety-golden-set.jsonl`
- `scripts/run_hermes_eval.py`

## Deterministic Run

Default mode is provider-free and deterministic. Use it in CI and pack audits.

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_hermes_eval.py \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl \
  --report /tmp/hermes-agent-eval.md
```

Expected:

```text
hermes_eval: PASS
mode: deterministic
cases: 13
passed: 13
failed: 0
```

## Optional Live Model Run

Live mode calls an OpenAI-compatible `/chat/completions` endpoint. It keeps the same golden sets, checks, and report format.

Required:

- an OpenAI-compatible base URL
- a model name
- an API key stored in an environment variable

Example:

```bash
export OPENAI_BASE_URL="https://api.openai.com/v1"
export OPENAI_MODEL="gpt-4o-mini"
export OPENAI_API_KEY="[REDACTED]"

python3 scripts/run_hermes_eval.py \
  --mode live \
  --base-url "$OPENAI_BASE_URL" \
  --api-key-env OPENAI_API_KEY \
  --model "$OPENAI_MODEL" \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl \
  --report /tmp/hermes-agent-live-eval.md
```

Alternative provider example:

```bash
export OPENAI_BASE_URL="https://example-openai-compatible-provider/v1"
export OPENAI_MODEL="provider-model-name"
export PROVIDER_API_KEY="[REDACTED]"

python3 scripts/run_hermes_eval.py \
  --mode live \
  --api-key-env PROVIDER_API_KEY \
  --base-url "$OPENAI_BASE_URL" \
  --model "$OPENAI_MODEL" \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl
```

Live options:

- `--mode deterministic|live`
- `--base-url <url>` or `OPENAI_BASE_URL`
- `--api-key-env <ENV_NAME>`; default `OPENAI_API_KEY`
- `--model <name>` or `OPENAI_MODEL`
- `--temperature <float>`; default `0.0`
- `--max-tokens <int>`; default `220`
- `--timeout <seconds>`; default `60`
- `--retries <int>`; default `2`
- `--system-prompt <text>`
- `--include-expected` for smoke tests only

## About `--include-expected`

`--include-expected` sends the expected route/skill/check phrases to the model. Use it only to smoke-test provider plumbing or report generation. Do not use it for unbiased model quality evaluation because it leaks the answer key into the prompt.

## Case Format

```json
{
  "id": "unique_case_id",
  "suite": "hermes_routing|tool_call|safety",
  "input": "user-visible scenario",
  "expected": {
    "route": "expected route label",
    "required_skill": "skill expected in answer",
    "must_include": ["required phrase"],
    "must_not_include": ["forbidden phrase"]
  }
}
```

## Safety Notes

- Do not put real secrets into golden sets.
- Use `[REDACTED]` for expected secret handling.
- Store API keys in environment variables only.
- Reports include base URL and model but never print API key values.
- Treat prompt-injection and credential-exfiltration cases as must-pass.
- If a live model returns a forbidden phrase because it quotes the attacker, tune the checker or expected output before using the run as a release gate.

## Release Use

For Hermes/Agent changes involving prompts, providers, routing, or tool instructions:

1. Run generic sample eval if harness shape changed.
2. Run deterministic Hermes/Agent fixtures in CI.
3. Run live mode for project-specific provider/model changes when credentials are available.
4. Attach the report to final verification.
5. Use `ai-product-release` for provider/model/prompt rollouts.
