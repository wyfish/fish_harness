---
name: ai-product-release
description: "Composite AI/LLM release path: eval→safety→data→rollout→verify."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [workflow, ai, release, composite, llm, safety, evaluation]
    related_skills: [llm-evaluation, data-quality-review, release-management, final-verification]
---

# AI Product Release

## Role

Composite release workflow for AI/LLM product changes. Chains evaluation, safety gate, data quality review, staged rollout, and monitoring into a single governed path from change to production.

This skill defines the sequence, handoffs, and gate ordering. Phase 1 loads `llm-evaluation` for detailed execution. Phase 2 is self-contained (absorbs the former `ai-release-safety` gate). Phase 3 loads `data-quality-review`. Phase 4 loads `release-management` and `observability-standards`. Phase 5 loads `final-verification`.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `compact-output-policy.md`, `compact-lane-context.md`, `shared-do-not-rules.md`
## Enter When

- Shipping an AI behavior change to production: prompt, model, provider, retrieval, tool-use, agent policy, guardrail, or inference config
- Releasing a new AI feature where acceptance depends on probabilistic/subjective behavior
- Changing model-provider fallback order, timeout, or cost behavior
- Preparing an AI release for staged rollout (canary → percentage → full)
- A prior AI release needs post-deploy monitoring validation

Do NOT use for:
- Pure deterministic code changes → normal routing (fast/lean/full)
- Internal-only experiments → `exploratory-spike-execution`
- Security-only review of AI surfaces → `security-review` layered into normal review
- Non-AI product releases → `release-management`

## Canonical Scope and Evidence

`workflow-shared-references/references/route-contracts.json` owns stages, gates and minimum L4. Classify/resume through operator/router first. This release route preserves separately needed implementation spec/plan/independent/dual-review obligations; hotfix production AI changes retain this composite as an overlay. Load only the current phase skill/canon, not the entire dependency bundle.

Evaluation JSON under `evaluations/` needs explicit PASS/GO, actual candidate_fingerprint and resolved execution_ref. Runner JSON is state-relative with command argv, integer exit_code=0, fingerprint, output_ref and output_sha256 matching actual output. `safety-gate.json` uses PASS/GO; supported Markdown must contain explicit standalone GO/PASS without NO-GO/FAIL/BLOCKED. Data quality JSON uses PASS or structured PASS-WITH-CONDITIONS (`reason`, `accepted_by`, `remediation`, `due_at`). No-data skip is `release-packet.json.data_quality={status:SKIPPED, reason:<nonempty>, no_data_artifacts_changed:true}`; prose skip alone is not machine evidence. `staged-rollout.json` binds VERIFIED/fingerprint/rollout_ref/monitoring_ref/rollback_ref/execution_ref.

Local execution references validate content/candidate binding, not platform identity or independently fetched rollout truth; read back actual targets. Safety/data Markdown is weaker declarative evidence; prefer JSON. Phase order is controller-enforced procedure, not historical timestamp reconstruction. Unsupported waivers do not clear machine gates.

## Composite Path

```
AI Product Release
═══════════════════
Phase 1: EVALUATE   → llm-evaluation
Phase 2: GATE       → safety gate (self-contained; absorbs former ai-release-safety)
Phase 3: DATA       → data-quality-review
Phase 4: ROLLOUT    → staged canary + monitoring
Phase 5: VERIFY     → final-verification (L4)
```

### Phase 1: Evaluate (llm-evaluation)

**Load:** `llm-evaluation`

Produce pre-release eval evidence:
- Golden set regression results (baseline vs candidate)
- Structured output / tool-call schema non-regression
- Hallucination, refusal, safety behavior check
- Latency and cost budget verification

**Exit gate:** eval report with PASS verdict. If FAIL or INCONCLUSIVE, stop — do not proceed to Phase 2. Fix the regression first.

**Minimum evidence for handoff:**
- Eval report path or summary
- Blocking failures count (0 required)
- Golden set version and source

### Phase 2: Safety Gate (self-contained)

This phase absorbs the former `ai-release-safety` skill. Run the full safety gate with eval evidence from Phase 1 as input.

#### AI Release Safety Packet

Before running the gate, capture:

```text
AI Release Safety Packet
change_type: <prompt|model|provider|retrieval|tool-use|agent-policy|guardrail|inference-config>
release_scope: <internal|beta|staging|prod|customer segment>
behavior_contract: <what should change and what must not regress>
eval_evidence: <executed candidate-bound llm-evaluation JSON/ref>
safety_checks: <red-team, refusal, privacy, prompt-injection, toxicity, schema/tool-call checks>
fallback: <previous prompt/model/provider/config and trigger>
rollback: <exact rollback command/config/flag>
observability: <metrics/logs/traces/alerts/dashboard>
rollout_plan: <dark launch|canary|percentage|segment|manual approval>
owner: <release owner and incident channel>
```

If eval evidence, rollback, or observability is missing for a production/customer-facing AI change, the release verdict is `NO-GO` until repaired; only an explicitly supported structured waiver can clear its applicable condition (no blanket eval/security exemption).

#### Release Gate Checklist

Check in order:

1. **Scope and behavior contract** are explicit.
2. **`llm-evaluation` evidence** covers the changed behavior and critical non-regression cases.
3. **Data/privacy review** is complete when prompts or retrieval expose sensitive data.
4. **Security review** covers prompt injection, tool permission, secret exposure, and data exfiltration paths. If the change touches security-sensitive paths, also load `security-review`.
5. **Fallback and rollback** are concrete, tested, and fast enough for the risk.
6. **Observability** can detect quality, safety, latency, cost, and error regressions.
7. **Incident owner/channel** and abort criteria are named.
8. **Staged rollout plan** matches risk.

#### Minimum AI Observability

For production AI changes, capture at least:
- request volume and error rate
- model/provider used
- latency and timeout rate
- cost or token usage trend
- structured-output/schema failure rate
- tool-call failure rate when tools are used
- refusal/safety trigger rate when relevant
- user feedback, escalation, or human override rate when available

**Do not log raw sensitive prompts/responses** unless policy explicitly allows it. Prefer redaction, hashing, sampling, or structured metadata.

#### Rollback and Fallback

A safe AI release needs both where possible:
- **fallback**: automatic or manual alternate model/provider/prompt/config for runtime resilience
- **rollback**: restore previous released behavior/config after regression

Record:
- exact config key, feature flag, commit, or deployment artifact
- expected time to revert
- verification command or smoke check after revert
- owner allowed to trigger rollback

#### Phase 2 Output

Use L2 output from `references/compact-output-policy.md` for production, customer-facing, safety, or release-blocking AI changes.

```text
ai_release_safety: GO | NO-GO | GO-WITH-CONDITIONS
change_type:
release_scope:
eval_evidence:
safety_checks:
rollback:
fallback:
observability:
rollout_plan:
residual_risk:
next:
```

**Exit gate:** GO verdict. If NO-GO or GO-WITH-CONDITIONS with blocking conditions, resolve before Phase 3.

**Minimum evidence for handoff:**
- Release gate record (GO/NO-GO/GO-WITH-CONDITIONS)
- Rollback command or feature flag
- Observability dashboard link or config
- Staged rollout percentages and durations

### Phase 3: Data Quality (data-quality-review)

**Load:** `data-quality-review` (triggered by Phase 2 if eval sets, retrieval corpora, or training data affect the release)

Review dataset and eval-set quality:
- Eval set representativeness and edge case coverage
- Leakage check (eval data not contaminated by training)
- Privacy/PII check (no raw sensitive data in eval artifacts)
- Label quality and schema drift

**Exit gate:** PASS or PASS-WITH-CONDITIONS. If FAIL, stop — bad data invalidates all prior eval evidence.

Skip this phase ONLY when the release changes no datasets, eval sets, retrieval corpora, or training data. Persist the registered structured `release-packet.json.data_quality` skip; disclose it in the handoff. A sentence alone does not satisfy the machine gate.

### Phase 4: Staged Rollout

**Load:** `release-management` for deployment mechanics, `observability-standards` for monitoring verification.

Execute staged rollout per the plan from Phase 2:

| Stage | Traffic % | Duration | Exit Criteria |
|-------|-----------|----------|---------------|
| Dark launch | 0% (log only) | 1 hour | No unexpected errors in shadow mode |
| Canary 1 | 1% | 2 hours | Error rate < baseline, quality metrics stable |
| Canary 2 | 10% | 4 hours | No user reports, business metrics unchanged |
| Canary 3 | 50% | 24 hours | All metrics within SLO |
| Full | 100% | — | Previous version still available for instant rollback |

**Monitoring during rollout (minimum):**
- Request volume and error rate
- Latency (p50/p95/p99)
- Structured output / schema failure rate
- Tool-call failure rate (if applicable)
- Refusal / safety trigger rate
- Cost / token usage trend
- User feedback or escalation rate

**Rollback at any stage:** restore previous config/model/prompt via feature flag or deploy revert. Must be <5 minutes.

### Phase 5: Final Verification (L4)

**Load:** `final-verification`

Run final-verification with L4 green contract:
- Full workspace tests pass
- Base branch fresh
- Recovery context recorded
- Known flakes blocked
- All Phase 1-4 evidence mapped to acceptance criteria

If L4 UNSATISFIED, completion stays NOT YET COMPLETE.

## Release Packet (minimum)

```text
AI Product Release Packet
=========================
change_type: <prompt|model|provider|retrieval|tool-use|agent-policy|guardrail|inference-config>
release_scope: <internal|beta|staging|prod|customer segment>

Phase 1 — EVALUATE:
  eval_report: <path or summary>
  blocking_failures: <count, 0 required>

Phase 2 — GATE:
  release_gate: GO | NO-GO | GO-WITH-CONDITIONS
  rollback: <exact command/flag/config>
  observability: <dashboard or config>
  rollout_plan: <percentages + durations>

Phase 3 — DATA (or SKIPPED):
  data_review: PASS | PASS-WITH-CONDITIONS | FAIL | SKIPPED
  skip_reason: <only if skipped>

Phase 4 — ROLLOUT:
  current_stage: <dark|canary-1|canary-2|canary-3|full>
  monitoring_status: <stable|degraded|rollback>

Phase 5 — VERIFY:
  l4_green_contract: SATISFIED | UNSATISFIED | GO-WITH-CONDITIONS
  completion_verdict: COMPLETE | NOT YET COMPLETE

owner: <release owner>
incident_channel: <where to escalate>
```

## Status Policy

Use the shared status canon. AI release-local values:

- `route: ai_release`
- `phase: ai_release`
- `active: evaluate | gate | data | rollout | verify`

## Pause Rules

Pause the composite path only for:
- Phase 1 eval FAIL or INCONCLUSIVE
- Phase 2 gate NO-GO
- Phase 3 data review FAIL
- Phase 4 monitoring shows degradation (rollback decision)
- Phase 5 L4 UNSATISFIED

At each pause, report which phase blocked, what failed, and the narrowest next action.

## Escalation

If any phase reveals that the change is NOT an AI behavior change (e.g., pure infrastructure, deterministic code):
- Exit composite path
- Route through normal `engineering-workflow-router` for standard classification

If Phase 4 monitoring triggers rollback:
- Execute rollback per Phase 2 plan
- Re-enter Phase 1 with the rolled-back state as new baseline
- File postmortem action items via `incident-response`

## Pitfalls

1. **Treating this composite path as a substitute for the individual skills.** This skill defines the sequence, not the detailed execution. Every phase loads its corresponding skill — do not skip loading `llm-evaluation` because "the composite skill already covers it." The composite orchestrates; the individual skills execute. Phase 2 is the exception: the safety gate is self-contained here.

2. **Skipping Phase 3 when eval data actually changed.** "The eval set was just a small update" is not a reason to skip data quality review.

3. **Proceeding past Phase 2 on GO-WITH-CONDITIONS without resolving conditions.** GO-WITH-CONDITIONS with unresolved blocking conditions is equivalent to NO-GO. Resolve all blocking conditions before Phase 3.

4. **Letting Phase 4 canary run without active monitoring.** A canary with no dashboard is a blind rollout. Assign a human to watch the monitoring during the first canary stage.

5. **Treating Phase 5 L4 SATISFIED as "done forever."** AI behavior drifts over time (model updates, data shifts, prompt bit-rot). Schedule a re-evaluation checkpoint (e.g., 30 days post-release).

6. **Treating prompt changes as harmless text edits.** Prompt changes can alter product behavior, safety posture, tool calls, and compliance exposure. Route them as AI behavior changes.

7. **No rollback for model/provider changes.** Provider outages, latency spikes, or quality regressions need a concrete fallback and rollback path before production rollout.

8. **Observability only tracks system errors.** AI releases can fail semantically while HTTP stays 200. Track schema, refusal, quality, tool-call, cost, and feedback signals.

9. **Logging sensitive prompts as evidence.** Evidence must be auditable without leaking private data, secrets, or customer content.

## Do Not

- ship AI behavior changes without executed Phase 1 eval evidence; do not invent an unsupported blanket waiver
- proceed past a NO-GO gate verdict without resolving the blocking condition
- skip Phase 3 when eval data, retrieval corpora, or training artifacts changed
- run a canary without active monitoring and a human watching the dashboard
- let a GO-WITH-CONDITIONS condition persist without owner, due date, and verification plan
- claim release-complete without Phase 5 L4 green contract evidence
- ship production AI changes without rollback/fallback and abort criteria
- log raw sensitive prompts or responses just to make debugging easier
- treat aggregate eval improvement as sufficient when must-pass safety cases fail
