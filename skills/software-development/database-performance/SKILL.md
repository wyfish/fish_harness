---
name: database-performance
description: "Query tuning, indexes, execution plans, lock contention."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [database, performance, query, indexes, profiling, latency]
    related_skills: [database-migration, performance-testing, observability-standards, security-review]
---

# Database Performance

## Role

Diagnose and improve database latency, throughput, resource use, and query plans with measured evidence. This is distinct from schema migration and generic load testing.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Investigating slow queries, N+1 behavior, lock contention, pool exhaustion, or database regressions
- Designing indexes, partitioning, caching boundaries, or query rewrites
- Establishing database performance baselines and capacity limits

## Route Guidance

- Narrow query/index fix → `lean`; schema/partitioning/topology change → `full` / `design-spec`.
- Schema rollout or data movement → add `database-migration`.
- Load/throughput baseline → add `performance-testing`.
- Production metrics and alerting → add `observability-standards`.

## Minimum Performance Contract

Record workload, dataset scale, query shape, baseline, target percentile/throughput, plan evidence, resource and lock impact, rollout, rollback, and measurement environment.

## Verification Checklist

- [ ] Baseline and target use the same representative workload
- [ ] Execution plan and index selectivity are captured
- [ ] p50/p95/p99 latency and error/resource metrics are measured
- [ ] Write amplification, lock, pool, and storage effects are checked
- [ ] Correctness and transaction semantics remain intact
- [ ] Rollout, rollback, and regression monitoring are defined

## Pitfalls

- Optimize from a representative baseline, not intuition or a tiny local dataset.
- Indexes trade read speed for write, storage, and maintenance cost.
- Preserve correctness and transaction semantics while tuning latency.

## Do Not

- optimize from intuition without a measured baseline
- add indexes without checking write and storage cost
- use a local tiny dataset as production-scale evidence
- trade correctness or isolation for an unbounded latency claim
