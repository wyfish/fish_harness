# Multi-Agent Coordination — Validation Traces

This reference captures illustrative multi-agent coordination traces. Use them as templates, not as current runtime proof. Repeatable control-plane evidence comes from `autonomous-multi-agent/tests/run_validation.py`; live Agent claims require dated `delegate_task` handles and completed outputs from the target environment.

## Lean Route: CSV Export Feature (5 agents, 3 tasks)

**Scenario:** Users can export CSV with selected columns. Bounded feature, clear scope → lean route.

**Agents:** Coordinator (Agent-0), Implementer-A (Agent-1), Implementer-B (Agent-2), Reviewer (Agent-3), Verifier (Agent-4)

**Plan:**
```json
{
  "route": "lean",
  "tasks": [
    {"id": "T1", "name": "Backend CSV endpoint", "owner": "Agent-1", "parallel_eligible": true, "depends_on": [], "files": ["src/export/csv.py"]},
    {"id": "T2", "name": "Frontend export UI", "owner": "Agent-2", "parallel_eligible": true, "depends_on": [], "files": ["src/ui/ExportDialog.jsx"]},
    {"id": "T3", "name": "Integration test + docs", "owner": "Agent-1", "parallel_eligible": false, "depends_on": ["T1","T2"]}
  ]
}
```

**Illustrative step trace (32 expected steps):**

### Phase 1: Routing & Planning (Coordinator)
```
1a  software-development → claw-inspired-operator
1b  Operator dispatch: 'New task' → engineering-fast-slow-router
1c  Router classifies: bounded feature, clear scope → lean
1d  Lean creates spec stub (acceptance already explicit)
1e  Lean loads task-planning for task decomposition
1f  Task-planning produces: T1(backend), T2(frontend), T3(integration)
1g  Coordinator assigns ownership: T1→Agent-1, T2→Agent-2
1h  Coordinator declares T1+T2 parallel_eligible (disjoint surfaces)
1i  Plan persisted to .hermes/state/plan.json
```

### Phase 2: Parallel Implementation
```
2a  Agent-1 reads plan.json, claims T1
2b  Agent-2 reads plan.json, claims T2
2c  Agent-1 executes T1: lean lane → TDD (RED→GREEN→REFACTOR)
2d  Agent-2 executes T2: lean lane → TDD
2e  Agent-1 runs dual-review on T1? NO — self-review PROHIBITED. Reviewer (Agent-3) does it.
2f  Agent-2 completes T2, ready for review
```

### Phase 3: Review (Agent-3)
```
3a  Reviewer picks up T1 for dual-review
3b  T1 acceptance: does backend endpoint satisfy spec? → PASS
3c  T1 quality: automated (lint, tests, security_enforcer) + manual → PASS
3d  T2 dual-review: same pipeline → PASS
3e  Review batch: T1+T2 share acceptance basis — batch review lawful
3f  Agent-1 writes T1 artifact: .hermes/state/tasks/T1.json
3g  Agent-2 writes T2 artifact: .hermes/state/tasks/T2.json
```

### Phase 4: Coordinator Reconciliation
```
4a  Coordinator polls T1+T2 artifacts — both complete, review PASS
4b  Conflict check: T1 files vs T2 files — disjoint ✓
4c  Coordinator dispatches T3: depends_on satisfied
4d  Agent-1 executes T3, Reviewer reviews T3
4e  Coordinator confirms all 3 tasks complete, reviews fresh
```

### Phase 5: Final Verification (Agent-4)
```
5a  Verifier loads final-verification
5b  Maps acceptance criteria to evidence from all 3 artifacts
5c  Checks review coverage: all fresh ✓
5d  Runs green_contract_validator.py --required L2 → SATISFIED
5e  Issues COMPLETE verdict
```

---

## Full Route: Multi-tenant Auth Refactoring (6 agents, 5 tasks)

**Scenario:** Refactor auth system for multi-tenant support. Architecture-affecting, multi-component → full route.

**Agents:** Coordinator (Agent-0), Designer (Agent-1), Implementer-A (Agent-2), Implementer-B (Agent-3), Reviewer (Agent-4), Verifier (Agent-5)

**Key difference from Lean:** Design gate with approval sharing, stale design detection, L3 green contract.

**Illustrative step trace (39 expected steps):**

### Phase 1: Design Gate
```
D1  Coordinator routes to full → design-spec
D2  Designer produces design artifact (auth middleware, tenant contract, migration, rollback)
D3  Cross-module design — explicit enough for task decomposition
D4  Coordinator presents design for approval
D5  Design approved → persisted as .hermes/state/design.md (rev v1)
D6  Coordinator publishes design for all agents
```

### Phase 2: Task Planning
```
P1  Coordinator loads task-planning with approved design
P2  Output: T1(auth), T2(tenant), T3(migration), T4(integration+e2e)
P3  Multi-agent: T1→Agent-2, T2→Agent-3, T1+T2+T3 parallel_eligible (disjoint)
P4  Reviewer: Agent-4 (different from all implementers)
P5  Plan persisted with design_basis: design.md rev v1
```

### Phase 3: Parallel Implementation + Stress Test
```
I1  Agent-2 reads design.md + plan.json → claims T1
I2  Agent-2 executes T1: full lane → TDD
I3  Agent-3 reads design.md + plan.json → claims T2 (disjoint surface)
I4  Agent-2 claims T3 (migration) after T1 complete
I5  ⚡ STRESS: During T3, Agent-2 discovers auth interface needs change → design STALE
I6  Agent-2 signals 'blocked: design_stale' → Coordinator intervenes
I7  Coordinator updates design.md → rev v2. Updates plan.json basis_revision
I8  ALL implementers re-read design.md rev v2 before continuing
```

### Phase 4: Review
```
R1  Reviewer dual-review T1: acceptance against design rev v2 → PASS
R2  T1 Quality: security-review (auth surface) + security_enforcer → PASS
R3  Reviewer dual-review T2: tenant resolver matches design contract → PASS
R4  T2 Quality: PASS — cache invalidation correct, no cross-contamination
R5  Reviewer dual-review T3: migration forward/reverse tested, idempotent → PASS
R6  CRITICAL: all reviewed_revision match design.md rev v2 — FRESH ✓
R7  Review batching: T1+T2+T3 NOT batched — auth/tenant/migration are different risk surfaces
R8  Completion artifacts written to .hermes/state/tasks/ with design_basis: rev v2
```

### Phase 5: T4 Dispatch (Dependency Chain)
```
C1  Coordinator polls T1+T2+T3 — all complete
C2  Dispatches T4: integration + E2E tests + docs
C3  Agent-3 executes T4: E2E tests verify tenant isolation
C4  Agent-3 writes docs: ADR updated
C5  Reviewer reviews T4: acceptance + quality → PASS
```

### Phase 6: Final Verification (L3)
```
V1  Verifier loads final-verification — full route → L3 green contract
V2  Maps design acceptance criteria → evidence (all from design.md rev v2)
V3  Checks review coverage: all 4 tasks fresh ✓
V4  Checks design basis: all task packets reference design.md rev v2 ✓
V5  Runs green_contract_validator.py --required L3 → SATISFIED
V6  Checks infrastructure: security-review, database-migration, e2e, docs ✓
V7  Issues COMPLETE verdict
```

### Recorded stress expectations (not current executable results)
1. Design stale during parallel work → Coordinator repairs → re-approve
2. Approval truth shared across 6 agents
3. Packet basis mismatch after design update → revalidation
4. Cross-module file conflict detection (disjoint surfaces)
5. Review NOT batched across different risk surfaces
6. Coordinator recovery after interruption (persisted plan state)
7. L3 vs L2 green contract (workspace + cross-package)
8. Design spec-shortcut mode multi-agent compatibility

---

## State Directory Convention

All multi-agent coordination uses the project's `.hermes/state/` directory:

```
.hermes/state/
├── design.md              ← Design artifact (full route)
├── plan.json              ← Task plan with ownership/parallel/dependency
├── tasks/
│   ├── T1.json            ← Completion artifact (Implementer writes)
│   ├── T2.json
│   └── T3.json
├── reviews/
│   └── batch-T1T2.json    ← Review verdict (Reviewer writes)
└── verification.json      ← Final verification (Verifier writes)
```

## State Sharing Artifact Schema

```json
{
  "task_id": "T1",
  "agent_id": "Agent-1",
  "status": "complete",
  "route": "lean",
  "design_basis": "design.md rev v2",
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

## Pitfalls

1. **Two agents modifying the same file surface silently.** Always check `changed_files` in completion artifacts before dispatching dependent tasks. The Coordinator's conflict resolution matrix catches file overlap.
2. **Self-review in multi-agent mode.** The implementer agent cannot review its own task. The plan must designate a different reviewer agent. This is enforced by the `reviewer` field in task-planning.
3. **Stale design basis after parallel work.** During full route execution, if one implementer discovers a design gap, the Coordinator must update the design AND have all agents re-read before continuing. Packet basis mismatch is caught by task-planning's Persistence Rule.
4. **Coordinator session interruption.** If the Coordinator's session ends, the plan state is recoverable from `.hermes/state/plan.json`. Designate a backup Coordinator in plan metadata. Implementers should write partial progress artifacts so a replacement Coordinator can resume.