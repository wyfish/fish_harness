# Subagent Dispatch & Completion Protocol

## Dispatch Rules

- Each subagent gets `goal` referencing task ID and plan file path (absolute paths only — subagents inherit the parent's cwd, NOT the project root).
- If a task declares `model`, pass it as the per-task model override (requires `delegate_task` model support in the runtime).
- High-priority tasks (1-2) dispatched first; priority 3-5 follow.
- Subagents write completion JSON to `.hermes/state/tasks/<task_id>.json`.
- Subagents are LEAVES — cannot spawn more agents, use clarify, or use memory.

## Allowed-Tools Policy (P1a)

Read the implementer skill's `metadata.hermes.allowed-tools`. If non-empty, pass the list in `delegate_task` context as `allowed_tools: [tool1, tool2, ...]`; the subagent MUST restrict itself to those tools. If absent/empty, default to full toolset. A task whose skill denies `write_file` cannot produce file changes — restrict to analysis/review only.

Example:
```
delegate_task(tasks=[
  {goal: "Security review T1: auth module...",
   context: "Review auth.py for injection vulnerabilities.
             allowed_tools: [read_file, terminal, search_files, patch]
             — NO write_file permitted."}
])
```

## Pre-Dispatch Validation (MANDATORY)

```bash
python3 autonomous-multi-agent/scripts/pre_dispatch_validator.py .hermes/state/plan.json --phase 1
```
Checks: file surface overlap (BLOCKER), DB table overlap (BLOCKER), API contract conflict (WARNING), fixture/mock overlap (WARNING).

## Completion JSON (MUST follow exactly)

```json
{
  "task_id": "T1",
  "status": "complete",
  "files": ["src/export/csv.py"],
  "evidence": {
    "tests_passed": 8,
    "tests_total": 8,
    "changed_files": ["src/export/csv.py"]
  },
  "tdd": {"status": "completed", "red_observed": true, "green_achieved": true},
  "token_usage": {"prompt": 12340, "completion": 5678, "total": 18018},
  "cache_key": "T1:v1:sha256:abc123..."
}
```

- Status values: ONLY `"complete"`, `"done"`, `"DONE"`. NOT `"completed"`.
- Field MUST be `"task_id"` (not `"id"`).
- Evidence MUST be `{changed_files: [...]}` (not a plain string).
- `token_usage` optional but RECOMMENDED — Phase 3 aggregates it into a pipeline cost summary.
- `cache_key` enables result caching (see `context-compaction-and-caching.md`).
