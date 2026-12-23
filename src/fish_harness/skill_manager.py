"""Project-level skill management: `<project>/skills` directory + registry.

Layout (Hermes-compatible SKILL.md format)::

    <project>/skills/
      README.md            # how the directory is managed
      registry.json        # machine registry (packs, skills, hashes, sources)
      INDEX.md             # generated human-readable index
      <skill>/SKILL.md     # standalone skill
      <pack>/SKILL.md      # skill pack root (optional)
      <pack>/<skill>/SKILL.md

All writes (create / install / sync-pack / remove) go through this manager so
the registry stays accurate. Installs reuse ``SkillHub`` safety checks (zip
traversal, symlinks, private keys, size limits) targeting the project directory.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import typing
from datetime import datetime, timezone

from .skills import SkillLibrary, parse_frontmatter, render_skill
from .skillhub import SkillHub, _hash_tree

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_PRIVATE_KEY_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----\s*\n[A-Za-z0-9+/=\s]{32,}\n?-----END [A-Z ]*PRIVATE KEY-----")
PACK_EXCLUDES = {".git", ".hermes", ".state", "__pycache__", ".pytest_cache",
                 ".venv", "node_modules", "dist", "build"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _file_sha256(path: pathlib.Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return ""


class ProjectSkillManager:
    """Manage a project's ``skills/`` directory (list/create/install/verify/index)."""

    def __init__(self, project_root=".", home=None):
        self.root = pathlib.Path(project_root).resolve()
        self.skills_dir = self.root / "skills"
        self.registry_path = self.skills_dir / "registry.json"
        self.index_path = self.skills_dir / "INDEX.md"
        self.home = pathlib.Path(home).resolve() if home else pathlib.Path.home() / ".fish_harness"
        self.hub = SkillHub(self.home, self.root, skills_root=self.skills_dir)

    # -- registry ---------------------------------------------------------
    def _load_registry(self) -> dict:
        if not self.registry_path.is_file():
            return {"version": 1, "updated_at": "", "packs": {}, "skills": {}}
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"version": 1, "updated_at": "", "packs": {}, "skills": {}}
        if not isinstance(data, dict):
            return {"version": 1, "updated_at": "", "packs": {}, "skills": {}}
        data.setdefault("version", 1)
        data.setdefault("packs", {})
        data.setdefault("skills", {})
        return data

    def _save_registry(self, registry: dict) -> None:
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        registry["updated_at"] = _now()
        tmp = self.registry_path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(registry, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                       encoding="utf-8")
        os.replace(tmp, self.registry_path)

    def _rel(self, path: pathlib.Path) -> str:
        try:
            return path.resolve().relative_to(self.skills_dir.resolve()).as_posix()
        except (OSError, ValueError):
            return str(path)

    def _pack_for(self, registry: dict, rel_path: str) -> str:
        packs = registry.get("packs") or {}
        if rel_path in packs:
            return rel_path
        parts = pathlib.PurePosixPath(rel_path).parts
        if len(parts) >= 2 and parts[0] in packs:
            return parts[0]
        return ""

    # -- query ------------------------------------------------------------
    def library(self) -> SkillLibrary:
        return SkillLibrary([self.skills_dir])

    def list(self) -> typing.List[dict]:
        registry = self._load_registry()
        rows = []
        for entry in self.library().list():
            skill_path = pathlib.Path(entry["path"])
            rel = self._rel(skill_path.parent)
            saved = (registry.get("skills") or {}).get(entry["name"]) or {}
            rows.append({
                "name": entry["name"],
                "description": entry["description"],
                "path": rel,
                "pack": self._pack_for(registry, rel),
                "source": saved.get("source", ""),
                "version": saved.get("version", ""),
                "sha256": _file_sha256(skill_path),
            })
        return rows

    # -- mutations --------------------------------------------------------
    def create(self, name: str, description: str = "", body: str = "") -> dict:
        record = self.hub.create_skill(name, description, body)
        registry = self._load_registry()
        registry["skills"][name] = {
            "name": name, "path": f"{name}/SKILL.md", "pack": "",
            "source": "created", "version": "1.0.0",
            "sha256": _file_sha256(self.skills_dir / name / "SKILL.md"),
            "installed_at": _now(), "updated_at": _now(),
        }
        self._save_registry(registry)
        return record

    def install(self, source: str, name: str | None = None, force: bool = False) -> dict:
        record = self.hub.install(source, name=name, force=force)
        registry = self._load_registry()
        chosen = str(record.get("name", ""))
        source_path = ""
        try:
            candidate = pathlib.Path(str(source)).expanduser()
            if candidate.exists():
                source_path = str(candidate.resolve())
        except OSError:
            source_path = ""
        registry["skills"][chosen] = {
            "name": chosen, "path": f"{chosen}/SKILL.md", "pack": "",
            "source": str(record.get("source") or source), "source_path": source_path,
            "version": str(record.get("version", "")),
            "sha256": _file_sha256(self.skills_dir / chosen / "SKILL.md"),
            "installed_at": record.get("installed_at") or _now(),
            "updated_at": _now(),
            "content_hash": record.get("content_hash", ""),
        }
        self._save_registry(registry)
        return record

    def remove(self, name: str, force: bool = False) -> bool:
        skill = self.library().get(name)
        if skill is None:
            return False
        skill_dir = skill.path.parent.resolve()
        try:
            rel = skill_dir.relative_to(self.skills_dir.resolve())
        except ValueError:
            raise ValueError(f"refusing to remove outside skills dir: {skill_dir}")
        parts = rel.parts
        registry = self._load_registry()
        if len(parts) == 1:
            if name in (registry.get("packs") or {}) and not force:
                raise ValueError(f"{name} is a migrated pack; pass force=True to delete it")
            target = self.skills_dir / parts[0]
        elif parts[0] in (registry.get("packs") or {}) and len(parts) == 2:
            if not force:
                raise ValueError(f"{name} belongs to pack '{parts[0]}'; pass force=True to delete it")
            target = self.skills_dir / parts[0] / parts[1]
        else:
            target = skill_dir
        shutil.rmtree(target)
        removed_rel = self._rel(target)
        for key in [k for k, v in registry["skills"].items()
                    if v.get("path", "").startswith(removed_rel + "/")]:
            registry["skills"].pop(key, None)
        if len(parts) == 1:
            registry["packs"].pop(parts[0], None)
        self._save_registry(registry)
        return True

    def _pack_files(self, root: pathlib.Path, excludes: set[str]) -> dict[str, str]:
        files: dict[str, str] = {}
        if not root.is_dir():
            return files
        for base, dirs, names in os.walk(root, followlinks=False):
            dirs[:] = sorted(d for d in dirs if d not in excludes)
            p = pathlib.Path(base)
            for entry in list(dirs) + list(names):
                if (p / entry).is_symlink():
                    raise ValueError(f"symlink not allowed in pack source: {entry}")
            for fname in sorted(names):
                if fname in excludes:
                    continue
                path = p / fname
                files[path.relative_to(root).as_posix()] = _file_sha256(path)
        return files

    def diff_pack(self, source, name: str, excludes: set[str] | None = None) -> dict:
        """Compare a pack source directory against the installed ``skills/<name>``."""
        source_dir = pathlib.Path(source).expanduser().resolve()
        if not source_dir.is_dir():
            raise ValueError(f"pack source is not a directory: {source_dir}")
        if not _NAME_RE.match(name):
            raise ValueError(f"invalid pack name: {name!r}")
        skip = set(PACK_EXCLUDES) | set(excludes or ())
        src = self._pack_files(source_dir, skip)
        target = self.skills_dir / name
        dst = self._pack_files(target, skip) if target.is_dir() else {}
        added = sorted(rel for rel in src if rel not in dst)
        removed = sorted(rel for rel in dst if rel not in src)
        changed = sorted(rel for rel in src if rel in dst and src[rel] != dst[rel])
        unchanged = sum(1 for rel in src if rel in dst and src[rel] == dst[rel])
        return {
            "added": added[:50], "removed": removed[:50], "changed": changed[:50],
            "counts": {"added": len(added), "removed": len(removed),
                       "changed": len(changed), "unchanged": unchanged},
        }

    def update(self, name: str) -> dict:
        """Re-sync a pack or re-install a skill from its recorded source."""
        registry = self._load_registry()
        packs = registry.get("packs") or {}
        if name in packs:
            pack = packs[name]
            source = str(pack.get("source_path") or "")
            if not source or not pathlib.Path(source).expanduser().is_dir():
                raise ValueError(f"pack '{name}' has no local source path to update from")
            record = self.sync_pack(source, name, source_label=str(pack.get("source") or source),
                                    force=True)
            self.index()
            return {"kind": "pack", **record}
        info = (registry.get("skills") or {}).get(name)
        if not info:
            raise KeyError(f"unknown skill: {name}")
        source = str(info.get("source") or "")
        if not source or source == "created":
            raise ValueError(f"skill '{name}' has no update source (created locally)")
        source_path = str(info.get("source_path") or "")
        candidate = source_path if source_path and pathlib.Path(source_path).exists() else source
        record = self.install(candidate, name=name, force=True)
        self.index()
        return {"kind": "skill", **record}

    def sync_pack(self, source, name: str, source_label: str = "",
                  excludes: set[str] | None = None, force: bool = False,
                  dry_run: bool = False) -> dict:
        """Copy a whole skill pack directory into ``skills/<name>`` and register it."""
        source_dir = pathlib.Path(source).expanduser().resolve()
        if not source_dir.is_dir():
            raise ValueError(f"pack source is not a directory: {source_dir}")
        if not _NAME_RE.match(name):
            raise ValueError(f"invalid pack name: {name!r}")
        target = self.skills_dir / name
        if source_dir == target:
            raise ValueError("pack source and target are the same directory")
        if target.exists() and not force:
            raise FileExistsError(f"pack already exists: {name} (pass force=True to sync)")
        skip = set(PACK_EXCLUDES) | set(excludes or ())
        diff = self.diff_pack(source_dir, name, excludes=excludes)
        if dry_run:
            return {"dry_run": True, "name": name, "path": str(target),
                    "exists": target.exists(), "diff": diff}
        staging = self.skills_dir / f".{name}.staging"
        if staging.exists():
            shutil.rmtree(staging)
        shutil.copytree(source_dir, staging, symlinks=False,
                        ignore=shutil.ignore_patterns(*sorted(skip)))
        if target.exists():
            shutil.rmtree(target)
        os.replace(staging, target)
        files, tree_hash = _hash_tree(target)
        meta, _body = parse_frontmatter((target / "SKILL.md").read_text(
            encoding="utf-8", errors="replace")) if (target / "SKILL.md").is_file() else ({}, "")
        registry = self._load_registry()
        registry["packs"][name] = {
            "name": name, "path": name, "source": source_label or str(source_dir),
            "source_path": str(source_dir),
            "version": str(meta.get("version", "")), "files": len(files),
            "tree_sha256": tree_hash, "synced_at": _now(),
        }
        # Register every discovered skill contained in the pack.
        for entry in self.library().list():
            skill_path = pathlib.Path(entry["path"])
            rel = self._rel(skill_path.parent)
            if rel != name and not rel.startswith(name + "/"):
                continue
            registry["skills"][entry["name"]] = {
                "name": entry["name"], "path": self._rel(skill_path), "pack": name,
                "source": source_label or str(source_dir),
                "version": str(meta.get("version", "")),
                "sha256": _file_sha256(skill_path), "updated_at": _now(),
            }
        self._save_registry(registry)
        return {"name": name, "path": str(target), "files": len(files),
                "tree_sha256": tree_hash, "version": str(meta.get("version", "")),
                "diff": diff,
                "skills": sum(1 for v in registry["skills"].values() if v.get("pack") == name)}

    # -- verification / index --------------------------------------------
    def verify(self, hashes: bool = False, strict: bool = False) -> dict:
        issues: list[dict] = []
        registry = self._load_registry()
        seen: dict[str, str] = {}
        count = 0
        if not self.skills_dir.is_dir():
            return {"ok": False, "skills": 0, "issues": [{"path": "skills", "issue": "missing"}],
                    "unregistered": []}
        for path in sorted(self.skills_dir.rglob("SKILL.md")):
            count += 1
            rel = self._rel(path)
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError as exc:
                issues.append({"path": rel, "issue": f"unreadable: {exc}"})
                continue
            meta, _body = parse_frontmatter(text)
            name = str(meta.get("name") or path.parent.name)
            if not _NAME_RE.match(name):
                issues.append({"path": rel, "issue": f"invalid skill name: {name!r}"})
            if not str(meta.get("description") or "").strip():
                issues.append({"path": rel, "issue": "missing description"})
            if name in seen:
                issues.append({"path": rel, "issue": f"duplicate skill name (also {seen[name]})"})
            seen[name] = rel
        for path in sorted(p for p in self.skills_dir.rglob("*") if p.is_file()):
            rel = self._rel(path)
            if path.is_symlink():
                issues.append({"path": rel, "issue": "symlink not allowed"})
                continue
            if path.name == ".env" or path.suffix.lower() in (".pem", ".key", ".p12"):
                issues.append({"path": rel, "issue": "sensitive file not allowed"})
            elif path.suffix.lower() not in (".png", ".jpg", ".gif", ".zip", ".gz", ".whl"):
                try:
                    text = path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    text = ""
                if _PRIVATE_KEY_BLOCK_RE.search(text):
                    issues.append({"path": rel, "issue": "private key material"})
        unregistered: list[str] = []
        for name, info in sorted((registry.get("skills") or {}).items()):
            target = self.skills_dir / str(info.get("path", ""))
            if not target.is_file():
                issues.append({"path": str(info.get("path", name)), "issue": "registry entry missing on disk"})
                continue
            expected = str(info.get("sha256") or "")
            if hashes and expected and _file_sha256(target) != expected:
                issues.append({"path": str(info.get("path", name)), "issue": "sha256 mismatch"})
        if hashes:
            for pack_name, pack in sorted((registry.get("packs") or {}).items()):
                target = self.skills_dir / str(pack.get("path", pack_name))
                if not target.is_dir():
                    continue
                _files, tree_hash = _hash_tree(target)
                if pack.get("tree_sha256") and tree_hash != pack.get("tree_sha256"):
                    issues.append({"path": str(pack.get("path", pack_name)),
                                   "issue": "pack tree sha256 mismatch"})
        for name in sorted(seen):
            if name not in (registry.get("skills") or {}):
                unregistered.append(name)
                if strict:
                    issues.append({"path": name,
                                   "issue": "unregistered skill (present on disk, missing from registry)"})
        return {"ok": not issues, "skills": count, "issues": issues,
                "unregistered": unregistered}

    def index(self) -> pathlib.Path:
        rows = self.list()
        registry = self._load_registry()
        lines = ["# Project skills index", "",
                 f"Generated: {_now()} · skills: {len(rows)} · "
                 f"packs: {len(registry.get('packs') or {})}", "",
                 "Managed by `scripts/manage_skills.py` (or `fish skills --project ...`). "
                 "SKILL.md frontmatter is canonical; registry.json is machine metadata.", ""]
        packs: dict[str, list[dict]] = {}
        standalone: list[dict] = []
        for row in rows:
            (packs.setdefault(row["pack"], []) if row["pack"] else standalone).append(row)
        if standalone:
            lines += ["## Standalone", ""]
            for row in sorted(standalone, key=lambda r: r["name"]):
                lines.append(f"- **{row['name']}** — {row['description']} (`{row['path']}/`)")
            lines.append("")
        for pack_name in sorted(packs):
            pack = (registry.get("packs") or {}).get(pack_name, {})
            lines += [f"## Pack: {pack_name} ({len(packs[pack_name])} skills)", ""]
            if pack:
                lines.append(f"source: `{pack.get('source', '')}` · version: `{pack.get('version', '')}` "
                             f"· files: {pack.get('files', '')} · sha256: `{str(pack.get('tree_sha256', ''))[:16]}`")
                lines.append("")
            for row in sorted(packs[pack_name], key=lambda r: r["name"]):
                lines.append(f"- **{row['name']}** — {row['description']} (`{row['path']}/`)")
            lines.append("")
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.index_path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text("\n".join(lines), encoding="utf-8")
        os.replace(tmp, self.index_path)
        return self.index_path

    def ensure_scaffold(self) -> pathlib.Path:
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        return self.skills_dir

    def render_skill_preview(self, name: str, description: str, body: str) -> str:
        return render_skill(name, description, body)
