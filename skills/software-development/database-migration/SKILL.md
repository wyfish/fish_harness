---
name: database-migration
description: "Schema changes, data migrations, or backfills."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [database, migration, schema, alembic, sqlalchemy, django, postgresql, rollback]
    related_skills: [task-planning, dual-review, final-verification, test-driven-development]
---

# Database Migration

## Role

Database migration helper. Use when schema or data changes touch the database. This is not a replacement for `task-planning` — migration tasks are a task type (`data` / `code`) inside the existing plan flow. This skill adds migration-specific safety and testing rules.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: `shared-do-not-rules.md`
## Enter When

- Schema change: add/remove/alter column, table, index, constraint
- Data migration: backfill, transform, or clean up existing rows
- Migration review during `dual-review` quality pass
- Diagnosing a failed migration in production
- Planning a migration for a large table (>1M rows)

## Two Migration Classes

### Schema Migration

Changes database structure. Always paired with a reverse migration.

| Operation | Risk | Lock Duration | Rollback |
|-----------|------|---------------|----------|
| Add nullable column | Low | Instant | Drop column |
| Add NOT NULL column with default | Medium (large table) | Table rewrite on old PG | Drop column |
| Add index | Medium | Table lock until index built (CONCURRENTLY avoids) | Drop index |
| Rename column | High | Breaks all code that references old name | Rename back |
| Drop column | High | Instant but irreversible data loss | Restore from backup |
| Change column type | Highest | Full table rewrite | Reverse cast |

### Data Migration

Transforms existing data. Always test on a staging copy first.

| Operation | Risk | Verification |
|-----------|------|-------------|
| Backfill new column | Medium | COUNT WHERE new_col IS NULL after |
| Transform values | High | Sample diff before/after |
| Delete rows | Highest | COUNT before, backup table |
| Merge duplicates | Highest | Dry-run with ROLLBACK |

## Safety Rules (apply to all migrations)

1. **Every migration must have a tested reverse.** If reverse is impossible (DROP COLUMN), the migration file must state this explicitly with a `# IRREVERSIBLE` comment and reason.

2. **No data loss in schema-only migrations.** `DROP COLUMN` and `DROP TABLE` must go through a deprecation window: mark deprecated in code, ship that, then drop in a subsequent migration.

3. **Large tables (>1M rows) require special handling:**
   - Add indexes with `CONCURRENTLY` (PostgreSQL) to avoid table locks
   - Add NOT NULL columns with a DEFAULT in a separate step from backfilling
   - Never run data migrations that touch every row in a single transaction — batch in chunks of 10K–100K
   - Test migration duration on a staging copy with production-scale data

4. **Data migrations must be idempotent.** If the migration fails halfway and is retried, it must produce the same result. Use `WHERE` clauses that check the target state, not the source state.

5. **Never mix schema and data changes in one migration.** Two separate migration files — schema first, then data. This lets you roll back the data migration without touching the schema.

## Migration Authoring

### Alembic / SQLAlchemy (Python)

```python
# Good: explicit, reversible, safe
def upgrade():
    # Schema: add column
    op.add_column('users', sa.Column('timezone', sa.String(50), nullable=True))
    # Reverse removes it
    # Data migration goes in a SEPARATE migration file

def downgrade():
    op.drop_column('users', 'timezone')
```

```python
# Bad: hidden data loss
def upgrade():
    op.drop_column('users', 'legacy_field')  # IRREVERSIBLE — data gone
```

```python
# Good: batched data migration
def upgrade():
    connection = op.get_bind()
    chunk_size = 10000
    while True:
        result = connection.execute(
            sa.text("""
                UPDATE users
                SET timezone = 'UTC'
                WHERE id IN (
                    SELECT id FROM users
                    WHERE timezone IS NULL
                    LIMIT :chunk
                )
            """),
            {"chunk": chunk_size}
        )
        if result.rowcount == 0:
            break
```

### Django

```python
# Good: schema and data separated
# 0001_add_timezone.py — schema only
migrations.AddField(model_name='user', name='timezone', field=models.CharField(max_length=50, null=True))

# 0002_backfill_timezone.py — data only, uses RunPython
def backfill_timezone(apps, schema_editor):
    User = apps.get_model('auth', 'User')
    User.objects.filter(timezone__isnull=True).update(timezone='UTC')

def reverse_backfill(apps, schema_editor):
    pass  # IRREVERSIBLE — data migration, no schema change to reverse

migrations.RunPython(backfill_timezone, reverse_backfill)
```

### Raw SQL (any framework)

Always write the reverse:

```sql
-- migrate up: 001_add_user_timezone.up.sql
ALTER TABLE users ADD COLUMN timezone VARCHAR(50);

-- migrate down: 001_add_user_timezone.down.sql
ALTER TABLE users DROP COLUMN timezone;
```

## Testing Migrations

Minimum test coverage for every migration:

```python
# test_migration_001.py
def test_upgrade_then_downgrade_roundtrip():
    """Apply migration, verify schema, reverse, verify clean."""
    run_migration('up', '001')
    assert column_exists('users', 'timezone')
    run_migration('down', '001')
    assert not column_exists('users', 'timezone')

def test_data_migration_produces_correct_state():
    """Insert test data in pre-migration state, run migration, verify."""
    insert_test_user(timezone=None)
    run_migration('up', '002_backfill')
    user = get_test_user()
    assert user.timezone == 'UTC'

def test_migration_idempotent():
    """Running migration twice produces same result."""
    run_migration('up', '002')
    state_after_first = capture_user_timezones()
    run_migration('down', '002')  # reverse schema
    run_migration('up', '002')   # re-apply
    state_after_second = capture_user_timezones()
    assert state_after_first == state_after_second
```

## Migration Review Checklist (for dual-review quality pass)

- [ ] Forward and reverse migration both present (or IRREVERSIBLE explicitly stated with reason)
- [ ] No data loss in schema-only migration (DROP COLUMN has deprecation plan)
- [ ] Large tables handled with CONCURRENTLY/batching if needed
- [ ] Data migration is idempotent
- [ ] Schema and data changes are in separate migration files
- [ ] Tests cover upgrade, downgrade, data correctness, and idempotency
- [ ] Migration file named with sequential prefix and descriptive slug
- [ ] No raw SQL without parameterized queries (no f-string SQL)

## Rollback Procedure

If a migration fails in production:

1. **Stop deploys immediately.** Do not ship more code on top of a broken migration.
2. **Check if it's a schema or data failure:**
   - Schema failure (constraint violation, type error, lock timeout): run reverse migration
   - Data failure (wrong values, partial backfill): run reverse migration to restore schema, then fix the data migration
3. **If reverse also fails:** you have a migration bug. Restore from the most recent backup, then fix both forward and reverse.
4. **Post-mortem:** add the missing test case (idempotency, large-table simulation, or edge-case data) before re-attempting.

## Joint Gate with Code Changes

When a database migration accompanies code changes, a **joint gate** is mandatory.
See `design-spec/references/brownfield-legacy-guide.md` for the full joint gate checklist:

- Migration must be reversible (has `downgrade()` or documented rollback)
- Tested against production-scale data
- Lock duration acceptable for traffic patterns
- No data loss (DROPs require 2-phase: mark deprecated → remove next release)
- Backward-compatible during deploy window
- Index changes justified by query plans

The `gate_enforcer.py` script detects migration files and enforces joint gate evidence.

## Pitfalls

1. **Adding a NOT NULL column without a default on a table with rows.** PostgreSQL will fail. Always add as nullable first, backfill, then add NOT NULL constraint.

2. **Running `DROP COLUMN` without checking application code.** Any code that references the column will crash on deploy. Grep the codebase before dropping.

3. **Data migration in the same transaction as schema migration.** If the data migration fails after the schema committed, you have a broken state. Always separate files.

4. **Assuming local dev DB has the same data volume as production.** A migration that takes 50ms on your laptop with 100 rows can take 50 minutes on production with 100M rows. Always test on a staging copy.

5. **Not testing the reverse migration.** If the forward fails in production, you discover the reverse doesn't work either. Test both directions.

## Do Not

- Ship a migration without a tested reverse
- Mix schema and data changes in one migration
- Run data migrations on large tables without batching
- Assume the ORM will protect you from all locking issues — always check the generated SQL
- Skip migration tests because "the ORM handles it"