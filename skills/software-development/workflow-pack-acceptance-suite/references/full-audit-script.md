## Full Audit Mode (runs all checks in one pass)

This supersedes the separate island supplement. Run this after any pack structural change. It checks: version consistency, duplicates, stale references, canon source presence, shared reference file integrity, and full island analysis (both related_skills AND operator dispatch table).

```python
import yaml, re
from pathlib import Path
from collections import defaultdict, Counter

SKILLS_DIR = Path.home() / ".hermes" / "skills" / "software-development"

# --- Load all skills ---
skills = {}
for skill_dir in sorted(SKILLS_DIR.iterdir()):
    if not skill_dir.is_dir() or skill_dir.name.startswith('.'):
        continue
    md = skill_dir / "SKILL.md"
    if not md.exists():
        continue
    content = md.read_text()
    fm_match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    fm = yaml.safe_load(fm_match.group(1)) if fm_match else {}
    meta = fm.get('metadata', {}).get('hermes', {})
    skills[skill_dir.name] = {
        'path': str(md), 'size': len(content),
        'version': fm.get('version', 'missing'),
        'name': fm.get('name', 'missing'),
        'related_skills': meta.get('related_skills', []),
        'has_canon_source': '## Canon Source' in content,
    }

all_names = set(skills.keys())
total = len(skills)

# 1. VERSION CONSISTENCY
versions = defaultdict(list)
for n, s in skills.items():
    versions[s['version']].append(n)
print(f"1. VERSION GROUPS: {len(versions)} (target <= 3)")
for v in sorted(versions.keys()):
    count = len(versions[v])
    names = versions[v] if count <= 6 else versions[v][:5] + ['...']
    print(f"   {v}: {count} skills {names}")

# 2. DUPLICATES
name_counts = Counter(n.lower() for n in all_names)
dupes = {k: v for k, v in name_counts.items() if v > 1}
print(f"2. DUPLICATE NAMES: {len(dupes)}")
if dupes:
    for k, v in dupes.items():
        print(f"   '{k}' appears {v} times")

# 3. SIZE STATS
sizes = [s['size'] for s in skills.values()]
tiny = [(n, s['size']) for n, s in skills.items() if s['size'] < 2000]
huge = [(n, s['size']) for n, s in skills.items() if s['size'] > 15000]
print(f"3. SIZE: avg={sum(sizes)//total}B, min={min(sizes)}B, max={max(sizes)}B")
print(f"   Tiny (<2KB): {len(tiny)} {tiny if tiny else ''}")
print(f"   Huge (>15KB): {len(huge)} {huge if huge else ''}")

# 4. STALE REFERENCES
stale = 0
for n, s in skills.items():
    for ref in s['related_skills']:
        if ref not in all_names:
            print(f"4. STALE: {n} -> {ref} (MISSING)")
            stale += 1
if stale == 0:
    print(f"4. STALE REFERENCES: 0")

# 5. CANON SOURCE
missing_canon = [n for n, s in skills.items() if not s['has_canon_source']]
print(f"5. MISSING CANON SOURCE: {len(missing_canon)}")
for n in sorted(missing_canon):
    print(f"   {n}")

# 6. SHARED REFERENCE INTEGRITY
ref_dir = SKILLS_DIR / "workflow-shared-references" / "references"
if ref_dir.exists():
    on_disk = set(f.name for f in ref_dir.iterdir() if f.is_file())
    ref_content = (SKILLS_DIR / "workflow-shared-references" / "SKILL.md").read_text()
    # Extract filenames from index table (backtick-wrapped .md names)
    indexed = set(re.findall(r'`([a-z][a-z0-9_\-]*\.md)`', ref_content))
    missing_from_idx = on_disk - indexed
    missing_from_disk = indexed - on_disk
    print(f"6. SHARED REFS: {len(on_disk)} on disk, {len(indexed)} indexed")
    if missing_from_idx:
        print(f"   On disk but NOT indexed: {sorted(missing_from_idx)}")
    if missing_from_disk:
        print(f"   Indexed but MISSING from disk: {sorted(missing_from_disk)}")
    if not missing_from_idx and not missing_from_disk:
        print("   All files match ✓")

# 7. FULL ISLAND ANALYSIS (related_skills + operator dispatch table)
# Operator related_skills
op_content = (SKILLS_DIR / 'claw-inspired-operator' / 'SKILL.md').read_text()
op_fm_match = re.match(r'^---\n(.*?)\n---', op_content, re.DOTALL)
op_fm = yaml.safe_load(op_fm_match.group(1)) if op_fm_match else {}
op_related = set(op_fm.get('metadata', {}).get('hermes', {}).get('related_skills', []))

# Operator dispatch table entries
dispatch_skills = set()
for line in op_content.split('\n'):
    if '`' in line and '|' in line:
        found = re.findall(r'`([a-z][a-z0-9_-]*?)`', line)
        dispatch_skills.update(n for n in found if n not in ('todo',))

# Inbound references
inbound = set()
for n, s in skills.items():
    inbound.update(s['related_skills'])

# True islands: 0 inbound, not in operator related_skills, not dispatch, not operator itself
exempt = {'claw-inspired-operator', 'workflow-shared-references'}
islands = all_names - inbound - op_related - dispatch_skills - exempt
print(f"\n7. FULL ISLAND ANALYSIS")
print(f"   operator related_skills: {len(op_related)} skills")
print(f"   operator dispatch table: {len(dispatch_skills)} entries")
print(f"   dispatch-table-only (in dispatch, not related): {sorted(dispatch_skills - op_related)}")
print(f"   TRUE ISLANDS (unreachable): {len(islands)}")
for i in sorted(islands):
    print(f"     {i}")

# VERDICT
print(f"\n{'='*50}")
checks = [
    len(versions) <= 3,
    len(dupes) == 0,
    stale == 0,
    len(islands) == 0,
]
print(f"VERDICT: {'PASS' if all(checks) else 'FAIL'} ({sum(checks)}/{len(checks)} core checks)")
failures = []
if len(versions) > 3: failures.append(f"version groups ({len(versions)} > 3)")
if len(dupes) > 0: failures.append(f"duplicates ({len(dupes)})")
if stale > 0: failures.append(f"stale refs ({stale})")
if len(islands) > 0: failures.append(f"islands ({len(islands)})")
for f in failures:
    print(f"  FAIL: {f}")
```