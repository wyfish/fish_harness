---
name: llm-engineering
description: "RAG, agent workflows, inference, model routing, LLM production."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [ai, llm, rag, agents, inference, model-routing]
    related_skills: [llm-evaluation, ai-product-release, data-quality-review, security-review, observability-standards]
---

# LLM Engineering

## Role

Design and operate production LLM systems: retrieval-augmented generation, tool-using agents, inference, model routing, prompt/runtime boundaries, and AI observability. This skill complements `llm-evaluation`; it does not replace evaluation or release gates.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing RAG, agent, tool-use, or model-routing systems
- Changing inference serving, context construction, prompt/runtime boundaries, or token/cost controls
- Adding LLM tracing, quality signals, fallback, or provider routing

## Route Guidance

- Production AI behavior, model, prompt, retrieval, or policy change → `ai-product-release`.
- Eval-only work → `llm-evaluation`.
- Dataset, corpus, or eval-set change → `data-quality-review`.
- Architecture or multi-component LLM platform change → `full` / `design-spec`.
- Security-sensitive tools, tenant data, prompt injection, or secrets → `security-review`.

## Minimum Engineering Contract

- model/provider and fallback policy
- prompt, tool, retrieval, and context boundaries
- input/output schema and failure behavior
- latency, token, cost, and rate limits
- grounding, citation, refusal, and hallucination controls
- telemetry for model, route, tokens, latency, errors, and quality signals
- data retention, privacy, and tenant isolation

## Verification Checklist

- [ ] Deterministic unit tests cover routing, parsing, limits, and fallback
- [ ] Golden/eval cases cover quality and safety behavior
- [ ] Retrieval tests cover recall, filtering, freshness, and citation correctness
- [ ] Tool-use tests cover authorization, malformed arguments, retries, and side effects
- [ ] Cost and latency budgets are measured
- [ ] Failure and provider fallback paths are exercised
- [ ] Production rollout has monitoring, rollback, and incident criteria

## Pitfalls

- A single successful prompt is not system validation.
- Retrieved or user-controlled content must not silently gain privileged tool authority.
- Model routing, cost, latency, and fallback behavior require reproducible evidence.

## Do Not

- treat a single successful prompt as system validation
- ship prompt, model, retrieval, or routing changes without evaluation evidence
- send untrusted retrieved content into privileged tool instructions
- expose secrets, tenant data, or unrestricted tools to an LLM context
- route every LLM task directly to `ai-product-release` when it is only an eval or deterministic infrastructure change
