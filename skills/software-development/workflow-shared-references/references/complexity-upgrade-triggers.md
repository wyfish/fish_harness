# Complexity Upgrade Triggers

Use this reference when routing new work or re-evaluating a task that started small.

If any trigger below is present, prefer `full` unless there is strong evidence that `lean` is still sufficient.

## Trigger List
- external integrations with behavioral or failure-mode coupling
- scheduled, async, queue, worker, or retry-driven execution
- multi-user, permission, RBAC, or tenant boundaries
- billing, quota, limits, subscription, or usage accounting
- schema migration, backfill, reconciliation, or compatibility-window work
- canary, staged rollout, rollback, kill switch, or release gating
- audit, compliance, safety, or evidence-mapping requirements
- cross-service contracts or multiple deployable components

## Interpretation
- One trigger may still fit `lean` if scope is tightly bounded and failure modes are simple.
- Two or more triggers usually mean `full`.
- Any migration + rollout/rollback combination should default to `full`.

## Router Rule
When upgrading, say so explicitly in the routing decision:

```text
Upgrade triggers
- present: <trigger list>
- route impact: <why lean/fast is no longer enough>
- next: <design-spec>
```
