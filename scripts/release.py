#!/usr/bin/env python3.11
"""Release helper: version consistency check, bump, changelog entry, optional tag.

Usage:
  python3.11 scripts/release.py --check
  python3.11 scripts/release.py --bump patch --notes "..." [--dry-run] [--tag]
  python3.11 scripts/release.py --version 0.85.0 --notes-file notes.md

The source of truth for the version is ``pyproject.toml``; the desktop
``apps/desktop/package.json`` must stay in sync (checked here and in CI).
"""
from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def _root(path=None) -> pathlib.Path:
    return pathlib.Path(path).resolve() if path else ROOT


def read_pyproject_version(root=None) -> str:
    root_path = _root(root)
    path = root_path / "pyproject.toml"
    if not path.is_file():
        return ""
    match = re.search(r'^version\s*=\s*"([^"]+)"', path.read_text(encoding="utf-8"), re.M)
    return match.group(1) if match else ""


def read_package_version(root=None) -> str:
    root_path = _root(root)
    path = root_path / "apps" / "desktop" / "package.json"
    if not path.is_file():
        return ""
    try:
        return str(json.loads(path.read_text(encoding="utf-8")).get("version") or "")
    except (OSError, ValueError):
        return ""


def bump_version(version: str, kind: str) -> str:
    match = _SEMVER_RE.match(str(version or "").strip())
    if not match:
        raise ValueError(f"not a semver version: {version!r}")
    major, minor, patch = (int(part) for part in match.groups())
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    raise ValueError(f"unknown bump kind: {kind!r}")


def write_versions(root, version: str) -> list[str]:
    root_path = _root(root)
    written: list[str] = []
    pyproject = root_path / "pyproject.toml"
    if pyproject.is_file():
        text = pyproject.read_text(encoding="utf-8")
        updated = re.sub(r'^version\s*=\s*"[^"]+"', f'version = "{version}"',
                         text, count=1, flags=re.M)
        if updated != text:
            pyproject.write_text(updated, encoding="utf-8")
            written.append("pyproject.toml")
    package = root_path / "apps" / "desktop" / "package.json"
    if package.is_file():
        data = json.loads(package.read_text(encoding="utf-8"))
        if str(data.get("version") or "") != version:
            data["version"] = version
            package.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                               encoding="utf-8")
            written.append("apps/desktop/package.json")
    return written


def recent_commits(root=None, limit: int = 12) -> list[str]:
    try:
        result = subprocess.run(["git", "log", "--oneline", f"-{int(limit)}"], cwd=_root(root),
                                capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def check(root=None) -> dict:
    root_path = _root(root)
    issues: list[str] = []
    version = read_pyproject_version(root_path)
    package_version = read_package_version(root_path)
    if not version:
        issues.append("pyproject.toml version missing")
    elif not _SEMVER_RE.match(version):
        issues.append(f"pyproject.toml version not semver: {version!r}")
    if package_version and package_version != version:
        issues.append(f"apps/desktop/package.json version {package_version!r} != pyproject {version!r}")
    changelog = root_path / "docs" / "CHANGELOG.md"
    if not changelog.is_file():
        issues.append("docs/CHANGELOG.md missing")
    readme = root_path / "README.md"
    if readme.is_file():
        text = readme.read_text(encoding="utf-8")
        if "docs/CHANGELOG.md" not in text:
            issues.append("README.md does not link docs/CHANGELOG.md")
    return {"ok": not issues, "version": version, "package_version": package_version,
            "issues": issues}


def _insert_changelog(text: str, entry: str) -> str:
    marker = text.find("\n## ")
    if marker >= 0:
        return text[:marker + 1] + entry + text[marker + 1:]
    return text.rstrip() + "\n\n" + entry


def prepare(root, version: str, notes: str = "", date: str = "", dry_run: bool = False) -> dict:
    root_path = _root(root)
    version = str(version or "").strip()
    if not _SEMVER_RE.match(version):
        raise ValueError(f"version must be semver: {version!r}")
    previous = read_pyproject_version(root_path)
    day = str(date or datetime.date.today().isoformat())
    bullets = [line.strip() for line in str(notes or "").splitlines() if line.strip()]
    bullets = [line if line[0] in "-*#" else f"- {line}" for line in bullets]
    body = "\n".join(bullets) if bullets else "- release"
    entry = f"## {version} — {day}\n\n{body}\n\n"
    changelog = root_path / "docs" / "CHANGELOG.md"
    changed: list[str] = []
    if not dry_run:
        changed.extend(write_versions(root_path, version))
        existing = changelog.read_text(encoding="utf-8") if changelog.is_file() else "# CHANGELOG\n\n"
        changelog.parent.mkdir(parents=True, exist_ok=True)
        changelog.write_text(_insert_changelog(existing, entry), encoding="utf-8")
        changed.append("docs/CHANGELOG.md")
    return {"dry_run": bool(dry_run), "version": version, "previous": previous,
            "date": day, "notes": bullets, "files": changed,
            "entry": entry}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="fish_harness release helper")
    parser.add_argument("--check", action="store_true", help="verify version/changelog consistency")
    parser.add_argument("--version", default="", help="target version (semver)")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], default="")
    parser.add_argument("--notes", default="", help="changelog body lines")
    parser.add_argument("--notes-file", default="", help="read changelog body from file")
    parser.add_argument("--date", default="", help="YYYY-MM-DD (default today)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--tag", action="store_true",
                        help="commit the version files and create annotated tag v<version>")
    parser.add_argument("--root", default=str(ROOT))
    args = parser.parse_args(argv)
    if args.check:
        report = check(args.root)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    version = args.version.strip()
    if args.bump:
        version = bump_version(read_pyproject_version(args.root), args.bump)
    if not version:
        parser.error("one of --check, --version or --bump is required")
    notes = args.notes
    if args.notes_file:
        notes = pathlib.Path(args.notes_file).read_text(encoding="utf-8")
    if not notes:
        commits = recent_commits(args.root)
        notes = "\n".join(f"- {line}" for line in commits[:8]) if commits else ""
    try:
        report = prepare(args.root, version, notes=notes, date=args.date,
                         dry_run=bool(args.dry_run))
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1
    if args.tag and not args.dry_run:
        try:
            subprocess.run(["git", "add", "pyproject.toml", "apps/desktop/package.json",
                            "docs/CHANGELOG.md"], cwd=_root(args.root), check=True, timeout=30)
            subprocess.run(["git", "commit", "-m", f"chore(release): v{report['version']}"],
                           cwd=_root(args.root), check=True, timeout=30)
            subprocess.run(["git", "tag", "-a", f"v{report['version']}", "-m",
                            f"fish_harness v{report['version']}"],
                           cwd=_root(args.root), check=True, timeout=30)
            report["tagged"] = f"v{report['version']}"
        except subprocess.CalledProcessError as exc:
            print(json.dumps({"error": f"git step failed: {exc}"}, ensure_ascii=False), file=sys.stderr)
            return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
