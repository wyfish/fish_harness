"""Profiles: each profile is a full, isolated fish home under ``<base>/profiles/<name>``."""
from __future__ import annotations

import os
import pathlib
import re
import shutil

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
SUBDIRS = ("sessions", "skills", "plugins", "cron", "agents", "gateway", "memories")


class ProfileManager:
    def __init__(self, base_home):
        self.base = pathlib.Path(base_home)
        self.profiles_dir = self.base / "profiles"
        self.active_file = self.base / "active_profile"

    def _path(self, name: str) -> pathlib.Path:
        if not NAME_RE.match(str(name or "")):
            raise ValueError(f"invalid profile name: {name!r}")
        if name == "default":
            raise ValueError("'default' is reserved for the base home")
        return self.profiles_dir / name

    def list(self) -> list[str]:
        names = ["default"]
        if self.profiles_dir.is_dir():
            names.extend(sorted(d.name for d in self.profiles_dir.iterdir() if d.is_dir()))
        return names

    def exists(self, name: str) -> bool:
        if name == "default":
            return True
        try:
            return self._path(name).is_dir()
        except ValueError:
            return False

    def home_for(self, name: str | None = None, must_exist: bool = True) -> pathlib.Path:
        name = name or "default"
        if name == "default":
            return self.base
        path = self._path(name)
        if must_exist and not path.is_dir():
            raise KeyError(f"unknown profile: {name}")
        return path

    def create(self, name: str, clone: bool = False, clone_skills: bool = False) -> pathlib.Path:
        path = self._path(name)
        if path.exists():
            raise FileExistsError(f"profile already exists: {name}")
        for sub in SUBDIRS:
            (path / sub).mkdir(parents=True, exist_ok=True)
        if clone and (self.base / "config.json").is_file():
            shutil.copy2(self.base / "config.json", path / "config.json")
        if clone_skills and (self.base / "skills").is_dir():
            target = path / "skills"
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(self.base / "skills", target)
        return path

    def use(self, name: str) -> str:
        self.home_for(name)  # must exist
        self.active_file.parent.mkdir(parents=True, exist_ok=True)
        self.active_file.write_text(name + "\n", encoding="utf-8")
        return name

    def current(self) -> str:
        if self.active_file.is_file():
            try:
                name = self.active_file.read_text(encoding="utf-8").strip()
            except OSError:
                return "default"
            if name and (name == "default" or self.exists(name)):
                return name
        return "default"

    def show(self, name: str | None = None) -> dict:
        name = name or self.current()
        if name != "default" and not NAME_RE.match(name):
            raise ValueError(f"invalid profile name: {name!r}")
        path = self.base if name == "default" else self.profiles_dir / name
        exists = path.is_dir()
        info = {
            "name": name,
            "home": str(path),
            "exists": exists,
            "active": name == self.current(),
            "config": (path / "config.json").is_file(),
            "sessions": 0, "skills": 0, "plugins": 0, "agents": 0, "cron_jobs": 0,
        }
        if exists:
            sessions = path / "sessions"
            info["sessions"] = len(list(sessions.glob("*.jsonl"))) if sessions.is_dir() else 0
            skills = path / "skills"
            info["skills"] = len(list(skills.glob("*/SKILL.md"))) if skills.is_dir() else 0
            plugins = path / "plugins"
            info["plugins"] = len([d for d in plugins.iterdir() if d.is_dir()]) if plugins.is_dir() else 0
            agents = path / "agents"
            info["agents"] = len(list(agents.glob("*/agent.json"))) if agents.is_dir() else 0
            jobs_file = path / "cron" / "jobs.json"
            if jobs_file.is_file():
                import json
                try:
                    info["cron_jobs"] = len((json.loads(jobs_file.read_text()).get("jobs") or {}))
                except (OSError, ValueError):
                    info["cron_jobs"] = 0
        return info

    def delete(self, name: str, force: bool = False) -> bool:
        if name == "default":
            raise ValueError("cannot delete the default profile")
        was_active = self.current() == name
        if was_active and not force:
            raise ValueError("cannot delete the active profile; switch profiles first or pass --force")
        path = self._path(name)
        if not path.exists():
            return False
        from .platform_utils import remove_tree
        remove_tree(path)
        if was_active:
            self.active_file.unlink(missing_ok=True)
        return True


def resolve_home(base_home=None, profile: str | None = None, env: dict | None = None):
    """Resolve (home_path, profile_name): flag > FISH_PROFILE > active_profile > default."""
    environ = os.environ if env is None else env
    base = pathlib.Path(base_home or environ.get("FISH_HARNESS_HOME")
                        or (pathlib.Path.home() / ".fish_harness"))
    name = profile or environ.get("FISH_PROFILE") or ""
    if not name:
        active = base / "active_profile"
        if active.is_file():
            try:
                name = active.read_text(encoding="utf-8").strip()
            except OSError:
                name = ""
    name = name or "default"
    if name == "default":
        return base, "default"
    manager = ProfileManager(base)
    return manager.home_for(name), name
