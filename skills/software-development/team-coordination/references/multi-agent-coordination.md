# Multi-Agent Coordination Protocol

When multiple Hermes agents collaborate on the same plan — e.g., one agent implements, another reviews, a third verifies — coordination shifts from "human assigns tasks" to "agents negotiate boundaries."

## Agent Role Assignment

| Role | Responsibilities | Pack Skills Used |
|------|-----------------|-----------------|
| **Implementer** | Executes task within stated boundary, produces implementation evidence | task lane (fast/lean/full/hotfix), TDD, subagent-driven-development |
| **Reviewer** | Runs dual-review gate, produces acceptance + quality verdicts | dual-review, security-review, e2e-testing |
| **Verifier** | Runs final-verification, maps acceptance criteria to evidence, checks green contract | final-verification |
| **Coordinator** | Owns the plan, assigns tasks, resolves conflicts, ensures gate chain | claw-inspired-operator, task-planning |

## Parallel Lane Coordination

When multiple agents execute independent tasks from the same plan:

```text
Plan: CSV Export Feature (3 independent tasks)
═══════════════════════════════════════════════
Coordinator (Agent-0): owns plan, routes gates

T1: Backend endpoint — Agent-1 (Implementer, lean lane)
T2: Frontend UI     — Agent-2 (Implementer, lean lane)
T3: Integration test — Agent-3 (Implementer, lean lane)

Reviewer (Agent-4): reviews T1→T2→T3 as batched review
Verifier (Agent-5): final-verification for all tasks
```

**Coordination protocol:**

1. **Coordinator** publishes `task-planning` output with explicit task ownership, parallel eligibility, and dependency declarations
2. **Implementer agents** pull one task each, execute independently within task boundary
3. **State synchronization:** each agent writes completion evidence to a shared artifact path (.hermes/state/tasks/<task-id>.json) after dual-review passes
4. **Coordinator** polls completion artifacts — if any task's evidence conflicts or review is stale, blocks progress
5. **Reviewer** runs dual-review on completed tasks (may batch)
6. **Verifier** runs final-verification only when all tasks are complete and review coverage is fresh

## Parallel Safety Rules

- No two agents may modify the same file surface concurrently
- Independent tasks must not share mutation targets (DB tables, API contracts, shared state)
- If two tasks touch the same module boundary, serialize them or add explicit interface contract
- A task that depends on another task's output must declare `depends_on: <task_id>` and wait for completion evidence

## State Sharing Artifact

Each agent writes a completion artifact after dual-review:

```json
{
  "task_id": "T1",
  "agent_id": "Agent-1",
  "status": "complete",
  "route": "lean",
  "review": {
    "acceptance": "PASS",
    "quality": "PASS",
    "reviewed_revision": "abc123"
  },
  "evidence": {
    "tests_passed": 12,
    "lint_clean": true,
    "changed_files": ["src/export.py", "tests/test_export.py"]
  },
  "completed_at": "2026-05-23T15:30:00Z",
  "next": "T2"
}
```

## Conflict Resolution Between Agents

| Conflict Type | Detection | Resolution |
|--------------|-----------|------------|
| File overlap | Coordinator checks changed_files across tasks | Serialize tasks or split surface |
| Contract mismatch | Reviewer detects interface drift during dual-review | Coordinator repairs task boundary, re-dispatches |
| Stale evidence | Verifier checks reviewed_revision vs current | Re-review or remap review coverage |
| Dependency chain break | Coordinator checks depends_on completion before dispatch | Block task until dependency resolves |

## When NOT to Parallelize

- Tasks that share the same file surface (even different functions)
- Tasks in a dependency chain where the downstream task needs the upstream output to start
- Tasks where review batching would blur independent pass/fail truth
- Hotfix lane — serial execution only (urgency + single surface)
