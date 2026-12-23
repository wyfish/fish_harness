# Hermes/Agent Live Eval Harness Acceptance Report

artifact_id: HERMES-AGENT-LIVE-EVAL-HARNESS-2026-05-14-v2.5.1
pack_version: 2.5.1
date: 2026-05-14
status: PASS

## Scope

Upgrade `llm-evaluation/scripts/run_hermes_eval.py` from deterministic-only to deterministic-by-default with optional live OpenAI-compatible chat completions invocation.

## Implemented

- `--mode deterministic|live`
- OpenAI-compatible `/chat/completions` POST via Python stdlib `urllib`
- `--base-url`, `--api-key-env`, `--model`, `--temperature`, `--max-tokens`, `--timeout`, `--retries`, `--system-prompt`
- optional `--include-expected` for provider plumbing smoke tests only
- mode/model/base_url and latency metadata in report
- credentials read from environment variables only
- deterministic mode remains default for CI safety

## Security Notes

- API key values are never printed.
- Reports include the API key environment variable name only via command context, not the secret value.
- Golden sets continue to use `[REDACTED]` placeholders.

## Validation

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_hermes_eval.py --help
python3 scripts/run_hermes_eval.py \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl \
  --report /tmp/hermes-agent-eval-v251.md
```

Expected deterministic result:

```text
hermes_eval: PASS
mode: deterministic
cases: 13
passed: 13
failed: 0
```

## Verdict

PASS. The harness now supports real provider/model invocation while preserving deterministic CI behavior as the default.
