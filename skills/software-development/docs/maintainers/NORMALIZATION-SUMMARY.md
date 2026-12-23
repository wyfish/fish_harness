# Workflow Pack Normalization Summary

Updated: 2026-04-20
Audience: maintainers of `software-development`
Canonical companion: `../../NORMALIZATION-REPORT.md`

## What this is

This is the short maintainer summary for the normalized workflow pack.
Use it as the quick-reference version.

Status: maintainer-only summary. Do not use it to justify expanding routine runtime loading.

For the fuller ownership model and future-edit rules, read:
- `../../NORMALIZATION-REPORT.md`

## Public Runtime Mental Model

Always teach and document the pack with this public runtime model first:

- 1 default entry:
  - `claw-inspired-operator`
- 2 routers:
  - `engineering-fast-slow-router`
  - `engineering-workflow-router`
- 3 lanes:
  - `fast-path-execution`
  - `lean-disciplined-execution`
  - full lane = `design-spec` -> `task-planning` -> implementation
- 2 gates:
  - `dual-review`
  - `final-verification`

Reference-only support surfaces may still exist, but they are not part of the runtime mental model.

## Maintainer Layering

Use this layering when editing the pack:

### Runtime core
- `claw-inspired-operator`
- `engineering-fast-slow-router`
- `engineering-workflow-router`
- `fast-path-execution`
- `lean-disciplined-execution`
- full lane internals: `design-spec`, `task-planning`, implementation
- `dual-review`
- `final-verification`

### Reference-only surfaces
- `default-engineering-entry` -> removed historical redirector/wrapper surface
- `workflow-shared-references` -> reference-only

These must stay thin and must not reappear as runtime peers of `claw-inspired-operator`.

### Shared canon owners
- `../../workflow-shared-references/references/pack-field-canon.md`
- `../../workflow-shared-references/references/shared-status-templates.md`
- `../../workflow-shared-references/references/shared-outcome-schema.md`

### Auxiliary aligned skills
- `test-driven-development`
- `subagent-driven-development`
- `low-token-execution-mode`
- `requesting-code-review`
- `systematic-debugging`

These support the runtime core but are not part of the public 1+2+3+2 model, and they should stay off the routine runtime path unless explicitly needed.

## Editing Rules

1. Preserve the public runtime model.
2. Do not let reference-only files become shadow runtime entries or shadow controllers.
3. Use `pack-field-canon.md` for shared fields and persistence rules.
4. Use `shared-status-templates.md` for reusable status wording.
5. Use `shared-outcome-schema.md` for shared outcome/verdict base structure.
6. Add only local deltas in route/gate skills.
7. Keep specialized packets/checklists local unless multiple skills truly share the same contract.

## Review Checklist For Maintainers

Before accepting a new or edited file, ask:
- Does it preserve the public 1+2+3+2 runtime model?
- Does it accidentally present a reference-only file as a runtime peer?
- Does it duplicate shared field vocabulary?
- Does it paste generic status wording that should reference the shared status templates?
- Does it define a second base outcome schema?
- Does it publish a competing persistence rule set?
- Is the local template truly specialized and therefore fine to remain local?

## One-Line Maintainer Heuristic

Publicly simplify first; internally normalize second.
