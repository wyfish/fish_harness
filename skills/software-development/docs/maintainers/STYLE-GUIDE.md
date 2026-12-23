# Software-Development Skill Pack Style Guide

This guide documents the local style conventions used by the software-development skill pack.

## Required SKILL.md Shape

- Frontmatter starts at byte 0 with `---`.
- Include `name`, `description`, `version`, `author`, `license`, and `metadata.hermes`.
- Pack skills should use these standard sections when applicable: `## Role`, `## Canon Source`, `## Enter When`, `## Pitfalls`, `## Do Not`.
- Use `workflow-shared-references/SKILL.md` as the index for shared canon instead of duplicating field definitions.

## Section Titles

Prefer exact pack titles so models and audit scripts can scan reliably:

- `## Role`, not `## Purpose`
- `## Enter When`, not `## Use When`, `## Entry Conditions`, or `## Activation Rule`
- `## Do Not`, not `## Guardrails`
- `## Pitfalls`, not ad hoc variants

## Commercial Hardening

Before claiming commercial readiness, run the acceptance-suite structural audit plus the supplemental hardening checks. Check for empty mandatory sections, malformed Markdown tables, missing promised support files, poisoned 156-byte stubs, stale related skills, and operator/bootstrap drift.
