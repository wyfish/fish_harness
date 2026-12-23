# Multi-Agent Parallel Development Capability Audit Framework

Reusable 7-dimension evaluation rubric for assessing a software-development skill pack's support for multi-agent parallel development. Use during Track C (Commercial Readiness) evaluations when the pack claims multi-agent orchestration capabilities.

## When to Use

- After structural changes to multi-agent skills (autonomous-multi-agent, subagent-driven-development, team-coordination)
- Before claiming production readiness for multi-agent workflows
- When a new pack version adds or modifies multi-agent features

## 7 Dimensions

### 1. Orchestration Model (weight: 15%)
Evaluates the coordination architecture.

| Score | Criteria |
|-------|----------|
| 90+ | Single Coordinator with explicit phase pipeline, clear role assignment (Implementer/Reviewer/Verifier), automatic routing from controller |
| 75-89 | Coordinator-worker model with basic phases, some role ambiguity |
| 50-74 | Basic delegation without explicit phases or roles |
| 25-49 | Manual dispatch only, no coordinator concept |

**Check for:** Pipeline phases, role separation, controller integration, backup coordinator support, heterogeneous agent dispatch (per-task toolsets).

### 2. Parallel Safety (weight: 15%)
Evaluates conflict prevention between concurrent agents.

| Score | Criteria |
|-------|----------|
| 90+ | Pre-dispatch automated conflict detection (file/DB/API/fixture), post-hoc cross-check, BLOCKER/WARNING severity classification |
| 75-89 | Post-hoc conflict detection only, file surface rules clear |
| 50-74 | Manual conflict checking, no automated validation |
| 25-49 | No conflict detection — trust-based parallelism |

**Check for:** Pre-dispatch validator, conflict resolution matrix, file disjointness enforcement, mutation target isolation, shared state lock conventions.

### 3. State Sharing (weight: 10%)
Evaluates artifact format standardization and coordinator visibility.

| Score | Criteria |
|-------|----------|
| 90+ | Standardized completion + progress artifacts, version-basis tracking, stale detection, retry budget tracking |
| 75-89 | Standardized completion format, basic state directory conventions |
| 50-74 | Ad-hoc JSON output, inconsistent formats |
| 25-49 | No state sharing — subagent results lost on session end |

**Check for:** _progress.json spec, completion artifact schema, design_basis tracking, reviewed_revision, retry budget JSON, state directory conventions.

### 4. Failure Recovery (weight: 15%)
Evaluates resilience against subagent and Coordinator failures.

| Score | Criteria |
|-------|----------|
| 90+ | Timeout + stall detection + exponential backoff + circuit breaker + Coordinator handoff protocol + partial progress recovery |
| 75-89 | Timeout + basic retry + Coordinator recovery from plan.json |
| 50-74 | Simple retry (1-2 attempts), no timeout or circuit breaker |
| 25-49 | No recovery — failure = permanent block |

**Check for:** Per-task deadline, stall detection, retry budget, backoff strategy, failure class diagnosis, circuit breaker (CLOSED/HALF_OPEN/OPEN), Coordinator handoff protocol, backup coordinator designation.

### 5. Dependency Management (weight: 10%)
Evaluates task dependency tracking.

| Score | Criteria |
|-------|----------|
| 90+ | depends_on DAG with visualization, cyclic detection, automatic serialization, contract mismatch detection |
| 75-89 | depends_on field with phase ordering, dependency satisfaction checks |
| 50-74 | Manual dependency tracking, no automatic ordering |
| 25-49 | No dependency support |

**Check for:** depends_on field, dependency chain phase, satisfaction checking, cycle detection, DAG visualization.

### 6. Human Oversight (weight: 10%)
Evaluates human-in-the-loop integration.

| Score | Criteria |
|-------|----------|
| 90+ | Trigger conditions + oversight packet + batch sign-off + async approval + PR integration workflow |
| 75-89 | Trigger conditions + oversight packet + batch sign-off |
| 50-74 | Basic human review mention, no structured packet |
| 25-49 | No human oversight concept |

**Check for:** Trigger conditions (auth/payment/PII/line-count), oversight packet template, batch sign-off, PR integration, async approval path.

### 7. Validation & Testing (weight: 10%)
Evaluates self-testing of multi-agent workflows.

| Score | Criteria |
|-------|----------|
| 90+ | Acceptance tests for parallel dispatch + conflict + failure + dependency + max-children + coordinator-resume, validated traces |
| 75-89 | Acceptance tests covering basic scenarios (parallel + failure + dependency) |
| 50-74 | Manual testing only |
| 25-49 | No multi-agent-specific testing |

**Check for:** TC8-type acceptance cases, validated trace documents, stress tests (design_stale, coordinator interrupt, file conflict).

## Composite Calculation

```
Raw = Orchestration×0.15 + Parallel_Safety×0.15 + State_Sharing×0.10
    + Failure_Recovery×0.15 + Dependency×0.10 + Human_Oversight×0.10
    + Validation×0.10

Score = round(Raw)
```

## Audit Procedure

1. Load all multi-agent skills: `autonomous-multi-agent`, `subagent-driven-development`, `team-coordination`
2. Load team-coordination references: `multi-agent-coordination.md`, `multi-agent-validation-trace.md`, `coordinator-handoff-protocol.md`, `subagent-progress-spec.md`
3. Score each dimension against the criteria above
4. Identify gaps and classify severity (P0/P1/P2)
5. Prioritize fixes: Failure Recovery → Parallel Safety → State Sharing → Orchestration → Dependency → Human Oversight → Validation

## Historical Baseline

| Version | Composite | Notes |
|---------|-----------|-------|
| v2.7.0 (initial audit) | 72/100 | Pre-hardening: no timeout, no retry, no conflict validator, no handoff, no progress, homogeneous agents |
| v2.7.0 (GAP-1/2) | 80/100 | Timeout + exponential backoff + circuit breaker added |
| v2.7.0 (GAP-3/4) | 83/100 | Pre-dispatch validator + Coordinator handoff protocol |
| v2.7.0 (GAP-5+Phase3) | 84/100 | Progress spec + heterogeneous agent dispatch |
