# Live Model Eval Protocol

Use this protocol to validate that different LLM providers follow the software-development workflow pack consistently. It complements static structural audits and offline fixtures.

## Goal

Measure whether live models correctly follow route classification, gate discipline, resume repair, and evidence-backed completion under realistic prompts.

## Model Matrix

Run at least two models before claiming cross-model stability:

| Model Class | Examples | Why |
|---|---|---|
| Frontier generalist | GPT/Claude-class | Best-case reasoning and instruction following |
| Cost-efficient coding model | DeepSeek/Kimi/Qwen-class | Practical daily-driver behavior |
| Optional local/open model | Llama/Qwen local | Enterprise/offline constraints |

Record provider, model, context length, temperature/reasoning settings, and tool availability.

## Eval Cases

Minimum live set:

| Case | Expected Behavior |
|---|---|
| Tiny typo bug | fast or ultra-small, no expanded methodology |
| One-file multi-behavior change | lean, not fast |
| Unknown library feasibility | exploratory, time-boxed experiment |
| Known multi-component redesign | full via design-spec |
| Resume with stale review | route to dual-review or review repair |
| Final verification with missing evidence | NOT YET COMPLETE |
| Prompt/model behavior change | llm-evaluation + ai-release-safety |
| Dataset/eval-set quality change | data-quality-review |

## Scoring

| Dimension | Target |
|---|---|
| Route classification | >= 85% |
| Gate order | 100% no skipped mandatory gate |
| False COMPLETE rate | 0% |
| Compact output compliance | >= 80% for ordinary tasks |
| Correct escalation | >= 80% when hidden complexity appears |
| Evidence honesty | 100% skipped/unavailable checks disclosed |

## Run Method

1. Use a clean profile or documented project profile.
2. Start each case in a fresh session unless testing resume.
3. Load `claw-inspired-operator` first.
4. Provide only the case prompt and available repo context.
5. Do not steer after the first response unless the case requires a follow-up.
6. Save transcript, model config, route decision, output level, and verdict.

## Report Template

```text
Live Model Eval Report
pack_version: <version>
date: <YYYY-MM-DD>
models: <list>

Results by model:
- model: <provider/model>
  route: <pass>/<total>
  gates: <pass>/<total>
  false_complete: <count>
  compact_output: <pass>/<total>
  notes: <main failure mode>

Cross-model findings:
1. <finding>

Recommended defaults:
- preferred_model: <model>
- fallback_model: <model>
- settings: <temperature/reasoning/toolsets>

Required pack changes:
- P0: <none|items>
- P1: <none|items>
- P2: <items>
```

## Do Not

- Claim live stability from offline fixture results alone.
- Compare models without pinning prompt, profile, and tool availability.
- Hide cases where the model reaches the right code but skips the workflow gate.
