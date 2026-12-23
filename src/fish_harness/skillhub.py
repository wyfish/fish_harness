"""Skill hub: install/update/uninstall external skills safely, with lock ledger and taps."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import stat
import tempfile
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone

from .git_source import clone_git_source, is_git_source
from .skills import SkillLibrary, parse_frontmatter, render_skill

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_TAP_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
_MAX_FILES = 200
_MAX_TOTAL_BYTES = 5 * 1024 * 1024
_MAX_FILE_BYTES = 2 * 1024 * 1024
_PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _http_get(url: str, max_bytes: int = _MAX_TOTAL_BYTES, timeout: float = 15.0) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "fish_harness-skillhub"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"download exceeds {max_bytes} bytes")
    return data


def _hash_tree(root: pathlib.Path) -> tuple[list[str], str]:
    root = pathlib.Path(root)
    files: list[str] = []
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        files.append(rel)
        digest.update(rel.encode("utf-8") + b"\0" + file_hash.encode("ascii") + b"\n")
    return files, digest.hexdigest()



def safe_zip_extract(zip_path: pathlib.Path, dest: pathlib.Path) -> None:
    """Extract a zip safely: reject traversal, symlinks and oversized entries."""
    dest.mkdir(parents=True, exist_ok=True)
    dest_root = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > _MAX_FILES:
            raise ValueError("zip archive has too many entries")
        total = 0
        for info in infos:
            name = info.filename
            parts = pathlib.PurePosixPath(name).parts
            if name.startswith("/") or ".." in parts or ":" in name:
                raise ValueError(f"unsafe zip entry: {name!r}")
            mode = info.external_attr >> 16
            if mode and stat.S_ISLNK(mode):
                raise ValueError(f"zip entry is a symlink: {name!r}")
            if info.file_size > _MAX_FILE_BYTES:
                raise ValueError(f"zip entry too large: {name!r}")
            total += info.file_size
            if total > _MAX_TOTAL_BYTES:
                raise ValueError("zip archive too large")
            target = (dest / name).resolve()
            if target != dest_root and dest_root not in target.parents:
                raise ValueError(f"zip entry escapes destination: {name!r}")
            if info.is_dir() or name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            written = 0
            with zf.open(info) as source, open(target, "wb") as output:
                while True:
                    chunk = source.read(65536)
                    if not chunk:
                        break
                    written += len(chunk)
                    if written > _MAX_FILE_BYTES:
                        raise ValueError(f"zip entry too large: {name!r}")
                    output.write(chunk)



def copy_local_safe(source: pathlib.Path, dest: pathlib.Path) -> None:
    """Copy a local skill directory after rejecting symlinks and oversized trees."""
    if source.is_symlink():
        raise ValueError("source directory must not be a symlink")
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    total = 0
    for dirpath, dirnames, filenames in os.walk(source, followlinks=False):
        base = pathlib.Path(dirpath)
        for name in list(dirnames) + list(filenames):
            path = base / name
            if path.is_symlink():
                raise ValueError(f"symlink not allowed in skill source: {path}")
        for filename in filenames:
            path = base / filename
            size = path.stat().st_size
            count += 1
            total += size
            if count > _MAX_FILES or size > _MAX_FILE_BYTES or total > _MAX_TOTAL_BYTES:
                raise ValueError("skill source exceeds size limits")
            rel = path.relative_to(source)
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)



class SkillHub:
    def __init__(self, home, cwd=".", skills_root=None):
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.cwd = pathlib.Path(cwd)
        self.skills_root = pathlib.Path(skills_root) if skills_root is not None else self.home / "skills"
        self.skills_root.mkdir(parents=True, exist_ok=True)
        self.hub_dir = self.skills_root / ".hub"
        self.hub_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.hub_dir / "lock.json"
        self.taps_path = self.hub_dir / "taps.json"

    # -- persistence ------------------------------------------------------
    def _load(self, path: pathlib.Path, default: dict) -> dict:
        if not path.is_file():
            return default
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default
        return data if isinstance(data, dict) else default

    def _save(self, path: pathlib.Path, data: dict) -> None:
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, path)

    def _lock(self) -> dict:
        data = self._load(self.lock_path, {"installed": {}})
        data.setdefault("installed", {})
        return data

    def _save_lock(self, data: dict) -> None:
        self._save(self.lock_path, data)

    def library(self) -> SkillLibrary:
        roots = []
        for root in (self.cwd / "skills", self.cwd / ".fish_harness" / "skills", self.skills_root):
            try:
                resolved = root.resolve()
            except OSError:
                resolved = root
            if resolved not in [pathlib.Path(item).resolve() for item in roots]:
                roots.append(root)
        return SkillLibrary(roots)

    def list_installed(self) -> list[dict]:
        installed = self._lock()["installed"]
        out = []
        for name in sorted(installed):
            out.append({"name": name, **installed[name]})
        return out

    def skill_detail(self, name: str) -> dict | None:
        """Full progressive-disclosure detail for one skill (SKILL.md + files)."""
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError(f"invalid skill name: {name!r}")
        skill = self.library().get(name)
        if skill is None:
            return None
        root = skill.path.parent.resolve()
        files: list[dict] = []
        try:
            for path in sorted(root.rglob("*")):
                if path.is_symlink() or not path.is_file():
                    continue
                rel = path.relative_to(root).as_posix()
                if rel.startswith("."):
                    continue
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                files.append({"path": rel, "size": size})
                if len(files) >= 200:
                    break
        except OSError:
            files = []
        try:
            raw = skill.path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            raw = ""
        record = self._lock()["installed"].get(name, {})
        return {
            "name": skill.name,
            "description": skill.description,
            "path": str(skill.path),
            "root": str(root),
            "meta": skill.meta,
            "skill_md": raw[:200_000],
            "truncated": len(raw) > 200_000,
            "files": files,
            "source": record.get("source"),
            "version": record.get("version") or skill.meta.get("version") or "",
            "installed_at": record.get("installed_at"),
            "content_hash": record.get("content_hash"),
            "installed": bool(record),
        }

    def skill_file(self, name: str, relpath: str) -> dict:
        """Read one linked skill file (level 2) with path traversal protection."""
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError(f"invalid skill name: {name!r}")
        library = self.library()
        text = library.read_file(name, relpath)
        return {
            "name": name,
            "path": str(pathlib.Path(relpath).as_posix()),
            "content": text[:200_000],
            "truncated": len(text) > 200_000,
            "size": len(text.encode("utf-8")),
        }

    def _register_local(self, name: str, root: pathlib.Path) -> None:
        files, content_hash = _hash_tree(root)
        lock = self._lock()
        existing = lock["installed"].get(name) or {}
        lock["installed"][name] = {
            **existing,
            "source": existing.get("source") or "local",
            "identifier": existing.get("identifier") or "local",
            "install_path": f"skills/{name}" if root == self.skills_root / name else existing.get("install_path", f"skills/{name}"),
            "content_hash": content_hash,
            "files": files,
            "installed_at": existing.get("installed_at") or _now(),
            "version": existing.get("version") or "1.0.0",
            "trust": existing.get("trust") or "local",
            "updated_at": _now(),
        }
        self._save_lock(lock)

    def create_skill(self, name: str, description: str = "", body: str = "") -> dict:
        """Create a new local skill under the user's skill library."""
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError(f"invalid skill name: {name!r}")
        library = self.library()
        if library.get(name) is not None or (self.skills_root / name).exists():
            raise FileExistsError(f"skill already exists: {name}")
        text = render_skill(name, str(description or ""), str(body or ""))
        if len(text.encode("utf-8")) > _MAX_FILE_BYTES:
            raise ValueError("SKILL.md too large")
        if _PRIVATE_KEY_RE.search(text):
            raise ValueError("private key material found in skill file: SKILL.md")
        root = self.skills_root / name
        root.mkdir(parents=True, exist_ok=False)
        target = root / "SKILL.md"
        tmp = root / "SKILL.md.tmp"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, target)
        self._register_local(name, root)
        return self.skill_detail(name) or {"name": name}

    def save_skill(self, name: str, description: str | None = None, body: str | None = None) -> dict:
        """Update an existing skill's SKILL.md in place (local, project or installed)."""
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ValueError(f"invalid skill name: {name!r}")
        skill = self.library().get(name)
        if skill is None:
            raise KeyError(f"unknown skill: {name}")
        root = skill.path.parent.resolve()
        if skill.path.is_symlink():
            raise ValueError("symlink skill file not allowed")
        desc = skill.description if description is None else str(description)
        content = skill.body if body is None else str(body)
        text = render_skill(name, desc, content, extra={k: v for k, v in (skill.meta or {}).items() if k not in ("name", "description")})
        if len(text.encode("utf-8")) > _MAX_FILE_BYTES:
            raise ValueError("SKILL.md too large")
        if _PRIVATE_KEY_RE.search(text):
            raise ValueError("private key material found in skill file: SKILL.md")
        tmp = root / "SKILL.md.tmp"
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, skill.path)
        # Refresh lock ledger for installed/edited skills so audit stays green.
        if name in self._lock()["installed"]:
            self._register_local(name, root)
        return self.skill_detail(name) or {"name": name}

    # -- source fetching --------------------------------------------------
    def _safe_zip_extract(self, zip_path: pathlib.Path, dest: pathlib.Path) -> None:
        safe_zip_extract(zip_path, dest)

    def _copy_local_safe(self, source: pathlib.Path, dest: pathlib.Path) -> None:
        copy_local_safe(source, dest)

    @staticmethod
    def _find_skill_root(root: pathlib.Path) -> pathlib.Path:
        if (root / "SKILL.md").is_file():
            return root
        children = [d for d in sorted(root.iterdir()) if d.is_dir() and (d / "SKILL.md").is_file()]
        if len(children) == 1:
            return children[0]
        matches = sorted(root.rglob("SKILL.md"))
        if len(matches) == 1:
            return matches[0].parent
        raise ValueError("no unique SKILL.md found in skill source")

    def _guard_scan(self, root: pathlib.Path) -> None:
        for path in root.rglob("*"):
            if path.is_symlink():
                raise ValueError(f"symlink not allowed in skill: {path}")
            if not path.is_file():
                continue
            if path.name == ".env" or path.suffix.lower() in (".pem", ".key", ".p12"):
                raise ValueError(f"sensitive file not allowed in skill: {path.name}")
            if path.stat().st_size > _MAX_FILE_BYTES:
                raise ValueError(f"skill file too large: {path.name}")
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if _PRIVATE_KEY_RE.search(text):
                raise ValueError(f"private key material found in skill file: {path.name}")

    def _fetch(self, source: str, staging: pathlib.Path) -> pathlib.Path:
        source = str(source)
        if source.startswith("tap:"):
            raise ValueError("tap sources must be installed with install_from_tap()")
        if is_git_source(source):
            return self._find_skill_root(clone_git_source(source, staging / "git"))
        if source.startswith("http://") or source.startswith("https://"):
            data = _http_get(source)
            leaf = pathlib.PurePosixPath(urllib.parse.urlparse(source).path).name or "skill"
            if leaf.endswith(".zip"):
                archive = staging / "download.zip"
                archive.write_bytes(data)
                extracted = staging / "extracted"
                self._safe_zip_extract(archive, extracted)
                return self._find_skill_root(extracted)
            root = staging / "root"
            root.mkdir(parents=True, exist_ok=True)
            (root / "SKILL.md").write_bytes(data)
            return root
        path = pathlib.Path(source).expanduser()
        if not path.is_absolute():
            path = (pathlib.Path.cwd() / path)
        if path.is_dir():
            dest = staging / "root"
            self._copy_local_safe(path, dest)
            return self._find_skill_root(dest)
        if path.is_file() and path.suffix.lower() == ".zip":
            extracted = staging / "extracted"
            self._safe_zip_extract(path, extracted)
            return self._find_skill_root(extracted)
        raise ValueError(f"unsupported skill source: {source}")

    # -- install lifecycle -----------------------------------------------
    def install(self, source: str, name: str | None = None, force: bool = False) -> dict:
        cache = self.home / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        staging = pathlib.Path(tempfile.mkdtemp(prefix="skill-", dir=str(cache)))
        try:
            root = self._fetch(source, staging)
            self._guard_scan(root)
            skill_md = root / "SKILL.md"
            if not skill_md.is_file():
                raise ValueError("SKILL.md missing")
            meta, _body = parse_frontmatter(skill_md.read_text(encoding="utf-8", errors="replace"))
            chosen = name or meta.get("name") or root.name
            if not _NAME_RE.match(str(chosen or "")):
                raise ValueError(f"invalid skill name: {chosen!r}")
            target = self.skills_root / chosen
            if target.exists():
                if not force:
                    raise FileExistsError(f"skill already installed: {chosen}")
                shutil.rmtree(target)
            shutil.copytree(root, target)
            files, content_hash = _hash_tree(target)
            record = {
                "name": chosen, "source": str(source), "identifier": str(source),
                "install_path": f"skills/{chosen}", "content_hash": content_hash,
                "files": files, "installed_at": _now(),
                "version": str(meta.get("version", "")), "trust": "installed",
            }
            lock = self._lock()
            lock["installed"][chosen] = {k: v for k, v in record.items() if k != "name"}
            self._save_lock(lock)
            return record
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def update(self, name: str | None = None) -> list:
        lock = self._lock()["installed"]
        names = [name] if name else sorted(lock)
        results = []
        for entry in names:
            rec = lock.get(entry)
            if rec is None:
                raise KeyError(f"skill not installed: {entry}")
            source = str(rec.get("source") or rec.get("identifier") or "")
            if source.startswith("tap:"):
                _prefix, tap, skill = source.split(":", 2)
                results.append(self.install_from_tap(tap, skill, force=True))
            else:
                if not source:
                    raise ValueError(f"no stored source for skill: {entry}")
                results.append(self.install(source, name=entry, force=True))
        return results

    def uninstall(self, name: str) -> bool:
        if not isinstance(name, str) or not _NAME_RE.match(name):
            return False
        lock = self._lock()
        record = lock["installed"].pop(name, None)
        target = self.skills_root / name
        existed = target.is_dir()
        if target.is_dir():
            shutil.rmtree(target)
        if record is not None or existed:
            self._save_lock(lock)
            return True
        return False

    def audit(self) -> dict:
        installed = self._lock()["installed"]
        mismatched: list[str] = []
        missing_files: list[str] = []
        missing_skill: list[str] = []
        for name, rec in sorted(installed.items()):
            directory = self.home / rec.get("install_path", f"skills/{name}")
            if not directory.is_dir():
                missing_skill.append(name)
                continue
            for rel in rec.get("files") or []:
                if not (directory / rel).is_file():
                    missing_files.append(f"{name}:{rel}")
            try:
                _files, digest = _hash_tree(directory)
            except OSError:
                mismatched.append(name)
                continue
            if digest != rec.get("content_hash"):
                mismatched.append(name)
        return {"ok": not (mismatched or missing_files or missing_skill), "checked": len(installed),
                "mismatched": mismatched, "missing_files": missing_files, "missing_skill": missing_skill}

    # -- taps (external skill indexes) -----------------------------------
    def _load_taps(self) -> dict:
        data = self._load(self.taps_path, {"taps": {}})
        data.setdefault("taps", {})
        return data

    def tap_add(self, name: str, location: str) -> dict:
        if not _TAP_NAME_RE.match(str(name or "")):
            raise ValueError(f"invalid tap name: {name!r}")
        location = str(location)
        if not (location.startswith("http://") or location.startswith("https://")):
            path = pathlib.Path(location).expanduser()
            if not path.is_absolute():
                path = pathlib.Path.cwd() / path
            if not path.exists():
                raise ValueError(f"tap location not found: {location}")
            location = str(path.resolve())
            kind = "local"
        else:
            kind = "http"
        data = self._load_taps()
        data["taps"][name] = {"location": location, "kind": kind, "added_at": _now()}
        self._save(self.taps_path, data)
        return data["taps"][name]

    def tap_remove(self, name: str) -> bool:
        data = self._load_taps()
        removed = data["taps"].pop(name, None) is not None
        if removed:
            self._save(self.taps_path, data)
        return removed

    def tap_list(self) -> dict:
        return self._load_taps()["taps"]

    def _tap_index(self, tap: str) -> list[dict]:
        taps = self._load_taps()["taps"]
        if tap not in taps:
            raise KeyError(f"unknown tap: {tap}")
        entry = taps[tap]
        location = entry["location"]
        if entry.get("kind") == "http":
            data = json.loads(_http_get(location).decode("utf-8"))
            items = data.get("skills") if isinstance(data, dict) else None
            out = []
            for item in items or []:
                if isinstance(item, dict) and item.get("url"):
                    out.append(item)
            return out
        base = pathlib.Path(location)
        index_path = base / "index.json" if base.is_dir() else base
        data = json.loads(index_path.read_text(encoding="utf-8"))
        items = data.get("skills") if isinstance(data, dict) else None
        base_dir = index_path.parent
        out = []
        for item in items or []:
            if not isinstance(item, dict) or not item.get("name"):
                continue
            resolved = dict(item)
            if item.get("url"):
                resolved["source"] = item["url"]
            else:
                rel = item.get("path") or item["name"]
                resolved["source"] = str((base_dir / rel).resolve())
            out.append(resolved)
        return out

    @staticmethod
    def _search_skill_content(skill, needle: str) -> tuple[str, str]:
        root = skill.path.parent
        try:
            candidates = sorted(p for p in root.rglob("*") if p.is_file() and not p.is_symlink())
        except OSError:
            candidates = []
        for path in candidates[:200]:
            try:
                if path.stat().st_size > 512 * 1024:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            low = text.lower()
            idx = low.find(needle)
            if idx < 0:
                continue
            rel = "SKILL.md" if path == skill.path else path.relative_to(root).as_posix()
            start = max(0, idx - 60)
            end = min(len(text), idx + len(needle) + 120)
            snippet = text[start:end].replace("\n", " ").strip()
            return rel, snippet
        return "", ""

    def search(self, query: str = "", include_taps: bool = True) -> list[dict]:
        needle = str(query or "").strip().lower()
        results: list[dict] = []
        library = self.library()
        installed = {rec["name"]: rec for rec in self.list_installed()}
        names = sorted(set(installed) | {row["name"] for row in library.list()})
        for name in names:
            skill = library.get(name)
            rec = installed.get(name, {})
            description = skill.description if skill else ""
            match = ""
            snippet = ""
            if not needle:
                match = "name"
            elif needle in name.lower():
                match = "name"
                snippet = description
            elif needle in description.lower():
                match = "description"
                snippet = description
            elif skill is not None:
                rel, snippet = self._search_skill_content(skill, needle)
                if rel:
                    match = f"content:{rel} · {snippet}"
            if match:
                row = {"name": name, "description": description,
                       "source": "installed" if name in installed else "local",
                       "version": rec.get("version", "") or (skill.meta.get("version", "") if skill else ""),
                       "match": match, "snippet": snippet}
                results.append(row)
        if include_taps:
            for tap in sorted(self.tap_list()):
                try:
                    items = self._tap_index(tap)
                except (OSError, ValueError, KeyError):
                    continue
                for item in items:
                    name = str(item.get("name"))
                    description = str(item.get("description", ""))
                    if not needle or needle in name.lower() or needle in description.lower():
                        results.append({"name": name, "description": description,
                                        "source": tap, "version": item.get("version", ""),
                                        "match": "name" if needle in name.lower() else "description",
                                        "snippet": description})
        return results

    def install_from_tap(self, tap: str, skill: str, force: bool = False) -> dict:
        items = self._tap_index(tap)
        item = next((i for i in items if i.get("name") == skill), None)
        if item is None:
            raise KeyError(f"skill '{skill}' not found in tap '{tap}'")
        record = self.install(item["source"], name=skill, force=force)
        lock = self._lock()
        lock["installed"][skill]["source"] = f"tap:{tap}:{skill}"
        lock["installed"][skill]["tap"] = tap
        lock["installed"][skill]["identifier"] = item["source"]
        self._save_lock(lock)
        record["source"] = f"tap:{tap}:{skill}"
        return record
