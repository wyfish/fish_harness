# Structural Audit Script

Reusable Python script for auditing a skill pack's structural integrity. Run this after any pack restructuring to verify version consistency, reference validity, section completeness, and file sizes.

## Usage

```bash
# From hermes terminal or execute_code
python3 -c "
$(cat structural-audit.py)
"
```

## Script

```python
import re, yaml
from pathlib import Path
from collections import Counter

SKILLS_DIR = Path.home() / '.hermes' / 'skills' / 'software-development'

skills = {}
for skill_dir in sorted(SKILLS_DIR.iterdir()):
    if not skill_dir.is_dir() or skill_dir.name.startswith('.'):
        continue
    md = skill_dir / 'SKILL.md'
    if not md.exists():
        continue
    content = md.read_text()
    m = re.search(r'\n---\s*\n', content[3:])
    fm = yaml.safe_load(content[3:m.start()+3]) if m else {}
    meta = fm.get('metadata', {}).get('hermes', {})
    body = content[m.end():] if m else content
    
    skills[skill_dir.name] = {
        'version': str(fm.get('version', '?')),
        'related': meta.get('related_skills', []),
        'size': len(content),
        'has_enter': any(x in body for x in ['Enter When', 'Use When', 'Entry Conditions', 'Activation Rule']),
        'has_pitfalls': 'Pitfalls' in body or 'Common Pitfalls' in body,
        'has_donot': 'Do Not' in body,
        'has_canon': 'Canon Source' in body or 'canon source' in body.lower(),
    }

total = len(skills)

# 1. Version
vc = Counter(s['version'] for s in skills.values())
print(f"1. VERSION SPREAD: {len(vc)} unique (target ≤ 3)")
for v, c in sorted(vc.items()):
    print(f"   {v}: {c}")

# 2. Pitfalls
missing = sum(1 for s in skills.values() if not s['has_pitfalls'])
print(f"\n2. MISSING PITFALLS: {missing}/{total} (target 0)")
if missing:
    for n in sorted([n for n,s in skills.items() if not s['has_pitfalls']]):
        print(f"   - {n}")

# 3. Reference islands
ref_counts = {}
for name, s in skills.items():
    for ref in s['related']:
        ref_counts[ref] = ref_counts.get(ref, 0) + 1
unref = set(skills.keys()) - set(ref_counts.keys())
print(f"\n3. UNREFERENCED: {len(unref)}/{total}")
for n in sorted(unref):
    print(f"   - {n}")

# 4. No outbound refs
no_refs = [n for n, s in skills.items() if not s['related']]
print(f"\n4. ZERO OUTBOUND REFS: {len(no_refs)}/{total}")
for n in sorted(no_refs):
    print(f"   - {n}")

# 5. Structure
for label, key in [('Missing Enter When', 'has_enter'), ('Missing Pitfalls', 'has_pitfalls'), 
                    ('Missing Do Not', 'has_donot'), ('Missing Canon', 'has_canon')]:
    missing = sum(1 for s in skills.values() if not s[key])
    print(f"\n5. {label}: {missing}/{total}")

# 6. Size
sizes = [s['size'] for s in skills.values()]
print(f"\n6. SIZE: min={min(sizes)}B, max={max(sizes)}B, avg={sum(sizes)//total}B, median={sorted(sizes)[total//2]}B")
tiny = [(n, s['size']) for n, s in skills.items() if s['size'] < 3000]
if tiny:
    print(f"   Tiny (<3KB): {len(tiny)}")
    for n, sz in sorted(tiny, key=lambda x: x[1]):
        print(f"   {sz:>5d}B  {n}")

# 7. Stale references
stale = []
for name, s in skills.items():
    for ref in s['related']:
        if ref not in skills:
            stale.append(f"   {name} → {ref} (MISSING)")
if stale:
    print(f"\n7. STALE REFERENCES: {len(stale)}")
    for line in stale:
        print(line)
else:
    print(f"\n7. STALE REFERENCES: 0")

print(f"\n{'='*50}")
checks = [
    len(vc) <= 3,
    not any(not s['has_pitfalls'] for s in skills.values()),
    not stale,
]
print(f"PASS: {all(checks)} ({sum(checks)}/3 core checks)")
```

## Customization

Modify `SKILLS_DIR` to point to any skill pack directory. The script adapts automatically to different pack sizes.

## Island Analysis Supplement (run separately)

The core script above detects "unreferenced" skills (no inbound `related_skills`). But a skill can be reachable via the operator's **dispatch table** even with 0 inbound `related_skills`. Full island analysis requires checking both:

```python
import yaml, re
from pathlib import Path

SKILLS_DIR = Path.home() / '.hermes' / 'skills' / 'software-development'

# Load operator's dispatch table entries (extract skill names from markdown table)
op_content = (SKILLS_DIR / 'claw-inspired-operator' / 'SKILL.md').read_text()
dispatch_skills = set()
for line in op_content.split('\n'):
    if '`' in line and '|' in line:
        m = re.findall(r'`([a-z][a-z0-9_-]*?)`', line)
        for name in m:
            if name not in ('todo',):
                dispatch_skills.add(name)

# Load operator's related_skills
fm_match = re.match(r'^---\n(.*?)\n---', op_content, re.DOTALL)
op_fm = yaml.safe_load(fm_match.group(1)) if fm_match else {}
op_related = set(op_fm.get('metadata', {}).get('hermes', {}).get('related_skills', []))

# Find mismatches
print("=== ISLAND ANALYSIS ===")
for name in sorted(dispatch_skills):
    if name not in op_related:
        print(f"MISMATCH: '{name}' in operator dispatch table but NOT in operator related_skills")
for name in sorted(op_related):
    if name not in dispatch_skills:
        print(f"MISMATCH: '{name}' in operator related_skills but NOT in operator dispatch table")

# True islands: 0 inbound related_skills AND not in operator dispatch table AND not in operator related_skills
all_skills = {d.name for d in SKILLS_DIR.iterdir() if d.is_dir() and not d.name.startswith('.') and (d / 'SKILL.md').exists()}
inbound = set()
for d in SKILLS_DIR.iterdir():
    if not d.is_dir() or d.name.startswith('.'): continue
    md = d / 'SKILL.md'
    if not md.exists(): continue
    fm = re.match(r'^---\n(.*?)\n---', md.read_text(), re.DOTALL)
    fm_data = yaml.safe_load(fm.group(1)) if fm else {}
    for ref in fm_data.get('metadata', {}).get('hermes', {}).get('related_skills', []):
        inbound.add(ref)

true_islands = all_skills - inbound - op_related - dispatch_skills - {'claw-inspired-operator', 'workflow-shared-references'}
if true_islands:
    print(f"\nTRUE ISLANDS (unreachable): {len(true_islands)}")
    for name in sorted(true_islands):
        print(f"  - {name}")
else:
    print(f"\nTRUE ISLANDS: 0")
print(f"dispatch_skills: {len(dispatch_skills)}, op_related: {len(op_related)}, mismatches: {len(dispatch_skills ^ op_related)}")
```

## Known Limitations

- The "Enter When" detection uses substring matching — if a skill has the word "enter" elsewhere in the body, it may produce a false positive for `has_enter`.
- Version comparison uses string equality, not semver ordering. v1.9.0 and v1.10.0 will be treated as different versions (correctly) but the script won't know v1.10.0 > v1.9.0.
- Reference island detection in the core script counts `related_skills` references only, not inline references or dispatch table entries. Use the Island Analysis Supplement above for the full picture.
- The island supplement regex for dispatch table extraction (`r'`([a-z][a-z0-9_-]*?)`'`) assumes skill names are backtick-quoted in the markdown table. If the dispatch table format changes, update the regex.
- The island supplement exempts `workflow-shared-references` (auto-loaded by loader) and `claw-inspired-operator` (the controller itself) from true-island classification.