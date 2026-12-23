# Multi-Agent Capability Audit Framework

Use this when auditing the software-development pack's support for multi-agent parallel development. A focused deep-dive beyond Track B TC8 behavioral tests and Track C general commercial readiness. Run as a supplement to Track C, or standalone when the pack's multi-agent support is being evaluated for production deployment.

## Audit Dimensions (7)

Each dimension scored 0-100. Weighted equally for composite.

### 1. Orchestration Model
Evaluates the Coordinator-worker pipeline: plan, dispatch, collect, review, verify.

| Check | Evidence |
|-------|----------|
| Pipeline phases explicit and ordered? | autonomous-multi-agent Phases 1-6 |
| Task decomposition rules for automation? | Phase 1: module boundaries, disjoint surfaces, live configured concurrency limit |
| Batch handling above the live limit? | Phase 1: batch into phases |
| Coordinator SPOF mitigation? | plan.json persistence, backup_coordinator |
| Agent capability differentiation? | Are subagents homogeneous or role-specific? |

### 2. Parallel Safety
Evaluates protection against concurrent modification conflicts.

| Check | Evidence |
|-------|----------|
| File surface disjointness enforced? | pre_dispatch_validator.py (BLOCKER) |
| DB table overlap detected? | pre_dispatch_validator.py (BLOCKER) |
| API contract conflicts detected? | pre_dispatch_validator.py (WARNING) |
| Fixture/mock overlap detected? | pre_dispatch_validator.py (WARNING) |
| Post-hoc conflict cross-check? | Phase 3: changed_files overlap check |
| Pre-dispatch vs post-hoc balance? | Both must exist. Pre-dispatch saves wasted compute. |

### 3. State Sharing
Evaluates how subagents communicate results to the Coordinator.

| Check | Evidence |
|-------|----------|
| Standardized completion artifacts? | .hermes/state/tasks/<id>.json |
| Design basis version tracking? | design_basis field, rev tracking |
| Reviewed revision tracking? | reviewed_revision for stale detection |
| Plan persistence format? | plan.json with owner/parallel/depends_on |
| Partial progress artifacts? | Standardized or ad-hoc? |
| Retry budget tracking? | _retry.json per task |

### 4. Failure Recovery
Evaluates resilience against subagent failures, timeouts, and Coordinator interruption.

| Check | Evidence |
|-------|----------|
| Per-task deadline? | 15 minutes default |
| Stall detection? | 5 minutes of no output |
| Retry budget and backoff? | 3 attempts, 0s→30s→120s exponential |
| Failure class diagnosis? | 5 classes: timeout/stall/env_error/logic_error/ambiguous |
| Circuit breaker? | Per-phase CLOSED→HALF_OPEN→OPEN |
| Coordinator handoff protocol? | 6-step recovery, lineage tracking |
| Emergency (no backup) protocol? | Any agent can claim plan |

### 5. Dependency Management
Evaluates handling of task dependency chains.

| Check | Evidence |
|-------|----------|
| depends_on field in plan? | task-planning: depends_on + parallel_eligible |
| Dependency phase execution? | Phase 5: execute after parallel phase |
| Dependency completion check? | Phase 5: check before dispatch |
| Cyclic dependency detection? | Manual or automated? |
| Dependency visualization? | DAG or matrix? |

### 6. Human Oversight
Evaluates human-in-the-loop integration for multi-agent work.

| Check | Evidence |
|-------|----------|
| Oversight trigger conditions? | auth/payment/PII/>200 lines/new deps/ambiguous AC |
| Batch sign-off for parallel tasks? | Parallel Oversight for Batch Delegation |
| Skip conditions defined? | Purely mechanical, <50 lines, no sensitive surfaces |
| GitHub PR integration? | gh pr create → human review → merge workflow |
| Async sign-off? | Is human review blocking or async? |

### 7. Validation & Testing
Evaluates how well the pack validates its own multi-agent support.

| Check | Evidence |
|-------|----------|
| Acceptance tests for multi-agent? | TC8: 6 sub-tests |
| Validated trace scenarios? | Lean 32-step, Full 39-step, 8 stress tests |
| Edge case coverage? | File conflicts, failure handling, max children, dependency chains, coordinator resume |
| Live model evaluation? | Protocol exists in live-model-eval-protocol.md |

## Scoring

Score each dimension 0-100 using the same scale as Track C:

| Score | Meaning |
|-------|---------|
| 90-100 | Production-grade. No material gaps. |
| 75-89 | Near production. Minor gaps. |
| 50-74 | Internal-team capable. Not yet production. |
| 25-49 | Development-grade. Significant work needed. |
| 0-24 | Missing or placeholder. |

Weighted composite: equal weight across all 7 dimensions.

## Gap Classification

- **High**: Dimension < 60, or a dimension where failure causes resource waste or hangs
- **Medium**: Dimension 60-80, or a dimension with specific correctable gaps
- **Low**: Dimension 80+, cosmetic or specialized-scenario gaps

## Audit Report Template

```
Multi-Agent Parallel Development — Capability Audit
====================================================
Pack version: vX.Y.Z
Audit date: YYYY-MM-DD

Capability           Score   Gap Priority
─────────────────────────────────────────
Orchestration         XX      None/Low/Med/High
Parallel Safety       XX      None/Low/Med/High
State Sharing         XX      None/Low/Med/High
Failure Recovery      XX      None/Low/Med/High
Dependency Mgmt       XX      None/Low/Med/High
Human Oversight       XX      None/Low/Med/High
Validation            XX      None/Low/Med/High
─────────────────────────────────────────
Composite:            XX/100

Gap Analysis:
  GAP-1 [priority]: description → fix path
  GAP-2 [priority]: description → fix path

Industry Comparison:
               Hermes    CrewAI    AutoGen   LangGraph
  Orchestration  ...       ...       ...       ...
  Parallel       ...       ...       ...       ...
  Human-in-loop  ...       ...       ...       ...
  Timeout/retry  ...       ...       ...       ...
  State persist  ...       ...       ...       ...
  Agent diff     ...       ...       ...       ...
  Cost tracking  ...       ...       ...       ...
  Learning curve ...       ...       ...       ...

Verdict:
  Suitable for: <N>-agent routine parallel development.
  Gaps: <highest-priority gaps>.
  Target: fix GAP-X and GAP-Y → score improves to ZZ/100.
```

## Integration with Track C

After running the multi-agent audit, feed the findings into Track C's Collaboration and Recoverability dimensions. Multi-agent-specific improvements (pre_dispatch_validator, circuit breaker, handoff protocol) typically lift both dimensions 2-5 points each.

Record results in `references/last-known-acceptance-status.md` under a dedicated `### Multi-Agent Parallel Development (专项审计)` section.
