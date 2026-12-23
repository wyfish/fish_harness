---
name: dependency-migration
description: "Migrate external dependencies: APIs, databases, caches, queues."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [migration, dependency, api, database, integration, rollback]
    related_skills: [database-migration, release-management, observability-standards, incident-response, contract-testing, dual-review]
---

# Dependency Migration

## Role

External dependency migration helper. Use when replacing or upgrading an external service, API provider, database engine, cache, message queue, or third-party SDK. Complements `database-migration` (covers schema/data changes within the same DB), `release-management` (covers deployment mechanics), and `contract-testing` (covers integration boundary verification).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Migrating from one API provider to another (e.g., Stripe → Braintree, SendGrid → SES)
- Switching database engines (e.g., Redis → Valkey, PostgreSQL → CockroachDB)
- Replacing a message queue or event bus
- Upgrading a third-party SDK with breaking API changes
- Moving from self-hosted to managed service (or vice versa)
- Replacing an analytics, logging, or monitoring backend

Do not use for internal schema changes — use `database-migration` instead. Do not use for in-place library upgrades with compatible APIs — those are standard dependency updates.

## Migration Phases

### Phase 1: Pre-Migration Assessment

1. **Inventory old dependency usage:** every call site, configuration, error handler, retry/fallback path
2. **Map old → new interface:** what changes (method names, parameters, response shapes, error types, auth)
3. **Identify data that must be migrated:** API keys, webhook registrations, persistent state in the old service
4. **Define the migration window:** can both services run concurrently? Is there a hard cutover deadline?
5. **Assess rollback complexity:** can you switch back instantly, or does migration have irreversible steps?

### Phase 2: Dual-Write (Write to Both)

**Goal:** new system receives writes before it serves reads. No production traffic depends on the new system yet.

```text
┌──────────┐     write      ┌──────────┐
│          │───────────────→│   OLD    │
│   App    │                │  System  │
│          │───────┐        └──────────┘
└──────────┘       │
                   │  write   ┌──────────┐
                   └─────────→│   NEW    │
                              │  System  │
                              └──────────┘
```

Implementation pattern:

```python
def create_order(data):
    # Write to old system (still authoritative)
    old_result = old_client.create(data)
    try:
        # Write to new system (best-effort, non-blocking)
        new_client.create(data)
    except Exception:
        logger.warning("new system write failed — old system is authoritative")
    return old_result
```

**Rules:**
- Old system remains authoritative for reads and writes
- New system write failures must NOT break the application
- Monitor dual-write success rate — target >99% before proceeding
- Run dual-write for at least one full business cycle (24h-7d depending on traffic patterns)

### Phase 3: Backfill Historical Data

If the migration needs historical data in the new system:

```python
def backfill_orders(batch_size=1000):
    last_id = 0
    while True:
        batch = old_client.list_orders(
            created_before=cutover_time,
            after_id=last_id,
            limit=batch_size
        )
        if not batch:
            break
        for order in batch:
            new_client.create(order.to_new_format())
        last_id = batch[-1].id
        logger.info(f"Backfilled {len(batch)} orders, last_id={last_id}")
```

**Rules:**
- Batch with checkpoints (resumable after failure)
- Rate-limit to avoid overwhelming the new system
- Validate data integrity: sample N records, compare old vs new
- Track progress: total, completed, errors, ETA

### Phase 4: Shadow Reads (Read from Both, Serve Old)

**Goal:** verify new system returns correct data before serving it to users.

```python
def get_order(order_id):
    # Serve from old system (authoritative)
    result = old_client.get(order_id)

    # Shadow read from new system (compare, don't serve)
    try:
        new_result = new_client.get(order_id)
        if not results_match(result, new_result):
            logger.warning("shadow read mismatch",
                order_id=order_id,
                old=result.summary(),
                new=new_result.summary())
        metrics.increment("shadow_read_match" if match else "shadow_read_mismatch")
    except Exception:
        metrics.increment("shadow_read_error")

    return result
```

**Rules:**
- Old system still serves all production traffic
- New system read failures must NOT affect users
- Target >99.9% shadow read match rate before proceeding
- Log mismatches with enough detail to diagnose

### Phase 5: Canary Switch (Gradual Traffic Migration)

**Goal:** gradually route real traffic to the new system, starting with low risk.

```python
def get_order(order_id):
    # Percentage-based routing
    if hash(order_id) % 100 < canary_percentage:
        return new_client.get(order_id)
    return old_client.get(order_id)
```

**Canary progression:**

| Stage | Traffic % | Duration | Exit Criteria |
|-------|-----------|----------|---------------|
| Canary 1 | 1% | 1 hour | Error rate < baseline, p95 latency < 2x baseline |
| Canary 2 | 10% | 4 hours | Error rate stable, no data mismatches |
| Canary 3 | 50% | 24 hours | All metrics within SLO, no user reports |
| Full | 100% | — | Old system still running in read-only for rollback |

**Rollback at any stage:** set canary percentage to 0. Instant.

### Phase 6: Cutover and Deprecation

After 100% traffic on the new system for a monitoring period:

1. **Keep old system in read-only mode** for one additional monitoring period (safety net)
2. **Remove dual-write code** — old system write paths can be deleted
3. **Remove old client library, credentials, config**
4. **Update documentation:** runbooks, architecture diagrams, onboarding guides
5. **Archive old system data** per retention policy

## Migration Guide → Task Decomposition

When migrating based on an upstream changelog or migration guide (e.g., "Django 3.2 → 4.2 upgrade guide"), use this template to convert the guide into executable tasks. This bridges the gap between "read the upstream docs" and "produce a task plan."

### Template

```text
Dependency Upgrade Task Plan
source: <upstream migration guide URL>
version_from: <old version>
version_to: <new version>

For each breaking change or deprecation listed in the upstream guide:

Task <N>: <Change description from upstream guide>
  - grep pattern: <command to find every affected call site>
  - fix: <before → after code transformation>
  - compatibility: <does old code still work during transition? yes/no>
  - test: <specific test to verify this fix>
  - rollback: <how to undo this specific change>

Global tasks (always add):
  Task G1: Run full test suite against upgraded dependency
  Task G2: Check for deprecation warnings (enable warnings-as-errors if possible)
  Task G3: Update dependency pin in requirements.txt / pyproject.toml / package.json
  Task G4: Update CI cache key for new dependency version
  Task G5: Verify build succeeds in CI
```

### Rules

- **Order by dependency:** if change B depends on change A, list A first
- **One task per breaking change:** don't batch unrelated fixes — each gets its own verification
- **Grep before fix:** every task must prove it found all call sites before modifying any
- **Compatibility window:** if old and new code must coexist during migration, the task must state how
- **Regression test first:** if a breaking change has no test coverage, add the test before the fix

## Rollback Strategy

| Migration Stage | Rollback Action | Time to Rollback |
|----------------|-----------------|------------------|
| Dual-write | Stop writing to new system. Old is still authoritative. | Instant |
| Backfill | Stop backfill script. No production impact. | Instant |
| Shadow reads | Stop shadow reads. Old still serves all traffic. | Instant |
| Canary | Set percentage to 0. Instant fallback to old. | Instant |
| Full cutover | Switch back to old (if still in read-only mode). If old is decommissioned, deploy previous version. | Minutes to hours |

**Golden rule:** the old system is NEVER decommissioned until the new system has served 100% traffic for at least one full business cycle with no incidents.

## Observability Requirements

Every migration phase must be monitored:

- **Dual-write success rate:** new system write failures
- **Shadow read match rate:** old vs new data consistency
- **Canary error rate:** new system errors vs old system baseline
- **Canary latency:** p95/p99 comparison
- **Data integrity:** sampling-based comparison dashboard
- **Business metrics:** did the migration change user-facing behavior?

## Migration Packet

```text
Dependency Migration Packet
migration_type: <api-provider | database-engine | message-queue | sdk-upgrade | other>
old_dependency: <name and version>
new_dependency: <name and version>
current_phase: <pre-migration | dual-write | backfill | shadow-reads | canary | cutover>
call_site_count: <number of code locations using the old dependency>
data_to_migrate: <yes/no, volume, approach>
dual_write_success_rate: <percentage>
shadow_read_match_rate: <percentage>
canary_percentage: <0-100>
rollback_available: <yes/no, expected time>
owner: <name>
next: <narrowest next action>
```

## Pitfalls

1. **Assuming the new API has identical semantics.** Different providers have different idempotency guarantees, rate limits, error codes, and retry behavior. Test every call site, not just the happy path.

2. **Decommissioning the old system too early.** The old system is your rollback safety net. Keep it running (even in read-only mode) until you have production evidence the new system is stable.

3. **Skipping shadow reads.** Dual-write proves the new system CAN receive data. Shadow reads prove it returns CORRECT data. Without shadow reads, your first real user is the test.

4. **No observability during canary.** A 1% canary with no monitoring is a blind rollout. Track errors, latency, data mismatches, and business metrics from canary start.

5. **Backfill without checkpointing.** A 6-hour backfill that fails at 90% must be resumable, not restartable.

## Do Not

- Migrate without a tested rollback path at every phase
- Skip shadow reads — dual-write alone doesn't verify correctness
- Decommission the old system before the new system has proven stable for a full business cycle
- Run a canary without observability dashboards active
- Treat dependency migration as a simple config change — it's a multi-phase engineering project