"""Inventory count drift check — pack-local, no external dependencies.

Verifies that the hardcoded inventory numbers in the root SKILL.md match the
actual on-disk counts. These numbers (skills, functional scripts, shared refs)
are the ones that repeatedly drifted (56/53 skills, 50/47 scripts, 16/18 refs)
because no audit control previously compared the prose claim against the
filesystem truth.

Exit 0 = all counts match; exit 1 = one or more drifted.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml

PACK = Path(__file__).resolve().parents[1]


def count_scripts(pack: Path) -> int:
    """Count functional Python tools: every scripts/*.py under a skill or pack root."""
    return sum(len(list((manifest.parent / "scripts").glob("*.py")))
               for manifest in skill_manifests(pack))


def count_skills(pack: Path) -> int:
    return len(skill_manifests(pack))


def skill_manifests(pack: Path) -> list[Path]:
    """Root entry plus immediate non-hidden skill directories; not archives."""
    return ([pack / "SKILL.md"] if (pack / "SKILL.md").is_file() else []) + [
        path for path in sorted(pack.glob("*/SKILL.md"))
        if not path.parent.name.startswith(".")
        and path.parent.name not in {"archive", "orphans"}
        and path.is_file()
    ]


def count_shared_refs(pack: Path, *, include_json: bool = False) -> int:
    """Prose contract is Markdown only; optionally include machine JSON."""
    refs = pack / "workflow-shared-references" / "references"
    if not refs.is_dir():
        return 0
    suffixes = (".md", ".json") if include_json else (".md",)
    return sum(1 for path in refs.iterdir()
               if path.is_file() and path.suffix in suffixes)


def manifest_version(content: str) -> str | None:
    """Read the top-level version from a delimited manifest frontmatter."""
    if not content.startswith("---\n"):
        return None
    parts = content.split("---", 2)
    if len(parts) != 3:
        return None
    match = re.search(r"^version:\s*[\"']?([^\s\"'#]+)[\"']?\s*(?:#.*)?$", parts[1], re.MULTILINE)
    return match.group(1) if match else None


def canonical_sources(pack: Path, version: str | None, skills: int) -> list[str]:
    """Single owner for version/inventory sources previously scanned inline."""
    failures = []
    for relative, loader in (
        ("pack-support.yaml", yaml.safe_load),
        ("workflow-shared-references/capability-matrix.json", json.loads),
    ):
        try:
            data = loader((pack / relative).read_text())
            if str(data.get("pack_version")) != version:
                failures.append(f"{relative} version {data.get('pack_version')} != root {version}")
        except (OSError, ValueError, TypeError, AttributeError, yaml.YAMLError) as exc:
            failures.append(f"{relative} unavailable/invalid: {exc}")
    try:
        index = (pack / "workflow-shared-references/references/skill-index.md").read_text()
        if f"all {skills} skills in the software-development workflow pack (v{version})" not in index:
            failures.append("skill-index.md current version/count header")
    except OSError as exc:
        failures.append(f"skill-index.md unavailable: {exc}")
    portable = pack / "portable-dev-methodology/SKILL.md"
    if portable in skill_manifests(pack):
        try:
            data = yaml.safe_load(portable.read_text().split("---", 2)[1])
            source = data.get("metadata", {}).get("hermes", {}).get("source_pack")
            if source != f"software-development v{version}":
                failures.append("portable-dev-methodology source_pack")
        except (OSError, IndexError, AttributeError, yaml.YAMLError) as exc:
            failures.append(f"portable-dev-methodology invalid: {exc}")
    expected = {path.parent.name for path in skill_manifests(pack) if path.parent != pack}
    for relative in ("README.md", "README.zh-CN.md"):
        try:
            rows = re.findall(r"^\| `([^`]+)` \| (\d+\.\d+\.\d+) \|", (pack / relative).read_text(), re.M)
            names = [name for name, _ in rows]
            if any(row_version != version for _, row_version in rows):
                failures.append(f"{relative} inventory version drift")
            if len(names) != len(set(names)):
                failures.append(f"{relative} duplicate skill inventory rows")
            if set(names) != expected:
                failures.append(f"{relative} inventory != current skill manifests")
        except OSError as exc:
            failures.append(f"{relative} unavailable: {exc}")
    return failures


def main() -> int:
    root = PACK / "SKILL.md"
    if not root.exists():
        print("FAIL: root SKILL.md not found")
        return 1

    content = root.read_text()
    scripts = count_scripts(PACK)
    skills = count_skills(PACK)
    refs = count_shared_refs(PACK)

    failures = []

    version = manifest_version(content)
    if version is None:
        failures.append("root manifest version missing")
    for manifest in skill_manifests(PACK):
        actual_version = manifest_version(manifest.read_text())
        if actual_version is None or actual_version != version:
            failures.append(f"{manifest.relative_to(PACK)} version {actual_version!r}, root {version!r}")

    # 1. frontmatter pack_scripts
    m = re.search(r"pack_scripts:\s*(\d+)", content)
    if not m:
        failures.append("pack_scripts frontmatter key missing")
    elif int(m.group(1)) != scripts:
        failures.append(f"pack_scripts frontmatter says {m.group(1)}, actual {scripts}")

    # 2. "N skills (N-1 sub-skills plus this root entry)"
    m = re.search(r"(\d+) skills \((\d+) sub-skills plus this root entry\)", content)
    if not m:
        failures.append("skills inventory clause missing")
    else:
        if int(m.group(1)) != skills:
            failures.append(f"skills clause says {m.group(1)}, actual {skills}")
        if int(m.group(2)) != skills - 1:
            failures.append(f"sub-skills clause says {m.group(2)}, actual {skills - 1}")

    # 3. "N functional Python tools" (every occurrence must match)
    for m in re.finditer(r"(\d+) functional Python tools", content):
        if int(m.group(1)) != scripts:
            failures.append(f"functional-Python-tools prose says {m.group(1)}, actual {scripts}")

    # 4. "N shared reference documents"
    m = re.search(r"(\d+) shared reference documents", content)
    if not m:
        failures.append("shared-reference clause missing")
    elif int(m.group(1)) != refs:
        failures.append(f"shared-reference clause says {m.group(1)}, actual {refs}")

    failures.extend(canonical_sources(PACK, version, skills))
    print(f"Inventory check: skills={skills} scripts={scripts} shared_refs={refs} (Markdown; including JSON={count_shared_refs(PACK, include_json=True)}) version={version}")
    if failures:
        for f in failures:
            print(f"  DRIFT: {f}")
        return 1
    print("  PASS: all hardcoded inventory counts match on-disk truth")
    return 0


if __name__ == "__main__":
    sys.exit(main())
