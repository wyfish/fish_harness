---
name: game-development
description: "Game systems, gameplay code, real-time loops, engine builds."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [games, gameplay, realtime, unity, unreal, godot, assets]
    related_skills: [performance-testing, frontend-standards, mobile-development, ci-cd-integration]
---

# Game Development

## Role

Guide gameplay systems, real-time loops, assets, tools, multiplayer state, performance, and platform release without replacing the software workflow controller.

## Enter When

- Building gameplay, UI, physics, input, networking, tools, or asset pipelines
- Preparing desktop, console, mobile, or web game builds

## Route Guidance

Use `exploratory` for a prototype or mechanic spike; `lean` for bounded gameplay/features; `full` / `design-spec` for engine, networking, save-data, or multi-platform architecture. Add `performance-testing` for frame time/memory/network budgets and `ci-cd-integration` for build pipelines.

## Minimum Contract

Define target platforms, frame/update budget, simulation authority, deterministic/replay needs, save/version migration, asset ownership, input/accessibility, and release/rollback behavior.

## Verification Checklist

- [ ] Gameplay behavior is tested at fixed and variable frame rates
- [ ] Save/load, pause/resume, disconnect, and device input cases are covered
- [ ] Frame time, memory, asset size, and network budgets are measured
- [ ] Build reproducibility and platform packaging are verified
- [ ] Player-impacting changes have acceptance scenarios

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Pitfalls

- An editor run is not evidence for frame-time, memory, save, or network behavior.
- Save and network schema changes need compatibility and rollback plans.
- Performance fixes must preserve gameplay correctness and accessibility.

## Do Not

- judge real-time behavior from a single editor run
- hide frame drops with arbitrary quality reductions
- change save or network schemas without compatibility and rollback plans
