---
name: data-engineering
description: "ETL/ELT, data platforms, pipelines, lineage, governance."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [data, etl, elt, pipelines, warehouse, lake, streaming, lineage]
    related_skills: [data-quality-review, database-migration, event-driven-systems, observability-standards, cloud-infrastructure]
---

# Data Engineering

## Role

Guide data pipelines and platforms while preserving the software controller's lane and gate authority. Covers ETL/ELT, batch and streaming, warehouses/lakes, lineage, governance, backfills, and reconciliation.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Building or changing ETL/ELT, batch, streaming, warehouse, lake, or data-serving pipelines
- Designing data lineage, retention, governance, partitioning, or backfill behavior
- Reviewing data reconciliation, data contracts, or pipeline reliability

## Route Guidance

- Bounded pipeline change → `lean`; platform/topology or migration change → `full` / `design-spec`.
- Schema/data migration → add `database-migration`.
- Dataset/corpus quality → add `data-quality-review`.
- Queue/stream delivery semantics → add `event-driven-systems`.
- Deployment topology → add `cloud-infrastructure`.

## Minimum Contract

Define source/target ownership, schema and data contract, freshness/latency SLA, idempotency and replay, partitioning, lineage, quality checks, privacy/retention, backfill and rollback.

## Verification Checklist

- [ ] Schema compatibility and null/duplicate handling tested
- [ ] Incremental, retry, replay, and backfill behavior tested
- [ ] Reconciliation counts/totals are reproducible
- [ ] Data quality failures are observable and actionable
- [ ] PII access, retention, and deletion behavior are explicit
- [ ] Checkpointing, recovery, and rollback are documented

## Pitfalls

- A successful job exit does not prove data correctness.
- Backfills need bounded cost, load, replay, and rollback controls.
- Late or malformed data must be observable rather than silently dropped.

## Do Not

- treat a successful job exit as proof of data correctness
- run an unbounded backfill without cost, load, and rollback controls
- silently drop malformed or late data
- force-load this skill for ordinary database CRUD with no pipeline surface
