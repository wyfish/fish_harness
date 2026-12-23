# Skill Split vs Reference Layering — Governance Rule

## Purpose

The pack currently carries **four coexisting depth models** for language/domain
coverage, and new domains (Go, Rust, C#/.NET, data engineering, etc.) have no
decision rule to follow when they arrive:

| Model | Current example |
|-------|-----------------|
| N skills + 0 references | Java: `java-ecosystem` + 4 `spring-*` skills |
| 1 skill + N references | Python: `python-ecosystem` + 4 refs; Node: `node-backend` + 4 refs |
| 1 skill + 1 reference | Frontend: `frontend-standards` + `code-examples.md` |
| 1 skill + 0 references | Mobile: `mobile-development` (iOS/Android/Flutter/RN in one skill) |

All four are defensible individually; the gap is the **absence of a shared
criterion** for choosing among them. This reference is that criterion. It is a
governance rule, not an execution lane — apply it when *authoring or splitting*
a skill, never at runtime.

## The Rule

Split a new **independent skill** only when ALL of the following hold:

1. **Independent routing intent** — a user can name it distinctly in dispatch
   ("set up Spring Security", "write JWT auth") and the operator routes to it
   directly rather than always through a parent.
2. **Independent gate or lane semantics** — the content changes *how* work is
   gated or reviewed, not merely *what* the code looks like. Deeper library
   knowledge alone is not enough.
3. **Self-sustaining size** — enough material to stand as a ≥5KB SKILL.md with
   its own pitfalls and Do-Not list, without becoming a stub.
4. **Independent load** — it is loaded on its own after routing, not always
   bundled with a sibling.

Add an **on-demand reference** under an existing skill when:

1. **Same entry, more depth** — it deepens the parent skill's already-routed
   scope (e.g. "asyncio in depth" under `python-ecosystem`).
2. **On-demand, not every-load** — it is pulled only when the specific topic
   arises, so it must not bloat the parent SKILL.md's mandatory load.
3. **No gate/routing change** — it never alters lane entry/exit or review
   semantics.

## Applying the rule to the current inventory

- **Java (5 skills, 0 refs) — correct.** Spring core / security / data / cloud
  are four *independently routable, independently gated* concerns. They earn
  skill status on criteria 1+2+3+4.
- **Python & Node (1 skill + 4 refs) — correct.** pytest / typing / packaging /
  asyncio (and their Node analogues) are one routable entry with four
  on-demand depth directions. They earn reference status on criteria 1+2+3.
- **Frontend (1+1) — correct for now.** One entry; `code-examples.md` is the
  single on-demand depth surface. Split further only when a distinct routable
  concern (e.g. design-system governance, a11y gate) matures.
- **Mobile (1+0) — flagged, deferred.** iOS/Android/Flutter/React Native share
  one skill today. Split only when a *routable + gated* platform concern
  (e.g. app-store release gate) grows enough to stand alone.

## When a new language arrives (Go / Rust / C#/.NET / …)

1. Author ONE skill for the ecosystem (e.g. `go-ecosystem`), same shape as
   `python-ecosystem` / `node-backend`.
2. Grow references (testing / typing / packaging / async / build) as real
   usage demands — do NOT pre-create them.
3. Split a sub-skill only when a concern clears the four split criteria above
   (the historical precedent: `java-ecosystem` → `spring-*` in 3.5.0).

## Enforcement

- `check_references.py` verifies every declared reference exists; it does NOT
  enforce this rule. This rule is a *human/agent authoring gate*.
- A structural audit reviewer may flag a skill as over-split (criteria 1-4 not
  met) or over-packed (a depth topic that should have been a reference) and
  request reclassification. Over-split and over-packed both count as
  maintainability defects, not runtime defects.
