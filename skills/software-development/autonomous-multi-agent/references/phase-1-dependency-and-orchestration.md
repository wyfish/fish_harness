<!-- TRIAGED 2026-08-20: sections of this document reference orchestration scripts
(dynamic_orchestrator / coordinator_heartbeat / message_bus / state_store / etc.) that were
archived or deleted in the orchestration-script triage. Historical reference only; the active
control-plane scripts are plan_guardrail, pre_dispatch_validator, dependency_resolver,
review_batcher, context_compactor, daily_log, plan-md-to-json. See SKILL.md. -->

# Phase 1a: Dependency Resolution (v2.8) + Phase 1b: Dynamic Orchestration (v3.0)

## Dependency Resolution (Phase 1a)

Before spawning, resolve the task dependency DAG to produce an optimized phase schedule:

```bash
# Validate plan for cycles and consistency
python3 autonomous-multi-agent/scripts/dependency_resolver.py validate \
    --plan-file .hermes/state/plan.json

# Resolve dependency order + optimize phase layout
# Replace 3 below with the live delegation.max_concurrent_children value.
python3 autonomous-multi-agent/scripts/dependency_resolver.py resolve \
    --plan-file .hermes/state/plan.json \
    --max-concurrent 3

# Get machine-readable schedule (for Coordinator dispatch logic)
# Replace 3 below with the live delegation.max_concurrent_children value.
python3 autonomous-multi-agent/scripts/dependency_resolver.py schedule \
    --plan-file .hermes/state/plan.json \
    --max-concurrent 3 --format json
```

**The resolver handles:**
- **Linear dependencies** (depends_on): T3 depends on T1 → T3 waits for T1
- **Cross-phase dependencies**: Tasks in Phase 2 automatically depend on ALL Phase 1 tasks completing
- **DAG cycle detection**: Rejects plans with circular dependencies before any work begins
- **Topological ordering**: Guarantees no task executes before its dependencies are satisfied
- **Parallel efficiency scoring**: Reports speedup factor vs. sequential execution

**Task plan supports `cross_phase_depends` field:**

```json
{
  "id": "T4",
  "name": "Integration test",
  "depends_on": ["T1", "T2"],
  "cross_phase_depends": ["T3"],
  "parallel_eligible": false,
  "phase": 2
}
```

**Phase scheduling algorithm:**
1. Topological sort → compute dependency depth for each task
2. Group tasks by depth level (tasks at same depth CAN run in parallel)
3. Split levels exceeding max_concurrent into sequential batches
4. Output phase schedule with parallel groups and efficiency metrics

## Dynamic Orchestration (Phase 1b, v3.0)

Enables real-time adaptation during execution: bidirectional Coordinator↔subagent communication, dynamic dependency discovery, shared artifact caching, and adaptive task sizing.

### Bidirectional instruction channel

The Coordinator can send instructions to running subagents mid-task via per-task inbox files:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

### Dynamic dependency discovery

Subagents can discover at runtime that they need another task's output:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

Circular dependency detection prevents deadlocks.

### Shared artifact cache

Subagents publish artifacts (API schemas, type definitions, contracts) that other subagents can consume:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

### Adaptive task sizing

Analyzes historical completion data to recommend optimal task granularity:

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

Complexity-based recommendations:
| Complexity | Files/task | Tests/task | Tasks total | Phases |
|------------|-----------|------------|-------------|--------|
| low | 1-2 | 2-5 | 1-2 | 1 |
| medium | 2-5 | 5-12 | 2-4 | 1-2 |
| high | 3-7 | 8-20 | 3-6 | 1-2 |
| critical | 1-3 | 10-25 | 1-2 | 1 |
