"""Explicit project trust store for project-level hooks and plugins.

Project files under ``.fish_harness/`` are untrusted by default. Trusting a
project writes its resolved path to ``<home>/trusted_projects.json`` (0600).
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile


def _path(home) -> pathlib.Path:
    return pathlib.Path(home) / "trusted_projects.json"


def _resolve(root) -> str:
    try:
        return str(pathlib.Path(root).expanduser().resolve())
    except OSError:
        return str(pathlib.Path(root).expanduser().absolute())


def load_trusted(home) -> list[str]:
    path = _path(home)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    items = data.get("projects") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return []
    return [str(item) for item in items if isinstance(item, str)]


def _save(home, projects: list[str]) -> None:
    path = _path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="trusted-", suffix=".json", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump({"projects": projects}, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def is_project_trusted(home, root) -> bool:
    return _resolve(root) in load_trusted(home)


def trust_project(home, root) -> list[str]:
    projects = load_trusted(home)
    target = _resolve(root)
    if target not in projects:
        projects.append(target)
    _save(home, projects)
    return projects


def revoke_project(home, root) -> list[str]:
    projects = [item for item in load_trusted(home) if item != _resolve(root)]
    _save(home, projects)
    return projects
