#!/usr/bin/env python3
"""
Template consistency checker for the software-development workflow pack.

Scans each skill's SKILL.md for structured output fields (identified by
backtick-quoted field names in output format sections), then verifies
every template in the skill's templates/ directory contains those fields.

Usage:
    python3 check_templates.py                    # check all skills with templates
    python3 check_templates.py --skill task-planning  # single skill
    python3 check_templates.py --json             # machine-readable output
    python3 check_templates.py --quick            # exit-code only

Exit codes:
    0  — all templates consistent
    1  — template mismatches found
"""

import json
import re
import sys
from pathlib import Path
from typing import Optional

PACK_ROOT = Path(__file__).resolve().parent.parent.parent


def extract_skill_fields(skill_md: Path) -> list[str]:
    """Extract field names from a skill's output format sections.

    Looks for patterns like:
    - `field_name`: description
    - **`field_name`**: description
    - `output.field`: description
    - JSON field definitions
    """
    try:
        content = skill_md.read_text()
    except (OSError, UnicodeDecodeError):
        return []

    fields = set()

    # Pattern 1: Backtick-quoted field names followed by colon (output format)
    # Matches lines like: `task_id`: string, `status`: complete|failed
    for m in re.finditer(r'`([a-z][a-z0-9_.-]*?)`\s*[：:]', content):
        field = m.group(1)
        # Skip common non-field backtick strings
        if field in ('json', 'yaml', 'md', 'py', 'sh', 'txt', 'yes', 'no', 'ok',
                     'pass', 'fail', 'true', 'false', 'todo', 'nil', 'null'):
            continue
        fields.add(field)

    # Pattern 2: Bold backtick fields: **`field_name`**
    for m in re.finditer(r'\*\*`([a-z][a-z0-9_.-]*?)`\*\*', content):
        fields.add(m.group(1))

    # Pattern 3: JSON-like field listings in output sections
    # Look for lines like: "- `field`: meaning" in output/format sections
    in_output_section = False
    for line in content.split('\n'):
        if re.match(r'^#{1,4}\s+(Output|Format|Evidence|Packet|Status|Verdict|Outcome)', line, re.IGNORECASE):
            in_output_section = True
        elif re.match(r'^#{1,4}\s+', line):
            in_output_section = False
        elif in_output_section:
            for m in re.finditer(r'`([a-z][a-z0-9_.-]*?)`', line):
                field = m.group(1)
                if field not in ('json', 'yaml', 'md', 'py', 'sh', 'txt'):
                    fields.add(field)

    # Filter out known false positives (common words, code references)
    false_positives = {
        # CLI / tool names
        'python', 'bash', 'shell', 'node', 'npm', 'pip', 'git',
        'pytest', 'unittest', 'playwright', 'curl', 'http', 'https',
        'get', 'post', 'put', 'delete', 'patch',
        'cli', 'api', 'ui', 'db', 'os', 'ci', 'cd',
        'json', 'yaml', 'toml', 'ini', 'env',
        'cat', 'grep', 'ls', 'cd', 'echo', 'mkdir',
        'exit', 'code', 'output', 'input',
        # Structured logging fields (observability-standards, not output format)
        'message', 'timestamp', 'trace_id', 'level', 'service',
        'severity', 'span_id', 'duration', 'status',
        # Shared compact resume block fields (not skill-specific)
        'blocked_by', 'next', 'resume_state', 'canonical_artifact',
        'canonical_revision', 'superseded_artifact', 'superseded_revision',
        # Security scan dimension names (not output fields)
        'secrets', 'injection', 'auth', 'config',
        # Generic evidence/handoff terms
        'screenshot', 'screenshots', 'runbook', 'trace', 'log',
        # Canon Source references (not output fields — checked by check_references.py)
        'compact-lane-context.md', 'shared-do-not-rules.md',
    }
    fields -= false_positives

    # Remove fields that look like file paths
    fields = {f for f in fields if '/' not in f and '\\' not in f}

    return sorted(fields)


def check_skill_templates(skill_dir: Path) -> dict:
    """Check template consistency for one skill."""
    skill_name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    tmpl_dir = skill_dir / "templates"

    result = {
        "skill": skill_name,
        "fields_in_skill": [],
        "templates": [],
        "mismatches": [],
        "status": "ok",
    }

    if not skill_md.exists():
        result["status"] = "error"
        result["error"] = "SKILL.md not found"
        return result

    if not tmpl_dir.exists() or not list(tmpl_dir.glob("*.md")):
        result["status"] = "no_templates"
        return result

    # Extract fields from skill
    skill_fields = extract_skill_fields(skill_md)
    result["fields_in_skill"] = skill_fields

    if not skill_fields:
        result["status"] = "no_fields"
        return result

    # Check each template
    for tmpl_path in sorted(tmpl_dir.glob("*.md")):
        tmpl_content = tmpl_path.read_text()
        tmpl_name = tmpl_path.name

        missing_fields = []
        for field in skill_fields:
            if field not in tmpl_content:
                missing_fields.append(field)

        tmpl_result = {
            "template": tmpl_name,
            "total_fields": len(skill_fields),
            "missing": missing_fields,
            "coverage": round((1 - len(missing_fields) / len(skill_fields)) * 100),
        }
        result["templates"].append(tmpl_result)

        if missing_fields:
            result["mismatches"].append({
                "template": tmpl_name,
                "missing_fields": missing_fields,
            })

    if result["mismatches"]:
        result["status"] = "mismatch"

    return result


def check_all_templates() -> dict:
    """Check templates for all pack skills."""
    skill_dirs = sorted(
        d for d in PACK_ROOT.iterdir()
        if d.is_dir() and (d / "SKILL.md").exists()
    )
    if (PACK_ROOT / "SKILL.md").exists():
        skill_dirs.append(PACK_ROOT)

    results = []
    ok_count = 0
    no_templates = 0
    no_fields = 0
    mismatch_count = 0
    error_count = 0

    for sd in skill_dirs:
        r = check_skill_templates(sd)
        results.append(r)
        if r["status"] == "ok":
            ok_count += 1
        elif r["status"] == "no_templates":
            no_templates += 1
        elif r["status"] == "no_fields":
            no_fields += 1
        elif r["status"] == "mismatch":
            mismatch_count += 1
        elif r["status"] == "error":
            error_count += 1

    return {
        "pack_root": str(PACK_ROOT),
        "total_skills": len(skill_dirs),
        "ok": ok_count,
        "no_templates": no_templates,
        "no_fields": no_fields,
        "mismatch": mismatch_count,
        "error": error_count,
        "skills": results,
    }


if __name__ == "__main__":
    quick = "--quick" in sys.argv
    json_out = "--json" in sys.argv

    single = None
    for arg in sys.argv[1:]:
        if arg.startswith("--skill="):
            single = arg.split("=", 1)[1]

    if single:
        skill_dir = PACK_ROOT / single
        if not skill_dir.exists():
            print(f"ERROR: skill '{single}' not found")
            sys.exit(1)
        r = check_skill_templates(skill_dir)
        if quick:
            sys.exit(1 if r["status"] == "mismatch" else 0)
        print(json.dumps(r, indent=2) if json_out else _format_single(r))
        sys.exit(1 if r["status"] == "mismatch" else 0)

    report = check_all_templates()

    if quick:
        if report["mismatch"] > 0:
            mismatched = [
                s["skill"] for s in report["skills"] if s["status"] == "mismatch"
            ]
            print(f"check_templates: {report['mismatch']} skills with template mismatches: {', '.join(mismatched)}", file=sys.stderr)
        sys.exit(1 if report["mismatch"] > 0 else 0)

    if json_out:
        print(json.dumps(report, indent=2))
    else:
        print(f"Template Consistency Check")
        print(f"  Pack: {report['pack_root']}")
        print(f"  Skills: {report['total_skills']} total")
        print(f"  OK (all fields covered):     {report['ok']}")
        print(f"  No templates:                {report['no_templates']}")
        print(f"  No fields detected in skill: {report['no_fields']}")
        print(f"  Mismatches:                  {report['mismatch']}")
        print(f"  Errors:                      {report['error']}")

        if report["mismatch"] > 0:
            print(f"\n  MISMATCHED SKILLS:")
            for s in report["skills"]:
                if s["status"] == "mismatch":
                    print(f"\n  [{s['skill']}] — {len(s['fields_in_skill'])} fields in skill, {len(s['templates'])} template(s)")
                    for m in s["mismatches"]:
                        print(f"    {m['template']}: missing {len(m['missing_fields'])} fields")
                        for f in m["missing_fields"]:
                            print(f"      - `{f}`")

    sys.exit(1 if report["mismatch"] > 0 else 0)
