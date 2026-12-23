---
name: domain-modeling
description: "Business rules, domain boundaries, user stories, acceptance."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [domain, product, requirements, user-stories, business-rules, modeling]
    related_skills: [design-spec, task-planning, api-design-standards, database-migration, event-driven-systems]
---

# Domain Modeling

## Role

Turn business intent into explicit domain boundaries, rules, scenarios, terminology, and acceptance criteria. This skill supports design authority; it does not replace the execution controller.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Clarifying product requirements, user stories, business rules, or domain language
- Modeling bounded contexts, workflows, aggregates, state transitions, or invariants
- Designing acceptance criteria before implementation

## Route Guidance

- Primary uncertainty is product/domain discovery → `exploratory`.
- Stable bounded change → `lean` with a spec stub.
- Cross-context, architecture, migration, or contested rules → `full` / `design-spec`.
- Persistence or event boundaries → add `database-migration` or `event-driven-systems`.

## Minimum Model

Capture actors, terms, boundaries, invariants, state transitions, commands/events, failure cases, non-goals, and concrete acceptance scenarios. Separate business rules from implementation choices. Bind each business AC to the original request/issue/explicit confirmation; label derived interpretation and assumptions separately.

For a change to state, permissions, persistence, or retry behavior, identify the affected invariant across component boundaries and select one counterexample most likely to falsify correctness (invalid transition, unauthorized actor, partial save, or repeated side effect). Execute it or cite an existing executed test with applicable command/result/revision; do not add a whole catalogue when one decisive case suffices. If none applies, state the reason.

A critical journey names its whole-journey AC and one accountable owner even when implementation is split. Its success is a read-back business terminal state, not merely a success response. For user-facing work, record a few task scenarios: user starting state, how the user recognizes success, and how an error is surfaced and the user can recover/continue. Screenshots and traces support those observations; they do not replace task completion.

## Verification Checklist

- [ ] Glossary terms have one canonical meaning
- [ ] Invariants and invalid transitions are explicit
- [ ] Happy path, failure, authorization, and idempotency scenarios exist
- [ ] Context boundaries and ownership are clear
- [ ] Acceptance criteria are observable and testable
- [ ] Non-goals and unresolved decisions are recorded

## Pitfalls

- Do not turn unresolved business language into implicit implementation behavior.
- Invariants need invalid and failure scenarios, not only the happy path.
- Contested boundaries require `design-spec` approval before implementation.

## Do Not

- turn a domain model into premature class/table design
- hide ambiguous business rules in implementation tasks
- approve unverifiable requirements such as “easy” or “fast” without measures
- bypass design approval when boundaries or invariants are contested
