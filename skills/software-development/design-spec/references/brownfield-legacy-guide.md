# Brownfield & Legacy Project Guide

How to adapt the software-development pack's methodology when working on
existing (brownfield) codebases rather than greenfield projects.

## Core Principle

Brownfield work is the *norm*, not the exception. The pack's lane/gate/TDD
methodology applies — but the starting point and evidence requirements differ.

## Key Differences from Greenfield

| Aspect | Greenfield | Brownfield |
|--------|-----------|------------|
| Design spec | Full architecture from scratch | Delta spec: ADDED/MODIFIED/REMOVED |
| Task plan | Build new modules | Modify existing modules, respect boundaries |
| TDD | Write new tests | Add tests for changed behavior + regression guard |
| Review surface | Entire new module | Changed files + integration points |
| Verification | New behavior evidence | Changed behavior + no regression evidence |
| Risk | Implementation risk | Integration risk + regression risk |

## Delta Spec Format

For brownfield changes, use the delta-spec template (`design-spec/templates/delta-spec-template.md`):

```markdown
## ADDED
- New endpoint: GET /api/v2/reports/{id}

## MODIFIED
- UserService.authenticate(): added OAuth2 provider support
- AuthMiddleware: updated token validation to support JWT + OAuth2

## REMOVED
- Legacy /api/v1/basic-auth endpoint (deprecated since v2.1)
```

**Rules:**
- Every ADDED item must have acceptance criteria
- Every MODIFIED item must document the BEFORE and AFTER behavior
- Every REMOVED item must reference the deprecation notice and migration path
- If REMOVED breaks a consumer, it requires a migration plan (not just documentation)

## Spec-Lite for Brownfield

For lean lane brownfield work, spec-lite must include:

1. **Impact surface** — which existing modules/files are touched
2. **Integration points** — which other modules depend on the changed surface
3. **Regression risk** — which existing behavior could break
4. **Migration note** — if schema/API changes, how existing consumers migrate

## Legacy Code Specifics

When working on code that:
- Has no tests
- Has no documentation
- Was written by someone who left the team
- Uses deprecated patterns or frameworks

### Before You Touch It

1. **Characterization tests.** Write tests that capture current behavior BEFORE changing anything. These are NOT correctness tests — they document "this is how it works today." If your change breaks one, you now know exactly what changed.

2. **Strangler Fig pattern.** Don't rewrite the legacy module. Write the new one alongside it, route traffic progressively. This is the pack's default approach — use `dependency-migration` for the dual-write/shadow-read/canary switching path.

3. **Safety net.** Before any change, run the existing test suite. If it doesn't pass, fix it first. Your change's test failures must be distinguishable from pre-existing failures.

### Risk Escalation for Legacy

Legacy code changes automatically escalate:
- No existing tests → minimum L2 verification (L1 is insufficient)
- No documentation → requires characterization tests as evidence
- Auth/payment/PII in legacy code → minimum 2 human reviewers + security-review
- >500 line legacy module → requires `systematic-debugging` pre-flight before changes

## DB Migration Joint Gate

When a code change includes a database migration, a **joint gate** is mandatory:
code review AND migration review must BOTH pass before merge.

### Joint Gate Rules

1. **Detection:** gate_enforcer.py checks if changed files include migration paths
   (`migrations/`, `alembic/versions/`, `*.sql`, `schema.rb`)

2. **Joint evidence required:**
   - Migration is reversible (has `downgrade()` or documented rollback)
   - Migration tested against a copy of production data (or representative sample)
   - Migration performance tested (execution time + lock duration on >10K row tables)
   - No data loss: `ADD COLUMN` with default OK; `DROP COLUMN` requires 2-step migration
     (mark deprecated → remove in next release)
   - Backward-compatible: old code works with new schema (expand phase before contract phase)

3. **Joint review checklist:**
   ```
   DB Migration Joint Gate — <migration_id>
   ═══════════════════════════════════════════
   [ ] Migration has reversible downgrade
   [ ] Tested on production-scale data (row count ≥ current)
   [ ] Lock duration acceptable for traffic patterns
   [ ] No data loss (DROPs are 2-phase)
   [ ] Backward-compatible during deploy window
   [ ] Index changes justified by query plans
   [ ] Migration file timestamp is sequential (no conflicts)
   [ ] CI passes with migration applied
   ```

4. **Lane impact:**
   - fast lane: NO database migrations allowed (auto-blocked by lane_contract_validator)
   - lean lane: simple migrations only (ADD COLUMN, CREATE INDEX, no data migration)
   - full lane: any migration with joint gate evidence
   - hotfix lane: emergency migration allowed with post-hoc review within 24h

### Integration with database-migration Skill

The `database-migration` skill's existing safety checklist now feeds into this
joint gate. When `gate_enforcer.py` detects migration files, it requires the
`database-migration` skill's safety checklist as evidence.

## When Brownfield ≠ Brownfield

Some codebases are "brownfield" in age but "greenfield" in test coverage,
documentation, and contributor knowledge. Use judgment:

| Signal | Treat as |
|--------|----------|
| >80% test coverage, active docs | Greenfield with legacy label |
| 0% test coverage, no docs | Legacy — full safety net |
| Mixed (some modules tested, some not) | Brownfield with risk-based escalation |

Default: treat unknown code as legacy until proven otherwise.
