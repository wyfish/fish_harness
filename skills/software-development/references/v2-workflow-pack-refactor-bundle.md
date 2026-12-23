# V2 Workflow Pack Refactor Bundle

Status: historical maintainer reference.
Not a runtime authority.
Current runtime authority is the live `software-development` skills plus the shared canon/reference files they explicitly cite.

## Purpose

This bundle records the intended v2 refactor shape for the workflow pack.
Use it to understand migration intent, not to define a second runtime model.

## Design Goals

1. One public execution controller
- `claw-inspired-operator`

2. Two routers with non-overlapping jobs
- `engineering-fast-slow-router` for new work
- `engineering-workflow-router` for resumed or in-flight lean/full work

3. Three execution lanes with clearer boundaries
- fast
- lean
- full

4. Compatibility and orientation separated from runtime control
- `default-engineering-entry` is a removed historical redirector name kept here only for migration context
- `engineering-pack-operator` and `discipled-engineering-loop` are also historical names, not live runtime skills
- `workflow-shared-references` is reference-only

5. Minimal operational state
- no large repeated readiness/status matrices in routine execution

6. Low-token default behavior
- compact updates unless blocked, rerouting, reviewing, or verifying

7. Harder fast/lean/full boundaries
- fast bypasses spec only when eligibility is clear
- lean keeps all gates but compresses artifacts
- full remains design-first and planning-first

## Target Topology

### Public runtime core
- `claw-inspired-operator`
- `engineering-fast-slow-router`
- `engineering-workflow-router`
- `fast-path-execution`
- `lean-disciplined-execution`
- full lane = `design-spec` -> `task-planning` -> implementation
- `dual-review`
- `final-verification`

### Compatibility/reference surfaces
- historical names only: `default-engineering-entry`, `engineering-pack-operator`, `discipled-engineering-loop`
- `workflow-shared-references`

### Shared canon references
- `workflow-shared-references/references/pack-field-canon.md`
- `workflow-shared-references/references/shared-status-templates.md`
- `workflow-shared-references/references/shared-outcome-schema.md`

## Role Boundaries

### `claw-inspired-operator`
Role: sole default execution controller

Must:
- run preflight
- choose the right router
- continue automatically until a truthful pause or completion point
- preserve gate discipline
- keep minimal recoverable state visible

Must not:
- compete with documentation/orientation skills
- emit large repeated state blocks during routine execution
- treat routing as a stopping point

### Historical entry-like names
Role: migration-reference names only

Historical names mentioned in this bundle:
- `default-engineering-entry`
- `engineering-pack-operator`
- `discipled-engineering-loop`

Interpretation rules:
- none of these is a live runtime entry
- broad execution always starts from `claw-inspired-operator`
- orientation-only requests may use `workflow-shared-references`, but it is not a runtime entry
- planning-only requests may use `plan`; `task-planning` handles the formal planning gate

Must not:
- be documented as co-equal controllers
- be reintroduced as wrapper/operator aliases in active pack docs
- imply a second controller model or second status canon

### `workflow-shared-references`
Role: reference-only

Must:
- explain lanes, gates, and entry skills
- direct execution requests to `claw-inspired-operator`

Must not:
- act as an execution controller
- act as a second router

### `engineering-fast-slow-router`
Role: intensity router for new tasks

Must:
- classify `fast | lean | full`
- hand off immediately to the next skill

Must not:
- behave like a phase router
- become a general execution controller

### `engineering-workflow-router`
Role: phase router for resumed/in-flight lean/full work

Must:
- identify the next lawful phase from current artifact state
- route directly into the next required skill

Must not:
- re-run top-level intensity routing without a material rescope
- become a second top-level controller

### `fast-path-execution`
Role: smallest safe lane for tightly bounded low-risk work

Must:
- execute directly when fast eligibility is actually met
- stay small and avoid unnecessary ceremony
- escalate when fast conditions fail

Must not:
- absorb lean/full work by convenience
- claim completion without required verification

### `lean-disciplined-execution`
Role: compact but fully gated lane for medium-small non-trivial work

Must:
- preserve compact spec, compact plan, bounded execution, task review, and final verification
- stay low-token by default

Must not:
- skip gates because artifacts are smaller
- grow into an undifferentiated full-process clone

### `design-spec`
Role: full-lane design gate

Must:
- define the intended change before broad implementation
- establish acceptance and constraints

Must not:
- collapse directly into broad coding without a design-level decision

### `task-planning`
Role: convert an approved spec into small executable tasks

Must:
- produce bounded work units
- surface review and verification hooks

Must not:
- become a second design document
- leave implementation scope unbounded

### `dual-review`
Role: task-level review gate

Must:
- verify each bounded unit against its acceptance goal
- fail explicitly when not ready

Must not:
- become optional for non-trivial work
- be replaced by confidence language alone

### `final-verification`
Role: completion gate

Must:
- map accepted scope to evidence
- report skipped/unavailable checks honestly
- establish the final verdict

Must not:
- be skipped when claiming overall completion
- hide residual risk or missing evidence

## Operating Rules

1. Publicly teach the pack as:
- one default controller
- two routers
- three lanes
- two gates

2. Historical names may appear in migration docs, but they must be described as historical only.

3. Reference/orientation surfaces must not be documented as co-equal runtime peers.

4. Shared runtime policy should live in the current operator/shared canon, not be duplicated across migration documents.

5. Low-token behavior is a default runtime policy, not a separate workflow.

## Migration Messaging

Preferred wording:
- “`claw-inspired-operator` is the only default runtime controller.”
- “Historical names are retained only for migration/reference context.”
- “`workflow-shared-references` is reference-only.”
- “Broad execution returns to `claw-inspired-operator`.”

Avoid wording like:
- “multiple top-level entries”
- “wrapper/operator alias still active”
- “reference file as runtime controller”

## One-Line Summary

The v2 refactor converges on one live execution controller and keeps old names only as historical migration context, while preserving a lower-token, easier-to-teach runtime model.
