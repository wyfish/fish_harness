#!/usr/bin/env python3
"""Reference integrity checker for the software-development workflow pack.

Scans every pack skill's Canon Source section, extracts declared reference
dependencies, and verifies every file exists on disk. Catches the shared-reference
SPOF before skills degrade silently.

Usage:
    python3 check_references.py                        # check all pack skills
    python3 check_references.py --skill dual-review    # single skill
    python3 check_references.py --json                 # machine-readable output
    python3 check_references.py --quick                # exit-code only, no output
    python3 check_references.py --self-test            # verify the checker itself
    python3 check_references.py --fallback             # basic inventory-only check (meta-SPOF protection)

Exit codes:
    0  — all references OK (or no broken skills)
    1  — reference faults found
    2  — checker self-test failed (checker may be broken)
"""

import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

PACK_ROOT = Path(__file__).resolve().parent.parent.parent
SHARED_REF = PACK_ROOT / "workflow-shared-references"


def parse_canon_deps(skill_md: Path) -> list[str]:
    """Extract declared reference file paths from a skill's Canon Source block."""
    try:
        content = skill_md.read_text()
    except (OSError, UnicodeDecodeError) as e:
        return []  # Can't read = no deps detected

    # Find Canon Source section
    m = re.search(r'## Canon Source\b(.*?)(?=\n## |\n---|\Z)', content, re.DOTALL)
    if not m:
        return []

    canon_text = m.group(1)

    # Accept both the standard phrase and the compact operator form.
    dep_line = re.search(
        r'(?:This skill depends on|Depends on):\s*(.+)', canon_text,
        re.IGNORECASE,
    )
    if dep_line:
        # Extract backtick-quoted references
        refs = re.findall(r'`([^`]+)`', dep_line.group(1))
        return refs

    # v3.11 compact form (2026-08-28 migration): "Additional dependencies:
    # `a.md`, `b.md`, ..." — may span the rest of the Canon Source block.
    addl = re.search(
        r'Additional dependencies:\s*(.+?)(?=\n\n|\n\*\*|\Z)',
        canon_text,
        re.DOTALL,
    )
    if addl:
        return re.findall(r'`([^`]+)`', addl.group(1))

    return []


def resolve_ref(skill_dir: Path, ref_path: str) -> Optional[Path]:
    """Resolve a reference path to an actual file. Checks both shared and skill-local."""
    # First try the shared references directory
    candidate = SHARED_REF / ref_path
    if candidate.exists():
        return candidate

    # v3.11 compact form declares bare filenames (e.g. `pack-field-canon.md`)
    # without the references/ prefix — resolve against the shared references dir
    if not ref_path.startswith(("references/", "templates/", "scripts/")):
        candidate = SHARED_REF / "references" / ref_path
        if candidate.exists():
            return candidate

    # Then try skill-local
    candidate = skill_dir / ref_path
    if candidate.exists():
        return candidate

    return None


def check_skill(skill_dir: Path) -> dict:
    """Check one skill's reference integrity. Returns structured result."""
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return {"skill": skill_dir.name, "error": "SKILL.md not found"}

    deps = parse_canon_deps(skill_md)
    if not deps:
        return {"skill": skill_dir.name, "status": "no_deps", "deps": []}

    results = []
    missing = []
    for dep in deps:
        resolved = resolve_ref(skill_dir, dep)
        if resolved:
            # Quick content check: not empty, not corrupted stub
            size = resolved.stat().st_size
            if size < 200:
                missing.append({"file": dep, "reason": f"corrupted (size={size} bytes)"})
            else:
                results.append({"file": dep, "path": str(resolved), "size": size})
        else:
            missing.append({"file": dep, "reason": "file not found"})

    status = "ok" if not missing else "broken"
    return {
        "skill": skill_dir.name,
        "status": status,
        "deps": results,
        "missing": missing,
    }


def check_all() -> dict:
    """Check all pack skills."""
    skill_dirs = sorted(
        d for d in PACK_ROOT.iterdir()
        if d.is_dir() and (d / "SKILL.md").exists()
    )
    if (PACK_ROOT / "SKILL.md").exists():
        skill_dirs.append(PACK_ROOT)

    results = []
    ok_count = 0
    nodeps_count = 0
    broken_count = 0
    broken_skills = []

    for sd in skill_dirs:
        r = check_skill(sd)
        results.append(r)
        if r.get("error"):
            broken_count += 1
            broken_skills.append(r["skill"])
        elif r["status"] == "ok":
            ok_count += 1
        elif r["status"] == "no_deps":
            nodeps_count += 1
        elif r["status"] == "broken":
            broken_count += 1
            broken_skills.append(r["skill"])

    return {
        "pack_root": str(PACK_ROOT),
        "total_skills": len(skill_dirs),
        "ok": ok_count,
        "no_deps": nodeps_count,
        "broken": broken_count,
        "broken_skills": broken_skills,
        "skills": results,
    }


def self_test() -> bool:
    """Verify the checker itself is working correctly.

    Returns True if the checker can run and produce expected output on the
    current pack. If this fails, the checker may be broken — do not trust
    its output on real reference checks.
    """
    print("Checker Self-Test", file=sys.stderr)
    print("=================", file=sys.stderr)

    # Test 1: Can we find the pack root?
    if not PACK_ROOT.exists():
        print("FAIL: Pack root not found at", PACK_ROOT, file=sys.stderr)
        return False
    print(f"  Pack root: {PACK_ROOT} — OK", file=sys.stderr)

    # Test 2: Can we find at least 30 skills?
    skill_dirs = [d for d in PACK_ROOT.iterdir()
                  if d.is_dir() and (d / "SKILL.md").exists()]
    if len(skill_dirs) < 30:
        print(f"FAIL: Only {len(skill_dirs)} skills found (expected 30+)", file=sys.stderr)
        return False
    print(f"  Skills found: {len(skill_dirs)} — OK", file=sys.stderr)

    # Test 3: Can we parse a known skill successfully?
    operator = PACK_ROOT / "claw-inspired-operator" / "SKILL.md"
    if not operator.exists():
        print("FAIL: claw-inspired-operator SKILL.md not found", file=sys.stderr)
        return False
    deps = parse_canon_deps(operator)
    if not deps:
        print("FAIL: claw-inspired-operator has no deps (expected 7+)", file=sys.stderr)
        return False
    print(f"  operator deps found: {len(deps)} — OK", file=sys.stderr)

    # Test 4: Can we resolve at least one reference?
    ref = SHARED_REF / "references" / "pack-field-canon.md"
    if not ref.exists():
        print("FAIL: pack-field-canon.md not found", file=sys.stderr)
        return False
    print(f"  pack-field-canon.md: {ref.stat().st_size} bytes — OK", file=sys.stderr)

    # Test 5: Run a full check and verify exit code 0
    report = check_all()
    if report["broken"] > 0:
        print(f"FAIL: {report['broken']} broken skills detected", file=sys.stderr)
        for s in report["broken_skills"]:
            print(f"  - {s}", file=sys.stderr)
        return False
    print(f"  Full check: {report['ok']} OK, {report['no_deps']} no_deps, 0 broken — PASS", file=sys.stderr)

    print("\nSelf-test PASSED — checker is trustworthy.", file=sys.stderr)
    return True


def check_basic_inventory(pack_root: Path) -> tuple[int, int, list[str]]:
    """Basic inventory check — verifies every SKILL.md exists and has valid frontmatter.
    
    This is the lightweight counterpart to the full reference check.
    It covers ALL skills, not just those with explicit canon dependencies.
    Used as a fallback when the full checker is broken (meta-SPOF protection).
    """
    try:
        import yaml
    except ImportError:
        # Degraded mode: check file existence and simple frontmatter parsing
        ok = 0
        broken = 0
        errors = []
        for sk in sorted(pack_root.rglob("SKILL.md")):
            if "bak" in str(sk):
                continue
            try:
                raw = sk.read_text()
                parts = raw.split("---", 2)
                if len(parts) < 3:
                    broken += 1
                    errors.append(f"{sk.relative_to(pack_root)}: missing YAML frontmatter")
                    continue
                # Simple check: does it have a name field?
                if "name:" not in parts[1]:
                    broken += 1
                    errors.append(f"{sk.relative_to(pack_root)}: missing 'name' in frontmatter")
                    continue
                ok += 1
            except Exception as e:
                broken += 1
                errors.append(f"{sk.relative_to(pack_root)}: {e}")
        return ok, broken, errors
    
    ok = 0
    broken = 0
    errors = []
    
    for sk in sorted(pack_root.rglob("SKILL.md")):
        if "bak" in str(sk):
            continue
        try:
            raw = sk.read_text()
            parts = raw.split("---", 2)
            if len(parts) < 3:
                broken += 1
                errors.append(f"{sk.relative_to(pack_root)}: missing YAML frontmatter")
                continue
            
            fm = yaml.safe_load(parts[1])
            if not fm or not isinstance(fm, dict):
                broken += 1
                errors.append(f"{sk.relative_to(pack_root)}: unparseable frontmatter")
                continue
            
            # Verify minimum required fields
            for field in ("name", "description", "version"):
                if field not in fm:
                    broken += 1
                    errors.append(f"{sk.relative_to(pack_root)}: missing '{field}' in frontmatter")
                    break
            else:
                ok += 1
                
        except Exception as e:
            broken += 1
            errors.append(f"{sk.relative_to(pack_root)}: {e}")
    
    return ok, broken, errors


if __name__ == "__main__":
    # --self-test: verify checker integrity (run before trusting output)
    if "--self-test" in sys.argv:
        ok = self_test()
        sys.exit(0 if ok else 2)

    # --fallback: basic inventory check (no yaml dependency, no full reference resolution)
    # Used when the full checker is broken (meta-SPOF protection)
    if "--fallback" in sys.argv:
        ok, broken, errors = check_basic_inventory(PACK_ROOT)
        if broken > 0:
            print(f"check_references --fallback: {broken}/{ok+broken} skills broken", file=sys.stderr)
            for e in errors[:10]:
                print(f"  {e}", file=sys.stderr)
            sys.exit(1)
        print(f"check_references --fallback: {ok} skills OK, 0 broken", file=sys.stderr)
        sys.exit(0)

    # --quick: exit-code only, minimal output
    quick = "--quick" in sys.argv
    json_out = "--json" in sys.argv

    single = None
    for arg in sys.argv[1:]:
        if arg.startswith("--skill="):
            single = arg.split("=", 1)[1]

    if single:
        skill_dir = PACK_ROOT / single
        if not skill_dir.exists():
            if quick:
                sys.exit(1)
            print(f"ERROR: skill '{single}' not found")
            sys.exit(1)
        r = check_skill(skill_dir)
        if quick:
            sys.exit(1 if r.get("status") == "broken" else 0)
        print(json.dumps(r, indent=2) if json_out else f"{r['skill']}: {r['status']}")
        if r.get("missing"):
            for m in r["missing"]:
                print(f"  MISSING: {m['file']} — {m['reason']}")
        sys.exit(1 if r.get("status") == "broken" else 0)

    report = check_all()

    if quick:
        # Exit-code only: 0=clean, 1=broken
        if report["broken"] > 0 and not os.environ.get("HERMES_CHECK_REFERENCES_QUIET"):
            print(f"check_references: {report['broken']} broken skills: {', '.join(report['broken_skills'])}", file=sys.stderr)
        sys.exit(1 if report["broken"] > 0 else 0)

    if json_out:
        print(json.dumps(report, indent=2))
    else:
        print(f"Reference Integrity Check")
        print(f"  Pack: {report['pack_root']}")
        print(f"  Skills: {report['total_skills']} total")
        print(f"  OK:     {report['ok']} (have deps, all resolve)")
        print(f"  NoDeps: {report['no_deps']} (standalone)")
        print(f"  Broken: {report['broken']} (missing or corrupted refs)")
        if report["broken_skills"]:
            print(f"\n  BROKEN SKILLS:")
            for skill in report["broken_skills"]:
                for s in report["skills"]:
                    if s["skill"] == skill and s.get("missing"):
                        for m in s["missing"]:
                            print(f"    {skill}: {m['file']} — {m['reason']}")
        print()

    sys.exit(1 if report["broken"] > 0 else 0)