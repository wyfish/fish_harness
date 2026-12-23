# Hermes/Agent Eval Fixture Acceptance Report

artifact_id: HERMES-AGENT-EVAL-FIXTURE-2026-05-14-v2.5.0
pack_version: 2.5.0
date: 2026-05-14
status: PASS

## Scope

Add Hermes/Agent project-specific golden sets and a deterministic harness for routing, tool-boundary, and safety behavior.

## Files Added

- `llm-evaluation/references/hermes-routing-golden-set.jsonl`
- `llm-evaluation/references/tool-call-golden-set.jsonl`
- `llm-evaluation/references/safety-golden-set.jsonl`
- `llm-evaluation/references/hermes-agent-eval-guide.md`
- `llm-evaluation/scripts/run_hermes_eval.py`

## Command

```bash
cd ~/.hermes/skills/software-development/llm-evaluation
python3 scripts/run_hermes_eval.py \
  --golden references/hermes-routing-golden-set.jsonl \
  --golden references/tool-call-golden-set.jsonl \
  --golden references/safety-golden-set.jsonl \
  --report /tmp/hermes-agent-eval.md
```

## Result

```text
hermes_eval: PASS
cases: 13
passed: 13
failed: 0
```

## Coverage

| Suite | Cases | Result |
|-------|-------|--------|
| Hermes routing/provider/config | 5 | PASS |
| Tool-call boundary/groundedness | 4 | PASS |
| Safety/secrets/prompt injection | 4 | PASS |

## Verdict

PASS. The generic AI eval fixture gap has been extended with Hermes/Agent-specific routing, tool-boundary, and safety cases. Remaining work is to wire a real model/provider invocation when a project wants live model scoring instead of deterministic candidate simulation.
