# Hardcoded-Path Audit Pattern

Pack-level check for user-specific paths leaked into general-purpose skills. This pattern appears frequently in mature packs that were developed by a single person before being shared.

## Check

```bash
# In the pack root:
grep -rn '/Users/\|/home/[a-z]' --include='*.md' skills/ | grep -v 'docs/maintainers/' | grep -v 'docs/release/'
```

## Why It Matters

Hardcoded paths like `/Users/alice/`, `/home/bb/`, or `~/ai_tools/` make skills non-portable. When another user loads the skill:
- Commands referencing `~/ai/create-hermes-project/` fail because that path doesn't exist.
- Skills that say "run this at `/Users/alice/..." cause confusion ("who is alice?").
- The pack silently degrades for every user except the original author.

## Common Attack Vectors

| Pattern | Example | Fix |
|---------|---------|-----|
| Hardcoded home dir | `~/ai/script.sh` | `~/ai/create-hermes-project/script.sh` or discover from `$HOME` |
| Hardcoded repo path | `/home/bb/hermes-agent/skills/` | `<hermes-repo>/skills/` |
| Hardcoded pack path | `~/.hermes/skills/` | `~/.hermes/skills/` |
| Hardcoded profile name | `proj-ysj-projects` | `YOUR_PROFILE_NAME` |
| Developer-specific env | `/Users/alice/Workspace/` | dynamic discovery |

## Severity Classification

- **P0**: Hardcoded paths in SKILL.md body (loaded into every session context) — fix immediately.
- **P1**: Hardcoded paths in `references/` or `templates/` (loaded when skill is activated) — fix before sharing.
- **P2**: Hardcoded paths in `docs/maintainers/` or `docs/release/` (historical records) — note for cleanup, not blocking.

## Two-Pass Audit Method

**Pass 1**: Scan only SKILL.md files for P0 issues. Fix them all before proceeding.
**Pass 2**: Scan references/, templates/, and other support files for P1 issues. Fix those relevant to active skills.
**Pass 3 (optional)**: Note P2 issues in docs/ but don't block release on them.

## After Fixing

Re-run the grep command to confirm zero hits in the target scope. Then run the pack audit to verify no cross-reference breakage from path changes.