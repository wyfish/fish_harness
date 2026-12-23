#!/usr/bin/env python3
"""Synchronize counts/version and reject stale inventory prose, never maturity.

Maturity and signed acceptance are not derivable from filesystem inventory.
Preserve unknown/pending and dated assessments rather than renewing scores.
Shared-reference prose counts Markdown; the diagnostic total also includes JSON.
"""
from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

import yaml

DEFAULT_PACK = Path.home() / ".hermes/skills/software-development"
DEFAULT_TRAINING_DOCS = (
    Path.home() / "ai_tools/training/software-development-training-manual.md",
    Path.home() / "ai_tools/training/software-development-training-manual.zh-CN.md",
)
DEFAULT_WORKFLOW_DOCS = (
    Path.home() / "ai_tools/training/software-development-quickstart.md",
    Path.home() / "ai_tools/training/software-development-quickstart.zh-CN.md",
)
# Keep single-path aliases for callers that imported the old constants.
DEFAULT_TRAINING = DEFAULT_TRAINING_DOCS[0]
DEFAULT_WORKFLOW = DEFAULT_WORKFLOW_DOCS[0]


def count_pack(pack_dir: Path) -> dict:
    skills: dict[str, int] = {}
    templates: list[Path] = []
    scripts: list[Path] = []
    versions: defaultdict[str, list[str]] = defaultdict(list)
    for skill_dir in sorted(pack_dir.iterdir()):
        skill_file = skill_dir / "SKILL.md" if skill_dir.is_dir() else None
        # Match check-inventory-counts.skill_manifests: active immediate skills
        # only; reserved archive/orphan directories never enter count/version sync.
        if (not skill_file or not skill_file.is_file()
                or skill_dir.name.startswith(".")
                or skill_dir.name in {"archive", "orphans"}):
            continue
        content = skill_file.read_text()
        fm = yaml.safe_load(content.split("---", 2)[1]) or {}
        skills[skill_dir.name] = len(content)
        versions[str(fm.get("version", "missing"))].append(skill_dir.name)
        templates.extend((skill_dir / "templates").glob("*.md") if (skill_dir / "templates").exists() else [])
        scripts.extend((skill_dir / "scripts").glob("*.py") if (skill_dir / "scripts").exists() else [])
    root = pack_dir / "SKILL.md"
    root_fm = yaml.safe_load(root.read_text().split("---", 2)[1]) or {}
    skills["software-development"] = len(root.read_text())
    versions[str(root_fm.get("version", "missing"))].append("software-development")
    scripts.extend((pack_dir / "scripts").glob("*.py"))
    refs = list((pack_dir / "workflow-shared-references/references").glob("*.md"))
    machine_refs = list((pack_dir / "workflow-shared-references/references").glob("*.json"))
    return {
        "skills": len(skills),
        "templates": len(templates),
        "scripts_total": len(scripts),
        "shared_refs": len(refs),
        "shared_refs_total": len(refs) + len(machine_refs),
        "version": str(root_fm.get("version", "unknown")),
        "version_groups": dict(versions),
    }


INVENTORY_HEADER = re.compile(
    r"(?m)^> \*\*(?P<label>Measured inventory|实测库存)\*\*(?P<lead>[:：][ \t]*)"
    r"(?P<prefix>`[^`\n]*`[ \t]*→[ \t]*)?"
    r"`skills=(?P<skills>\d+) scripts=(?P<scripts>\d+) shared_refs=(?P<refs>\d+) "
    r"\(Markdown; including JSON=(?P<refs_total>\d+)\) version=(?P<version>[\d.]+)`"
)
"""One grammar for both rewriting and staleness detection.

Two maintained forms exist: a bare header (`> **Measured inventory**: `skills=…``)
and the quickstart's command-output header (`> **实测库存**：`python3.11 …` → `skills=…``).
A separate checker pattern previously disagreed with the updater and reported a
stale Chinese quickstart as in sync.
"""

INVENTORY_HEADER_PREFIX = re.compile(r"(?m)^> \*\*(?:Measured inventory|实测库存)\*\*")
"""Any line that claims to be an inventory header, recognised form or not.

A line matching this prefix but not INVENTORY_HEADER is reported as UNRECOGNIZED
instead of being silently ignored, so punctuation drift cannot turn into a false
in-sync verdict.
"""


def _inventory_header(match, stats: dict) -> str:
    return (
        f"> **{match.group('label')}**{match.group('lead')}{match.group('prefix') or ''}"
        f"`skills={stats['skills']} scripts={stats['scripts_total']} "
        f"shared_refs={stats['shared_refs']} (Markdown; including JSON={stats['shared_refs_total']}) "
        f"version={stats['version']}`"
    )


def update_inventory_headers(content: str, stats: dict) -> tuple[str, list[str]]:
    updated, count = INVENTORY_HEADER.subn(lambda m: _inventory_header(m, stats), content)
    return updated, ["inventory header"] if count and updated != content else []


def update_training(content: str, stats: dict) -> tuple[str, list[str]]:
    changes: list[str] = []
    content, inventory_changes = update_inventory_headers(content, stats)
    changes.extend(inventory_changes)
    replacements = [
        (r"当前 Software Development Skills（v[\d.]+，\d+ skills，\d+ 个可执行脚本，\d+ 个共享引用）",
         f"当前 Software Development Skills（v{stats['version']}，{stats['skills']} skills，{stats['scripts_total']} 个可执行脚本，{stats['shared_refs']} 个共享引用）"),
        (r"当前 Software Development Skills（v[\d.]+，\d+ skills \+ \d+ 个可执行脚本 \+ \d+ 个共享引用 \+ \d+ 模板）",
         f"当前 Software Development Skills（v{stats['version']}，{stats['skills']} skills + {stats['scripts_total']} 个可执行脚本 + {stats['shared_refs']} 个共享引用 + {stats['templates']} 模板）"),
        (r"当前 software-development 分类下共有 \d+ 个 skills",
         f"当前 software-development 分类下共有 {stats['skills']} 个 skills"),
        (r"Hermes Pack \(v[\d.]+\)", f"Hermes Pack (v{stats['version']})"),

    ]
    for pattern, replacement in replacements:
        updated, count = re.subn(pattern, replacement, content)
        if count and updated != content:
            changes.append(replacement)
            content = updated
    return content, changes


def update_workflow(content: str, stats: dict) -> tuple[str, list[str]]:
    changes: list[str] = []
    content, inventory_changes = update_inventory_headers(content, stats)
    changes.extend(inventory_changes)
    groups = ", ".join(f"{len(names)} skills @ v{version}" for version, names in sorted(stats["version_groups"].items(), reverse=True))
    replacements = [
        (r"Hermes Software Development Skills（v[\d.]+，\d+ skills）", f"Hermes Software Development Skills（v{stats['version']}，{stats['skills']} skills）"),
        (r"\| 版本 \| v[\d.]+\s*\|", f"| 版本 | v{stats['version']} |"),
        (r"\| 可执行脚本 \| \d+\s*\|", f"| 可执行脚本 | {stats['scripts_total']} |"),
        (r"\| 共享引用 \| \d+\s*\|", f"| 共享引用 | {stats['shared_refs']} |"),
        (r"\| 执行模板 \| \d+\s*\|", f"| 执行模板 | {stats['templates']} |"),
        (r"\| 版本组 \| .+? \|", f"| 版本组 | {len(stats['version_groups'])}（{groups}） |"),
        (r"Hermes Pack \(v[\d.]+\)", f"Hermes Pack (v{stats['version']})"),

    ]
    for pattern, replacement in replacements:
        updated, count = re.subn(pattern, replacement, content)
        if count and updated != content:
            changes.append(replacement)
            content = updated
    return content, changes


def stale_current_prose(content: str, stats: dict) -> list[str]:
    """Reject stale present-tense inventory claims without rewriting history."""
    stale: list[str] = []
    expected_header = (stats["skills"], stats["scripts_total"], stats["shared_refs"], stats["shared_refs_total"], stats["version"])
    for match in INVENTORY_HEADER.finditer(content):
        actual_header = (int(match.group("skills")), int(match.group("scripts")),
                         int(match.group("refs")), int(match.group("refs_total")), match.group("version"))
        if actual_header != expected_header:
            stale.append(match.group(0))
    recognised = {match.start() for match in INVENTORY_HEADER.finditer(content)}
    for prefix_match in INVENTORY_HEADER_PREFIX.finditer(content):
        if prefix_match.start() not in recognised:
            stale.append("UNRECOGNIZED inventory header: " + prefix_match.group(0))
    patterns = (
        r"当前[^\n]{0,100}?(\d+) skills",
        r"还有\s*(\d+) skills",
        r"技能总数\s*\|\s*(\d+)",
        r"reference integrity truth[^\n]{0,40}?(\d+) skills",
        r"│\s*(\d+) skills\s+│",
        r"六条执行通道[^\n]{0,50}?(\d+) skills",
        r"扫描所有\s*(\d+)\s*个技能",
        r"SKILL\.md[^\n]{0,40}?应为\s*(\d+)",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, content, re.IGNORECASE):
            if int(match.group(1)) != stats["skills"]:
                stale.append(match.group(0))
    for match in re.finditer(r"共享规范索引[：:]\s*(\d+)\s*个(?:\s*Markdown\s*)?引用文件", content):
        if int(match.group(1)) != stats["shared_refs"]:
            stale.append(match.group(0))
    # Present-tense version freshness: current-candidate claims must match the
    # pack's actual version (added after the v3.2.2 false-PASS blind spot).
    for match in re.finditer(r"Software Development Skills（v?(\d+\.\d+\.\d+)", content):
        if match.group(1) != stats["version"]:
            stale.append(match.group(0))
    for match in re.finditer(r"版本\s*\|\s*v?(\d+\.\d+\.\d+)（当前候选", content):
        if match.group(1) != stats["version"]:
            stale.append(match.group(0))
    return sorted(set(stale))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--pack-dir", type=Path, default=DEFAULT_PACK)
    parser.add_argument("--training-doc", type=Path, action="append")
    parser.add_argument("--workflow-doc", type=Path, action="append")
    args = parser.parse_args()
    training_docs = args.training_doc if args.training_doc is not None else DEFAULT_TRAINING_DOCS
    workflow_docs = args.workflow_doc if args.workflow_doc is not None else DEFAULT_WORKFLOW_DOCS
    stats = count_pack(args.pack_dir)
    print(f"Version: v{stats['version']} | Skills: {stats['skills']} | Scripts: {stats['scripts_total']} | Refs: {stats['shared_refs']}")
    changed = False
    stale_found = False
    missing_found = False
    for label, paths, updater in (
        ("Training doc", training_docs, update_training),
        ("Workflow doc", workflow_docs, update_workflow),
    ):
        for path in paths:
            if not path.exists():
                print(f"MISSING {label}: {path}")
                missing_found = True
                continue
            content = path.read_text()
            updated, changes = updater(content, stats)
            stale = stale_current_prose(updated, stats)
            if stale:
                print(f"FAIL {label}: stale prose: {', '.join(stale)}")
                stale_found = True
            if changes:
                changed = True
                if args.apply:
                    path.write_text(updated)
                    print(f"UPDATED {label}: {len(changes)} structured change(s)")
                else:
                    print(f"DRIFT {label}: {len(changes)} structured change(s)")
            elif not stale:
                print(f"PASS {label}: in sync")
    return 1 if missing_found or stale_found or (changed and not args.apply) else 0


if __name__ == "__main__":
    raise SystemExit(main())
