# Pack Health Checklist

Actionable checklist for auditing a software-development skill pack. Run after
structural changes (merge, delete, rename, add) or as a quarterly health scan.

## Phase 1: Structural Surface Scan (~5 min)

- [ ] Count skills (`find . -name SKILL.md | wc -l`); note unexpected delta from last audit
- [ ] Check version consistency — target ≤3 active version groups; all core at same version
- [ ] Check for stale `related_skills` references (refs to deleted skills)
- [ ] Scan for hardcoded paths (`/Users/<name>/`, `/home/<name>/`) in SKILL.md files
- [ ] Verify shared reference index: on-disk files match `workflow-shared-references/SKILL.md` listing
- [ ] Check orphan files in pack root (non-SKILL.md `.md` files not in `docs/` or `references/`)

## Phase 2: Mandatory Section Audit (~10 min)

- [ ] Every pack skill has: `## Role`, `## Enter When`, `## Pitfalls` (numbered), `## Do Not` (bulleted)
- [ ] Every pack skill has `## Canon Source` (or is an exempt entry/meta skill: software-dev, software-development, hermes-agent-skill-authoring, profile-skill-sync, workflow-shared-references)
- [ ] No empty mandatory sections (<20 chars of content after the heading)
- [ ] No section title drift: "When to Use", "Guardrails", "Common Pitfalls" → standardize to "## Enter When", "## Do Not", "## Pitfalls"

## Phase 3: Operator Dispatch Integrity (~5 min)

- [ ] Every lane/gate/infra skill appears in operator's `Skill Dispatch Reference` table
- [ ] No duplicate rows in the dispatch table (same intent + same skill ref appearing twice)
- [ ] Operator's `related_skills` covers all dispatchable skills
- [ ] Islands check: skills that appear in neither operator `related_skills` nor any peer's `related_skills`
- [ ] Unreachable check: skills not reachable through operator → peer → sub-peer traversal
- [ ] Exempt entry/meta skills (software-dev, software-development, workflow-shared-references, hermes-agent-skill-authoring, profile-skill-sync) flagged but not treated as failures

## Phase 4: Reference & Template Integrity (~5 min)

- [ ] Every Canon Source `references/X.md` path resolves to an actual file (either in skill's own directory or in `workflow-shared-references/references/`)
- [ ] Every `templates/X.md` and `scripts/X.sh` referenced in skill body exists on disk
- [ ] No poisoned/corrupted files: size <120 bytes and contains "File unchanged since last read"
- [ ] No malformed Markdown tables (empty cells, broken pipe alignment)

## Phase 5: Logical Flow Gaps (~10 min)

- [ ] TDD required for fix steps in `systematic-debugging` (debugging should not skip RED/GREEN/REFACTOR)
- [ ] Exploratory → Lean handoff protocol exists (spike results feed into lean spec creation)
- [ ] Fast → Lean/Fast → Full upgrade protocol exists (fast evidence handed off, not discarded)
- [ ] No deleted skills still referenced in skill lists (check `profile-skill-sync` and any generated scripts)
- [ ] Cross-cutting concerns triggered at correct boundaries (security at merge, migration at schema changes, etc.)
- [ ] Entry skills (`software-dev`, `software-development`) have `## Do Not` section

## Phase 6: Content Quality Spot Checks (~5 min)

- [ ] Skills at extremes: <2KB (too thin, likely a stub) or >15KB (too large, should split into references/)
- [ ] Pitfalls are concrete and numbered (not generic "be careful" prose)
- [ ] Do Not items are short, imperative, one per line
- [ ] No duplicated content between a lane skill and its superseded predecessor (check that deleted skills' content was fully absorbed, not left as orphan snippets)

## Canonical Command

```bash
./scripts/run-pack-audit.sh
```

This runs each pack-local control once: structural/hardening, gate/enforcement integrity, reference self-test/full check, template consistency, and pytest. Exit code 0 means those local controls are clean; root/external documentation still requires its separate surface sweep.

## Common Fix Patterns

| Finding | Fix |
|---------|-----|
| Version drift | Batch `patch` all skills to target version |
| Missing `## Do Not` | Add 3-5 short imperative bullets |
| Hardcoded path | Replace with `~/` prefix or `<repo-root>/` placeholder |
| Stale `related_skills` | Remove deleted skill ref; `skill_manage delete` with `absorbed_into=` preserves lineage |
| Island skill | Add to operator dispatch table OR add to exempt list if entry/meta |
| Duplicate dispatch row | Remove one; prefer the row with better trigger description |