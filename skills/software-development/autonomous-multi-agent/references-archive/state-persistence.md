<!-- TRIAGED 2026-08-20: describes state_store.py / migrate_to_store.py, which were deleted in the orchestration-script triage.
This document is historical reference only; the scripts are not part of the active control plane.
Retained set: plan_guardrail, pre_dispatch_validator, dependency_resolver, review_batcher,
context_compactor, daily_log, plan-md-to-json. See autonomous-multi-agent/SKILL.md. -->

# State Persistence Backend — Reference

## Overview

v3.5.0 introduces a structured state persistence layer for multi-agent coordination.
It replaces flat JSON files with a queryable, atomic backend — SQLite by default,
Redis for distributed deployments.

## Quick Start

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

## Schema

### task_states
| Column | Type | Description |
|--------|------|-------------|
| task_id | TEXT PK | Unique task identifier |
| status | TEXT | NOT_STARTED, IN_PROGRESS, STALLED, COMPLETE, FAILED |
| session_id | TEXT | Owner agent session |
| heartbeat | TEXT | Last heartbeat timestamp (ISO 8601) |
| payload | TEXT | JSON blob: objective, files, owner_id, depends_on |
| created_at | TEXT | ISO 8601 |
| updated_at | TEXT | ISO 8601 |

### dag_edges
| Column | Type | Description |
|--------|------|-------------|
| from_task | TEXT | Source task |
| to_task | TEXT | Target task |
| edge_type | TEXT | 'depends_on' (default) |

### checkpoints
| Column | Type | Description |
|--------|------|-------------|
| task_id | TEXT | Task identifier |
| phase | TEXT | Phase name (implementing, reviewing, etc.) |
| timestamp | TEXT | ISO 8601 |
| data | TEXT | JSON blob: files_touched, tests_passing, etc. |

### cache_entries
| Column | Type | Description |
|--------|------|-------------|
| cache_key | TEXT PK | Task fingerprint key |
| fingerprint | TEXT | Git HEAD or file hash |
| result | TEXT | JSON blob: completion evidence |
| created_at | TEXT | ISO 8601 |

### locks
| Column | Type | Description |
|--------|------|-------------|
| lock_name | TEXT PK | Lock identifier |
| holder | TEXT | Session ID holding the lock |
| acquired_at | TEXT | ISO 8601 |
| ttl_seconds | INTEGER | Seconds until expiry |

## API Reference

### Task Operations
- `task_create(task_id, status, payload)` → bool
- `task_update(task_id, status, **kwargs)` → bool
- `task_get(task_id)` → dict | None
- `tasks_by_status(status)` → list[dict]
- `tasks_all()` → list[dict]

### DAG Operations
- `dag_add_edge(from_task, to_task, edge_type)` → bool
- `dag_get_dependencies(task_id)` → list[str]
- `dag_topological_sort()` → list[str]

### Checkpoint Operations
- `checkpoint_write(task_id, phase, data)` → bool
- `checkpoint_get(task_id)` → dict | None

### Cache Operations
- `cache_lookup(cache_key)` → dict | None
- `cache_store(cache_key, fingerprint, result)` → bool

### Lock Operations
- `lock_acquire(name, holder, ttl_seconds=60)` → bool
- `lock_renew(name, holder, ttl_seconds=60)` → bool
- `lock_release(name, holder)` → bool
- `lock_get_holder(name)` → str | None

## Backend Selection

```python
from state_store import get_store

# Auto: reads HERMES_STATE_BACKEND env var
store = get_store()

# Explicit SQLite
store = get_store(db_path="/custom/path/store.db")
```

## Migration

> *(script removed in 2026-08-20 triage — command no longer available; see SKILL.md retained set)*

Migration imports:
1. `.hermes/state/plan.json` → task_states + dag_edges
2. `.hermes/state/tasks/*.json` → task_states
3. `.hermes/state/tasks/*_checkpoint.json` → checkpoints

After migration, `.hermes/state/.migrated` is written to prevent re-migration.

## Coordinator Integration

> *(coordinator_heartbeat.py archived 2026-08-20 — heartbeat/liveness is handled by Hermes delegate_task lifecycle; this document is historical)*
- If `.hermes/state/store.db` exists → queries task_states for in-flight tasks
- Otherwise → reads flat JSON files (backward compatible)

No changes needed to existing coordinator workflows.

## Redis Backend Details

Same API, different storage:
- Tasks: `task:<id>` keys with JSON values
- DAG: `dag:from:<id>` and `dag:to:<id>` sets
- Locks: `lock:<name>` with `SET NX EX` for atomic TTL
- Checkpoints: `checkpoint:<id>:<phase>` keys

Requires: `pip install redis`
