# CLAW Alignment for `software-development`

Status: maintainer reference. Use to evaluate alignment, not to widen the public runtime model.

## Purpose

This document records how the `software-development` pack absorbs the most reusable operating ideas from `ultraworkers/claw-code` while keeping the Hermes runtime model simple.

Public runtime model:
- 1 default entry: `claw-inspired-operator`
- 2 routers: `engineering-fast-slow-router`, `engineering-workflow-router`
- 3 lanes: `fast-path-execution`, `lean-disciplined-execution`, full lane = `design-spec` -> `task-planning` -> implementation
- 2 gates: `dual-review`, `final-verification`

Compatibility/reference skills may remain for migration or documentation, but they are not part of the public runtime execution model.

## Imported Claw-Style Principles

- controller-visible truth state
- packet-first delegation
- human sets direction; agents do the labor
- transport is not truth
- recovery before escalation
- parallelism changes scheduling, not standards
- compression reduces ceremony, not truthfulness

## Runtime Core Alignment Summary

### Strong alignment
- `claw-inspired-operator`
  - single default controller
  - explicit controller contract
  - gate-based routing and recovery
  - structured status/outcome model
- `engineering-fast-slow-router`
  - route choice grounded in task size, verification shape, and recovery needs
  - clear escalation triggers
- `lean-disciplined-execution`
  - compact artifacts with preserved gates
  - recoverable state and explicit verdicts
- full lane: `design-spec` -> `task-planning` -> implementation
  - planning is packet-ready rather than prose-only
  - acceptance criteria are future evidence targets

### Medium-strong to strong alignment
- `engineering-workflow-router`
  - resumed/in-flight work stays phase-correct and recoverable
- `fast-path-execution`
  - stays lightweight without becoming ad hoc
  - stronger upgrade triggers and anti-transcript-truth language
- `dual-review`
  - explicit pass ordering and stronger verdict artifacts
- `final-verification`
  - explicit acceptance-to-evidence mapping
  - stronger fresh-evidence and anti-confidence rules

## Compatibility/Reference Surfaces

### `workflow-shared-references`
Status: reference-only surface

Expected role:
- explain shared canon and templates
- support documentation, audit, and pack repair
- never behave like an execution controller

Keep it thin and never present it as a runtime peer of `claw-inspired-operator`.

## Skills Still Worth Tightening

### Medium priority
- `requesting-code-review`
  - harmonize review vocabulary with `dual-review`
  - make evidence and outcome reporting more explicit
- `systematic-debugging`
  - align debugging outputs with runtime-core evidence-state and recovery language
- `test-driven-development`
  - align TDD outcome/reporting language more tightly with shared outcome and compact-status canon

## Bottom Line

The pack is no longer loosely inspired by claw-code. Its runtime core now reflects claw-style controller truth, packetized labor, recovery discipline, and evidence-backed completion inside a public model that stays teachable: one default entry, two routers, three lanes, and two gates.
