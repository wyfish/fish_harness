# Stale Reference Detection Pattern

Used in pack audits to find and classify version references that drifted from
the current pack version. This reference captures the detection methodology and
decision rules proven in the v3.1.0 audit cycle.

## Detection

### Step 1: Scan all files for version patterns

```python
import os, re

BASE = "~/.hermes/skills/software-development"

for root, dirs, files in os.walk(os.path.expanduser(BASE)):
    dirs[:] = [d for d in dirs if d not in ('__pycache__', '.git', '.hermes')]
    for fn in files:
        if not fn.endswith(('.md', '.yaml', '.yml', '.py', '.sh')):
            continue
        path = os.path.join(root, fn)
        with open(path) as f:
            content = f.read()
        
        # Find hardcoded vX.Y.Z strings
        for m in re.finditer(r'[^a-z]v(\d+\.\d+\.\d+)', content):
            v = m.group(1)
            rel = os.path.relpath(path, os.path.expanduser(BASE))
            ctx = content[max(0,m.start()-40):m.end()+40]
            # Apply classification rules below
```

### Step 2: Classify each hit

| Category | Pattern | Decision | Examples |
|----------|---------|----------|----------|
| **CHANGELOG entry** | File is `CHANGELOG.md` | KEEP | All versions in changelog are historical |
| **Historical release doc** | Path contains `docs/release/` | KEEP | V2.4.0-MIGRATION-NOTES.md |
| **Historical audit doc** | Path contains `docs/maintainers/` | KEEP | PACK-ACCEPTANCE-RUN-2026-05-14 |
| **Audit reference** | Path contains `last-known-acceptance`, `score-improvement`, `audit-pitfalls`, `version-bump`, `multi-agent-capability-audit`, `pack-audit-methodology`, `structural-audit-script` | KEEP | These document past audit runs |
| **Test case doc** | Path contains `complex-acceptance-cases`, `gate-discipline-verification` | KEEP | Test scenarios reference historical versions |
| **External doc sync** | Path contains `external-doc-sync-checklist` | KEEP | Reference values for sync checker |
| **User input example** | Context contains "Release vX.Y.Z" in a list of user commands | KEEP | Entry point example text |
| **Semver example** | In a skill about releases/versioning, used as teaching example | KEEP | `release-management/SKILL.md` showing semver |
| **Tool/dependency version** | In a skill about CI/security, referencing external tool version | KEEP | `ci-cd-integration` referencing Node version |
| **Historical fix reference** | "Fix (vX.Y.Z+)" describing when a fix was introduced | KEEP | profile-skill-sync auto-touch reference |
| **Feature intro tag** | "*(vX.Y.Z 新增)*" or "*(vX.Y.Z 重大增强)*" | KEEP | Training doc feature history |
| **Section header** | "### vX.Y.Z 更新" or "**vX.Y.Z 三大系统**" | KEEP | Historical release notes section |
| **Active version reference** | In SKILL.md body, referencing outdated pack version as current | FIX | "v2.2.0+" prerequisite in autonomous-multi-agent |
| **Active prose stale** | In README, training doc, workflow doc claiming current version | FIX | "v3.0.0，39 skills" in conclusion |
| **Metrics stale** | "39 skills" when pack has 38, "23 scripts" when pack has 25 | FIX | Counts must match current pack state |

### Step 3: Decision tree

```
Is the file CHANGELOG.md or in docs/release/ or docs/maintainers/?
  → YES: KEEP (historical record)
  → NO: continue

Is the reference inside an audit/test methodology document?
  → YES: KEEP (documents past state)
  → NO: continue

Is the reference an example user input, semver teaching example,
       or external tool version reference?
  → YES: KEEP (example data, not pack version)
  → NO: continue

Is the reference a historical fix marker or feature intro tag?
  → YES: KEEP (documents when something was added/fixed)
  → NO: FIX (stale active reference)
```

## Common Fixes

### SKILL.md prerequisite versions
```python
# Before: "create-hermes-project.sh (v2.2.0+)"
# After:  "create-hermes-project.sh (v3.1.0+)"
```

### Upgrade examples in prose
```python
# Before: "pack has been upgraded (e.g. v2.5.1 → v2.6.0)"
# After:  "pack has been upgraded (e.g. v2.9.0 → v3.1.0)"
```

### Count metrics
```python
# Before: "39 skills 统一版本"
# After:  "38 skills 统一版本"

# Before: "23 个可执行脚本"
# After:  "25 个可执行脚本"

# Before: "39 模板"
# After:  "44 模板"
```

### Score in conclusion
```python
# Before: "综合评分：96.4/100"
# After:  "综合评分：97.2/100"
```

## Pitfalls

1. **Over-fixing historical docs.** Release notes, migration guides, and audit run reports MUST stay at their original versions. They document what happened at that point in time. Updating them to the current version destroys the historical record.

2. **Fixing example data.** User input examples ("Release v2.1.0"), semver demonstrations, and external tool versions are NOT pack version references. They serve a teaching purpose at their stated version.

3. **Missing the `sync-external-docs.py` gap.** The sync script only updates metric lines (skill count, template count, script count) — it does NOT update prose version numbers or scores. External docs must be manually reviewed and updated after every version bump.

4. **Forgetting external docs.** After bumping pack versions, four external docs MUST be checked
   (the two old filenames this entry used to name are themselves dangling references now):
   - `ai_tools/software-development-quickstart.md`
   - `ai_tools/software-development-quickstart.zh-CN.md`
   - `ai_tools/software-development-training-manual.md`
   - `ai_tools/software-development-training-manual.zh-CN.md`

## Version Bump Procedure

When bumping the pack version (e.g., 3.0.0 → 3.1.0):

1. **Bulk update all current SKILL.md frontmatter**, deriving the inventory from the live filesystem and including the root entry point
   ```python
   for sp in all_skill_paths:
       fm = extract_frontmatter(sp)
       fm['version'] = '3.1.0'
       write_frontmatter(sp, fm)
   ```

2. **Update README.md and README.zh-CN.md** — all version references in skill tables

3. **Update CHANGELOG.md** — add new version entry

4. **Update external docs** — version numbers, scores, counts, feature descriptions

5. **Run checkers** — verify 0 Broken, 0 Mismatches

6. **Run sync script** — `python3 scripts/sync-external-docs.py --apply`

7. **Manual verify** — grep for old version in active skills (exclude CHANGELOG and docs/)
