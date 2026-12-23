# Software-Development Workflow Pack V1 Release Notes

## Status

V1 is ready for use.

This release marks the first stable controller-first version of the software-development workflow pack. The pack is now considered v1-ready after static structure review, adversarial workflow testing, realistic multi-turn task simulation, and controller-behavior drill testing.

## What V1 Delivers

V1 provides a disciplined software-development workflow pack for Hermes with these stable properties:

- one default execution controller: `claw-inspired-operator`
- explicit route selection across `fast`, `exploratory`, `investigation`, `lean`, `full`, `hotfix`, `ai_release`, and `audit`
- readiness-first execution before meaningful routing, review, recovery, or completion claims
- design-before-code protection for non-trivial work
- small-task execution with explicit acceptance and task state
- mandatory review and explicit final verification for `fast`, `lean`, and `full` completion claims
- exploratory closeout that does not pretend implementation is complete
- controller-visible resume state that avoids transcript archaeology
- low-token status/output discipline using compact shared blocks
- explicit stale authority, stale review, stale packet basis, supersession, remap, and evidence-conflict handling
- evidence-backed completion judgments, including non-code evidence gating

## Stable Runtime Model

Public runtime model for V1:

- 1 default entry:
  - `claw-inspired-operator`
- 2 routers:
  - `engineering-fast-slow-router`
  - `engineering-workflow-router`
- 3 execution lanes plus exploratory lane:
  - `fast-path-execution`
  - `exploratory-spike-execution`
  - `lean-disciplined-execution`
  - full gated path via `design-spec` -> `task-planning` -> implementation
- 2 pack-level gates:
  - `dual-review`
  - `final-verification`

## Validation Summary

V1 readiness is supported by three validation layers plus final edge repair:

1. Static and structural review
- checked route/gate boundaries
- checked shared canon and status consistency
- checked low-token output model consistency

2. Adversarial scenario testing
- stressed route truth under user pressure
- stressed gate preservation under stale packets, stale review, and superseded authority
- stressed low-token recoverability under resume conflict and conflicting evidence

3. Real-task simulation and agent-behavior drills
- simulated multi-turn engineering tasks with requirement changes and execution pressure
- simulated controller outputs turn by turn
- verified that lawful minimal outputs still preserved route, gate, lineage, and verification truth

Final edge repair completed before V1:
- exploratory reroute-ready hold semantics were made explicit so an answered exploratory question is not falsely kept open
- compact resume-conflict output now explicitly supports `approval_state`, including stale-approval truth in low-token resume scenarios

## Key V1 Guarantees

V1 is intended to preserve these guarantees during normal use:

- new work routes through workflow-intensity classification before execution
- resumed work routes to the earliest unresolved lawful gate
- small or direct execution paths do not erase review or verification obligations
- post-review edits do not inherit stale PASS verdicts without freshness repair
- completion is blocked when acceptance-to-evidence mapping is incomplete or ambiguous
- missing non-code evidence can block completion just as missing code evidence can
- compact output is preferred, but compactness never overrides route truth, gate truth, lineage truth, or resume truth

## Important V1 Boundary

V1 is stable, but intentionally conservative.

This pack is designed for disciplined engineering execution, not for bypassing workflow gates in the name of speed. Fast execution remains tightly bounded. Lean execution remains review- and verification-aware. Full execution remains design- and planning-gated. Exploratory work closes with exploratory truth, not with implementation claims.

## Recommended Freeze Scope

Core V1 freeze should prioritize these files:

### Core controller and route/gate skills
- `claw-inspired-operator/SKILL.md`
- `engineering-fast-slow-router/SKILL.md`
- `engineering-workflow-router/SKILL.md`
- `fast-path-execution/SKILL.md`
- `exploratory-spike-execution/SKILL.md`
- `lean-disciplined-execution/SKILL.md`
- `design-spec/SKILL.md`
- `task-planning/SKILL.md`
- `dual-review/SKILL.md`
- `final-verification/SKILL.md`

### Shared canon and status references
- `workflow-shared-references/references/pack-field-canon.md`
- `workflow-shared-references/references/shared-status-templates.md`
- `workflow-shared-references/references/shared-outcome-schema.md`
- `workflow-shared-references/references/shared-dispatch-readiness.md`
- `workflow-shared-references/references/shared-fault-taxonomy.md`
- `workflow-shared-references/references/shared-workflow-guardrails.md`

## Known Non-Blocking Follow-Ups

These are optional v1.x improvements, not V1 blockers:

- make mid-task acceptance override language even more explicit in canon
- make full-route user scope override over prior approved design scope even more explicit in canon
- continue dogfooding for field-name drift or overly compressed resume reporting

## Post-Release Recommendation

After V1 freeze, prefer a short dogfooding observation period instead of more structural redesign.

Watch for:
- stale authority being under-reported
- review freshness being compressed too aggressively
- completion being claimed before evidence is fully mapped
- low-token outputs dropping resume-critical truth

If issues appear, patch the narrowest canon or template needed rather than reopening the whole workflow model.

## Short Version

V1 is ready.

The pack now behaves like a disciplined, low-token, controller-first software-development workflow for Hermes:
- route first
- gate honestly
- review explicitly
- verify before completion
- preserve resume truth
- stay compact without becoming vague
