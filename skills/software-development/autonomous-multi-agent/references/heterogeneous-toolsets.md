# Heterogeneous Agent Dispatch — Toolsets Assignment Guide (v3.0.0+)

Tasks can specify a `toolsets` field in the plan to assign specialized capabilities per subagent.

## Plan Format

```json
{
  "id": "T1", "name": "Backend CSV endpoint",
  "toolsets": ["terminal", "file"]
},
{
  "id": "T2", "name": "Frontend export UI with E2E",
  "toolsets": ["terminal", "file", "browser"]
},
{
  "id": "T3", "name": "External API integration test",
  "toolsets": ["terminal", "file", "web"]
}
```

## Dispatch Example

```python
delegate_task(tasks=[
  {
    goal: "Implement T1: Backend CSV endpoint...",
    toolsets: ["terminal", "file"]       # from plan.json T1.toolsets
  },
  {
    goal: "Implement T2: Frontend export with E2E tests...",
    toolsets: ["terminal", "file", "browser"]  # from plan.json T2.toolsets
  }
])
```

## Assignment Guidelines

| Task Type | Recommended toolsets | Rationale |
|-----------|---------------------|-----------|
| Backend (API, DB, service) | `["terminal", "file"]` | No browser/web needed |
| Frontend (UI components) | `["terminal", "file"]` | No browser unless E2E |
| Frontend + E2E tests | `["terminal", "file", "browser"]` | Need Playwright/Cypress |
| External API integration | `["terminal", "file", "web"]` | Need HTTP calls |
| Code review / security audit | `["terminal", "file", "web"]` | May need dep scanning |
| Documentation only | `["terminal", "file"]` | Minimal toolset |
| Data pipeline / ML | `["terminal", "file", "web"]` | May need dataset downloads |

If a task has no `toolsets` field in the plan, omit the restriction and rely on the active delegation runtime's available capabilities. Treat the table above as packet-design guidance unless the live API exposes per-task toolset controls.

## Toolsets Enforcement (v3.4.2)

Before dispatch, validate that every task's declared toolsets are available in the runtime:

```bash
python3 autonomous-multi-agent/scripts/pre_dispatch_validator.py .hermes/state/plan.json \
    --phase 1 --enforce-toolsets
```

The validator checks:
- Every tool in `toolsets` is in the runtime's available toolsets list
- Backend tasks don't request `browser` (wasteful — flag as WARNING)
- Frontend+E2E tasks DO request `browser` (missing → WARNING)
- No task requests conflicting combinations (e.g., `["terminal","browser"]` without `file` → WARNING)

**Enforcement levels:**
- `--enforce-toolsets=warn` (default): log warnings, don't block
- `--enforce-toolsets=block`: BLOCKER on missing/conflicting toolsets
- `--enforce-toolsets=off`: skip toolsets validation entirely
