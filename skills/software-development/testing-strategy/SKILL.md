---
name: testing-strategy
description: "Unit/integration testing strategy, fixtures, mocks, flaky tests."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [testing, unit, integration, fixtures, mocks, flaky-tests]
    related_skills: [test-driven-development, e2e-testing, contract-testing, performance-testing, final-verification]
---

# Testing Strategy

## Role

Choose and execute a proportionate testing strategy across unit, integration, contract, E2E, and regression evidence. This is a domain helper, not a replacement for TDD, lane gates, or final verification.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing a unit/integration test strategy
- Adding fixtures, factories, mocks, or test data controls
- Investigating flaky, slow, order-dependent, or environment-dependent tests
- Defining coverage and evidence requirements for a feature or bug fix

## Test Selection

| Risk / boundary | Preferred evidence |
|---|---|
| Pure function or local rule | Focused unit test with boundary cases |
| Database, filesystem, queue, or external adapter | Integration test with controlled dependency |
| Service-to-service schema | `contract-testing` |
| User journey or browser behavior | `e2e-testing` |
| Throughput, latency, saturation | `performance-testing` |
| Probabilistic AI behavior | `llm-evaluation` plus deterministic checks |

## Minimum Strategy Contract

- behavior and risk under test
- test level and why it is proportionate
- fixture/data isolation and cleanup
- deterministic clock, randomness, network, and external-service controls
- failure artifact and reproduction command
- required local/CI command and acceptance threshold
- scope from the accepted plan: affected packages' whole-directory runners, full workspace discovery for L3, and AC-bound cross-package checks; report declarations or repeated subsets cannot redefine that scope
- for changed state/permissions/persistence/retry invariants, one decisive counterexample or a reference to an already executed applicable test, including observed outcome and any gap; select by affected invariant, not just changed filenames
- a real independent historical baseline captured before current runs; compare required prior passing test/business identities, not just totals, and disclose historical failures/environment differences without rewriting them

## Flaky-Test Loop

1. reproduce with the exact command and repetition count
2. classify timing, ordering, isolation, environment, dependency, or product defect
3. change one cause at a time
4. add a regression or diagnostic test
5. rerun focused and affected suites, then record residual uncertainty

## Verification Checklist

- [ ] Tests assert behavior, not implementation trivia
- [ ] Boundary, error, retry, and empty-state cases are covered
- [ ] Fixtures do not leak state across tests
- [ ] Parallel execution is safe or explicitly disabled
- [ ] External dependencies are controlled and observable
- [ ] CI command and evidence artifact are reproducible
- [ ] Flake rate and quarantine decisions are documented

## Pitfalls

- Static specification/line coverage is not executed behavior, and executed local behavior is not commercial delivery or production readiness. A TODO/CRUD smoke or internal score proves only its disclosed scope, not payment, authorization, persistence, or concurrent-use guarantees.
- Do not hide failures with skips or unbounded timeouts.
- A mock that removes the risk boundary can create false confidence.

## Do Not

- equate line coverage with behavioral confidence
- hide a failing test by widening timeouts or marking it skipped without reason
- use mocks that remove the boundary risk being tested
- add a second testing controller; let the selected lane and TDD gate remain authoritative
