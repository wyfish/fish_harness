# Version Unification Checklist

When a pack audit finds skills at an older version (e.g., v1.0.0 while the pack is
at v3.1.0), follow this checklist to bring them up. Missing any step causes the
next audit to fail on that step — run the full sequence and re-audit.

## Step 1: Bump version in SKILL.md frontmatter

```
version: 1.0.0  →  version: 3.1.0
```

## Step 2: Fix stale related_skills

The audit flags any `related_skills` entry that doesn't match a known pack skill.
Common stale references and their replacements:

| Stale | Replacement | Reason |
|-------|-------------|--------|
| `hermes-agent-skill-authoring` | (remove) | Global Hermes skill, not pack skill |
| `requesting-code-review` | `dual-review` | Renamed/consolidated |
| `plan` | `task-planning` | Renamed |

## Step 3: Add missing mandatory sections

The hardening audit checks for four required H2 sections. If absent:
- `## Role` — one-sentence summary of what the skill does
- `## Canon Source` — `All shared canon in \`workflow-shared-references/SKILL.md\`.`
- `## Enter When` — triggers/conditions for loading the skill
- `## Do Not` — anti-patterns (before `## Pitfalls`)

## Step 4: Fix title drift

The hardening audit compares H1 title words against the directory name.
If `## When to Use` exists but `## Enter When` is expected: rename the section
but preserve its content (trigger conditions belong under Enter When).

## Step 5: Update dispatch tables

### 5a: Entry SKILL.md dispatch table
`software-development/SKILL.md` — add the skill to the "Skill Dispatch Reference" table.

### 5b: Operator dispatch table
`claw-inspired-operator/references/dispatch-table.md` — add under the appropriate
category (Development Practices, Infrastructure, Pack Maintenance, etc.).

### 5c: Operator related_skills
`claw-inspired-operator/SKILL.md` frontmatter `related_skills` — add the skill name.

## Step 6: Update README files

Both `README.md` and `README.zh-CN.md` have skill inventory tables. Add the
skill under the appropriate category. If replacing a stale entry (e.g.,
`hermes-agent-skill-authoring`), remove the old one simultaneously to keep
counts consistent.

## Step 7: Update CHANGELOG (if needed)

If the pack version header is missing (e.g., content exists but no `## [3.1.0]`
line), add it at the top of the changelog content.

## Step 8: Update hardcoded counts

`workflow-shared-references/SKILL.md` Pitfall 4 mentions exact SKILL.md count
and shared-reference count. Update when skills are added or removed.

Formula: `find . -name "SKILL.md" | wc -l` → count = sub-skills + root entry.

## Step 9: Run sync-external-docs.py

```bash
cd ~/.hermes/skills/software-development
python3 scripts/sync-external-docs.py --apply
```

## Step 10: Re-run full audit

```bash
bash scripts/run-pack-audit.sh
```

Verify: 9/9 structural, 8/8 hardening, 0 broken refs, 0 template mismatches,
0 stale references.

## Common Failure Patterns

| Audit Failure | Likely Missed Step |
|---------------|--------------------|
| `stale_related` non-empty | Step 2 (fix stale references) |
| `missing_canon` non-empty | Step 3 (add Canon Source) |
| `missing_mandatory` non-empty | Step 3 (add Role/Enter When/Do Not) |
| `title_drift` non-empty | Step 4 (rename sections) |
| `dup_dispatch` non-empty | Steps 5a/5b (update both dispatch tables) |
| `islands` non-empty | Steps 5a/5b (skill unreferenced from operator) |
| CHANGELOG header mismatch | Step 7 |
| README missing the skill | Step 6 |
| Pitfall 4 count wrong | Step 8 |
