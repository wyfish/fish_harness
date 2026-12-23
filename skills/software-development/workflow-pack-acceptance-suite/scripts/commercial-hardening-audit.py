#!/usr/bin/env python3
"""Commercial hardening audit for the software-development workflow pack.

Checks both structural correctness and model-facing clarity after skill-pack edits.
Run from any directory; defaults to ~/.hermes/skills/software-development or pass
an explicit pack path as argv[1].
"""

import re
import sys
from collections import Counter, deque
from pathlib import Path

import yaml

if len(sys.argv) > 1 and sys.argv[1] in {"-h", "--help"}:
    print("usage: commercial-hardening-audit.py [PACK_ROOT]")
    raise SystemExit(0)
SKILLS_DIR = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else Path.home() / ".hermes" / "skills" / "software-development"
SHARED_REFS = SKILLS_DIR / "workflow-shared-references" / "references"

skills = {}
frontmatter_errors = []

for skill_dir in sorted(SKILLS_DIR.iterdir()):
    if not skill_dir.is_dir() or skill_dir.name.startswith("."):
        continue
    md = skill_dir / "SKILL.md"
    if not md.exists():
        continue
    content = md.read_text(errors="replace")
    fm_match = re.match(r"^---\n(.*?)\n---\n", content, re.DOTALL)
    if not fm_match:
        frontmatter_errors.append((skill_dir.name, "missing_or_bad_frontmatter"))
        fm = {}
    else:
        try:
            fm = yaml.safe_load(fm_match.group(1)) or {}
        except Exception as exc:  # noqa: BLE001 - report validator failure, do not hide it
            frontmatter_errors.append((skill_dir.name, str(exc)))
            fm = {}
    meta = fm.get("metadata", {}).get("hermes", {}) if isinstance(fm, dict) else {}
    skills[skill_dir.name] = {
        "content": content,
        "path": md,
        "size": len(content),
        "name": fm.get("name", "missing"),
        "related_skills": meta.get("related_skills", []),
        "has_canon_source": "## Canon Source" in content,
    }

# Also pick up the root SKILL.md (pack entry point), which lives directly
# in SKILLS_DIR and is not inside a subdirectory.
root_md = SKILLS_DIR / "SKILL.md"
if root_md.exists():
    root_content = root_md.read_text(errors="replace")
    root_fm_match = re.match(r"^---\n(.*?)\n---\n", root_content, re.DOTALL)
    if root_fm_match:
        try:
            root_fm = yaml.safe_load(root_fm_match.group(1)) or {}
        except Exception:
            root_fm = {}
    else:
        root_fm = {}
    root_meta = root_fm.get("metadata", {}).get("hermes", {}) if isinstance(root_fm, dict) else {}
    skills["software-development"] = {
        "content": root_content,
        "path": root_md,
        "size": len(root_content),
        "name": root_fm.get("name", "missing"),
        "related_skills": root_meta.get("related_skills", []),
        "has_canon_source": "## Canon Source" in root_content,
    }

all_names = set(skills)
dupes = {name: count for name, count in Counter(skill["name"] for skill in skills.values()).items() if count > 1}
name_mismatch = [(name, skill["name"]) for name, skill in skills.items() if skill["name"] != name]
stale = [(name, ref) for name, skill in skills.items() for ref in skill["related_skills"] if ref not in all_names]
missing_canon = [name for name, skill in skills.items() if not skill["has_canon_source"] and name not in {"workflow-shared-references", "software-dev", "software-development", "profile-skill-sync"}]

on_disk = set(file.name for file in SHARED_REFS.iterdir() if file.is_file()) if SHARED_REFS.exists() else set()
ref_content = (SKILLS_DIR / "workflow-shared-references" / "SKILL.md").read_text(errors="replace")
indexed = set(re.findall(r"`(?:references/)?([a-z][a-z0-9_\-]*\.(?:md|json))`", ref_content))
missing_from_idx = on_disk - indexed
missing_from_disk = indexed - on_disk

op_content = (SKILLS_DIR / "claw-inspired-operator" / "SKILL.md").read_text(errors="replace")
op_fm_match = re.match(r"^---\n(.*?)\n---\n", op_content, re.DOTALL)
op_fm = yaml.safe_load(op_fm_match.group(1)) if op_fm_match else {}
op_related = set(op_fm.get("metadata", {}).get("hermes", {}).get("related_skills", []))

dispatch_skills = set()
for line in op_content.split("\n"):
    if "`" in line and "|" in line:
        dispatch_skills.update(name for name in re.findall(r"`([a-z][a-z0-9_-]*?)`", line) if name != "todo")

inbound = set()
for skill in skills.values():
    inbound.update(skill["related_skills"])

exempt = {"claw-inspired-operator", "workflow-shared-references", "software-dev", "software-development"}
islands = all_names - inbound - op_related - dispatch_skills - exempt

seen = {"claw-inspired-operator"}
queue = deque(list(op_related | dispatch_skills))
while queue:
    name = queue.popleft()
    if name in seen or name not in skills:
        continue
    seen.add(name)
    queue.extend(skills[name]["related_skills"])
unreachable = all_names - seen - {"workflow-shared-references", "software-dev", "software-development"}

mandatory = {"Role", "Enter When", "Pitfalls", "Do Not"}
missing_mandatory = {section: [name for name, skill in skills.items() if f"## {section}" not in skill["content"]] for section in sorted(mandatory)}
empty_sections = []
for name, skill in skills.items():
    for section in mandatory:
        match = re.search(r"^## " + re.escape(section) + r"\s*\n(.*?)(?=^##\s+|\Z)", skill["content"], re.M | re.S)
        if match and len(match.group(1).strip()) < 20:
            empty_sections.append((name, section, len(match.group(1).strip())))

variant_titles = {"Purpose", "Activation Rule", "Entry Conditions", "Use When", "When to Use", "Guardrails", "Problem"}
title_drift = {}
for name, skill in skills.items():
    heads = set(re.findall(r"^##\s+(.+)$", skill["content"], re.M))
    drift = sorted(heads & variant_titles)
    if drift:
        title_drift[name] = drift

bad_tables = []
for name, skill in skills.items():
    for line_no, line in enumerate(skill["content"].splitlines(), 1):
        if re.match(r"^\|\|+", line) or re.match(r"^\|{3,}", line):
            bad_tables.append((name, line_no, line[:140]))

missing_support = []
unsafe_support = []
pack_root = SKILLS_DIR.resolve()
for name, skill in skills.items():
    for ref in sorted(set(re.findall(r"`((?:references|templates|scripts|assets)/[^`\s]+)`", skill["content"]))):
        if "*" in ref or "<" in ref or ref in {"references/X.md", "references/Y.md"}:
            continue
        ref = ref.rstrip(".,)")
        ref = ref.split("#", 1)[0]  # strip markdown anchor (#section)
        raw_candidates = [skill["path"].parent / ref]
        if ref.startswith("references/"):
            raw_candidates.append(SHARED_REFS / Path(ref).name)
        candidates = [path.resolve() for path in raw_candidates]
        if any(not path.is_relative_to(pack_root) for path in candidates):
            unsafe_support.append((name, ref))
            missing_support.append((name, ref))
            continue
        if not any(path.exists() for path in candidates):
            missing_support.append((name, ref))

# Historical state and tool caches are evidence, not skill source. Use exact
# path components relative to the pack: excluding hidden paths wholesale would
# hide real sources (e.g. .github), and excluding the absolute .hermes ancestor
# would accidentally suppress the entire installed pack.
NON_SOURCE_DIRS = {
    ".hermes", ".state", ".git", "__pycache__", ".pytest_cache",
    ".mypy_cache", ".ruff_cache",
}
suspicious = []
for path in sorted(SKILLS_DIR.rglob("*")):
    if any(part in NON_SOURCE_DIRS for part in path.relative_to(SKILLS_DIR).parts[:-1]):
        continue
    if path.is_file():
        text = path.read_text(errors="replace")[:220]
        if "File unchanged since last read" in text or (path.suffix == ".md" and path.stat().st_size < 120):
            suspicious.append((str(path.relative_to(SKILLS_DIR)), path.stat().st_size))

# NEW: hardcoded path detection — paths like /Users/alice/, /home/bb/, etc.
import re as _re_hp
HARDCODED_PATH_RE = _re_hp.compile(r'(?<!`)(/home/[a-z][a-z0-9_]{2,}/|/Users/[a-z][a-z0-9_]{2,}/)')
hardcoded_paths = []
for name, skill in skills.items():
    for line_no, line in enumerate(skill["content"].splitlines(), 1):
        m = HARDCODED_PATH_RE.search(line)
        if m and ("example" not in line.lower() and "anti-pattern" not in line.lower()
                   and "/home/runner/" not in line and "/Users/..." not in line):
            hardcoded_paths.append((name, line_no, line.strip()[:140]))

# NEW: dispatch table duplicate detection
dispatch_lines = {}
dup_dispatch = []
for line in op_content.split("\n"):
    m = _re_hp.match(r'^\|\s*(.+?)\s*\|\s*`([^`]+)`\s*\|', line)
    if m:
        intent = m.group(1).strip()
        skill_ref = m.group(2).strip()
        key = (intent, skill_ref)
        if key in dispatch_lines:
            dup_dispatch.append((f"line {dispatch_lines[key]} & {op_content[:line.index(line)].count(chr(10))+1}", intent, skill_ref))
        else:
            dispatch_lines[key] = op_content[:line.index(line)].count('\n') + 1

sizes = [skill["size"] for skill in skills.values()]
tiny = [(name, skill["size"]) for name, skill in skills.items() if skill["size"] < 2000]
huge = [(name, skill["size"]) for name, skill in skills.items() if skill["size"] > 15000]

print("STRUCTURAL AUDIT")
print("skills:", len(skills))
print("version/inventory: owned by check-inventory-counts.py")
print("frontmatter_errors:", frontmatter_errors)
print("name_mismatch:", name_mismatch)
print("duplicates:", dupes)
print("stale_related:", stale)
print("missing_canon:", missing_canon)
print("shared_refs:", {"on_disk": len(on_disk), "indexed": len(indexed), "missing_from_idx": sorted(missing_from_idx), "missing_from_disk": sorted(missing_from_disk)})
print("operator_related:", len(op_related), "dispatch:", len(dispatch_skills), "dispatch_only:", sorted(dispatch_skills - op_related))
print("islands:", sorted(islands))
print("unreachable:", sorted(unreachable))
print("sizes:", {"avg": sum(sizes) // len(sizes), "min": min(sizes), "max": max(sizes), "tiny": tiny, "huge": huge})

print("\nHARDENING AUDIT")
print("missing_mandatory:", missing_mandatory)
print("empty_sections:", empty_sections)
print("title_drift:", title_drift)
print("bad_tables:", bad_tables)
print("missing_support:", missing_support)
print("unsafe_support:", unsafe_support)
print("suspicious:", suspicious)
print("hardcoded_paths:", hardcoded_paths)
print("dup_dispatch:", dup_dispatch)

struct_checks = [
    not frontmatter_errors,
    not name_mismatch,
    not dupes,
    not stale,
    not missing_from_idx,
    not missing_from_disk,
    not islands,
    not unreachable,
]
hard_checks = [not missing_support, not unsafe_support,
               not any("File unchanged since last read" in (SKILLS_DIR / name).read_text(errors="replace")
                       for name, _ in suspicious)]
lint_checks = [not missing_canon, all(not value for value in missing_mandatory.values()),
               not empty_sections, not bad_tables, not title_drift,
               not hardcoded_paths, not dup_dispatch]
print("\nVERDICT structural:", "PASS" if all(struct_checks) else "FAIL", f"{sum(struct_checks)}/{len(struct_checks)}")
print("VERDICT hardening:", "PASS" if all(hard_checks) else "FAIL", f"{sum(hard_checks)}/{len(hard_checks)}")
print("DOCUMENTATION LINT (advisory):", f"{sum(lint_checks)}/{len(lint_checks)} style/wording checks satisfied")
print("Behavioral acceptance: NOT RUN; commercial readiness: NOT ASSESSED")
if not all(struct_checks + hard_checks):
    sys.exit(1)

