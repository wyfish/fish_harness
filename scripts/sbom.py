#!/usr/bin/env python3.11
"""Generate a CycloneDX-style SBOM for fish_harness (stdlib only).

Collects:
  * Python project dependencies from pyproject.toml (if any);
  * Node direct dependencies from apps/desktop/package.json, resolving exact
    versions from apps/desktop/package-lock.json when present.

Usage: python3.11 scripts/sbom.py [--output sbom.json]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _project_version() -> str:
    for candidate in (ROOT / "docs" / "version", ROOT / "VERSION"):
        if candidate.is_file():
            text = candidate.read_text(encoding="utf-8").strip()
            if text:
                return text
    pyproject = ROOT / "pyproject.toml"
    if pyproject.is_file():
        match = re.search(r'^version\s*=\s*"([^"]+)"', pyproject.read_text(encoding="utf-8"), re.M)
        if match:
            return match.group(1)
    return "0.0.0"


def _python_deps() -> list[dict]:
    pyproject = ROOT / "pyproject.toml"
    if not pyproject.is_file():
        return []
    text = pyproject.read_text(encoding="utf-8")
    deps: list[dict] = []
    for section in re.finditer(r"dependencies\s*=\s*\[(.*?)\]", text, re.S):
        for item in re.findall(r'"([^"]+)"', section.group(1)):
            name = re.split(r"[<>=!~\[\s]", item.strip(), 1)[0]
            if name:
                deps.append({"type": "library", "name": name, "version": "unpinned",
                             "purl": f"pkg:pypi/{name.lower()}"})
    return deps


def _node_deps(lock_path: pathlib.Path | None = None) -> list[dict]:
    package = ROOT / "apps" / "desktop" / "package.json"
    if not package.is_file():
        return []
    data = json.loads(package.read_text(encoding="utf-8"))
    declared = {}
    for key in ("dependencies", "devDependencies", "optionalDependencies"):
        for name, version in (data.get(key) or {}).items():
            declared[name] = str(version)
    resolved = {}
    transitive: dict[tuple[str, str], bool] = {}
    lock = lock_path or (ROOT / "apps" / "desktop" / "package-lock.json")
    if lock.is_file():
        try:
            lock_data = json.loads(lock.read_text(encoding="utf-8"))
            packages = lock_data.get("packages") or {}
            for name in declared:
                info = packages.get(f"node_modules/{name}") or {}
                if info.get("version"):
                    resolved[name] = str(info["version"])
            for key, info in packages.items():
                if not isinstance(info, dict):
                    continue
                if not (key.startswith("node_modules/") or "/node_modules/" in key):
                    continue
                name = key.split("node_modules/")[-1]
                version = str(info.get("version") or "")
                if not name or not version:
                    continue
                if name in declared:
                    resolved[name] = resolved.get(name) or version
                else:
                    transitive[(name, version)] = True
        except (OSError, ValueError):
            pass
    components = []
    seen: set[tuple[str, str]] = set()
    for name in sorted(declared):
        version = resolved.get(name) or declared[name]
        seen.add((name, version))
        components.append({"type": "library", "name": name, "version": version,
                           "purl": f"pkg:npm/{name.replace('@', '%40')}@{version}"})
    for name, version in sorted(transitive):
        if (name, version) in seen:
            continue
        seen.add((name, version))
        components.append({"type": "library", "name": name, "version": version,
                           "purl": f"pkg:npm/{name.replace('@', '%40')}@{version}"})
    return components


def build_sbom(lock_path: pathlib.Path | None = None) -> dict:
    components = _python_deps() + _node_deps(lock_path)
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "serialNumber": "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, "fish_harness")),
        "version": 1,
        "metadata": {
            "component": {"type": "application", "name": "fish_harness",
                          "version": _project_version()},
        },
        "components": components,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="generate SBOM for fish_harness")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    sbom = build_sbom()
    text = json.dumps(sbom, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        pathlib.Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
