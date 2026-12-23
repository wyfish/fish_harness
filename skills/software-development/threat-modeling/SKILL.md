---
name: threat-modeling
description: Use when designing or reviewing a system for security threats, abuse cases, trust boundaries, and mitigation priorities. Produces a compact STRIDE-based threat model with assets, entry points, controls, and residual risks.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [security, threat-modeling, stride, design-review]
---

# Threat Modeling

Use before implementation or during security review when a change adds a trust boundary, credential flow, external input, file/network access, model/tool execution, or privileged operation.

## Workflow

1. Define scope: assets, actors, entry points, data flows, and trust boundaries in one short paragraph plus a boundary list. If scope is unclear, list open questions instead of guessing.
2. Enumerate threats with STRIDE: Spoofing, Tampering, Repudiation, Information disclosure, Denial of service, Elevation of privilege. Include abuse/misuse cases for AI/tool pipelines (prompt injection, tool-argument smuggling, data exfiltration, credential leakage, runaway cost).
3. Rate each threat by likelihood x impact (High/Medium/Low) and note existing controls versus gaps.
4. Propose the smallest sufficient mitigations: fail-closed authorization, least privilege, input/output validation, secret isolation, audit evidence, rate limits/budgets, rollback and monitoring.
5. State residual risk, explicit exclusions, and verification steps that can be executed (tests, probes, log checks). Never claim a mitigation exists without an executable check.

## Output Contract

Produce a concise markdown or JSON artifact containing:
- scope, assets, actors, trust_boundaries
- threats: id, stride, description, likelihood, impact, existing_controls, gaps, mitigation, residual_risk, verification
- open_questions and out_of_scope
- next_action: top 3 prioritized mitigations

## Guardrails

- Separate design intent from verified controls; label assumptions.
- Do not request or print secrets; reference environment variable names only.
- Prefer explicit deny-by-default permissions over broad allowlists.
- Keep the model proportional to the change: a small feature needs a short threat table, not a large compliance report.
- Blocking language is reserved for high-risk surfaces (auth, secrets, untrusted input to privileged tools, public release); style observations are follow-ups.
