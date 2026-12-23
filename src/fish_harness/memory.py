"""Bounded persistent memory: MEMORY.md + USER.md with hard char budgets.

Mirrors Hermes' semantics: a frozen snapshot is injected at session start,
writes are atomic batches (add/patch/remove) and exceeding the budget raises
instead of silently dropping entries.

Additional capabilities:
- scoped memory files per workspace/agent (``target="workspace"|"agent"``);
- optional per-entry provenance and TTL stored in a sidecar ``meta.json``;
  expired entries are filtered on read/snapshot and dropped on next write.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import time

SEP = "\n§\n"
FILES = {"memory": "MEMORY.md", "user": "USER.md"}


def _escape_entry(text: str) -> str:
    """Escape a line-leading section sign so entry text can never forge SEP."""
    return str(text).replace("\n§", "\n§§")


def _unescape_entry(text: str) -> str:
    return str(text).replace("\n§§", "\n§")


def _safe_name(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "default")).strip("-.")
    return (cleaned or "default")[:80]


class MemoryBudgetError(RuntimeError):
    pass


class MemoryStore:
    def __init__(self, home, budgets=None, workspace: str = "", agent: str = ""):
        self.home = pathlib.Path(home)
        self.dir = self.home / "memories"
        defaults = {"memory": 2200, "user": 1375, "workspace": 2200, "agent": 1375}
        defaults.update(dict(budgets or {}))
        self.budgets = defaults
        self.workspace = str(workspace or "")
        self.agent = str(agent or "")
        self._snapshot: str | None = None

    # -- paths / metadata -------------------------------------------------
    def _path(self, target: str) -> pathlib.Path:
        if target in FILES:
            return self.dir / FILES[target]
        if target == "workspace":
            return self.dir / "scopes" / f"workspace-{_safe_name(self.workspace)}.md"
        if target == "agent":
            return self.dir / "scopes" / f"agent-{_safe_name(self.agent)}.md"
        raise ValueError(f"unknown memory target: {target}")

    def _meta_path(self) -> pathlib.Path:
        return self.dir / "meta.json"

    def _load_meta(self) -> dict:
        path = self._meta_path()
        if not path.is_file():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save_meta(self, meta: dict) -> None:
        path = self._meta_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(meta, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)

    @staticmethod
    def _key(target: str, content: str) -> str:
        return hashlib.sha256((target + "\x00" + content).encode("utf-8")).hexdigest()[:24]

    def _raw_entries(self, target: str) -> list[str]:
        path = self._path(target)
        if not path.is_file():
            return []
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return []
        return [_unescape_entry(entry) for entry in text.split(SEP) if entry.strip()]

    def _active(self, target: str, meta: dict | None = None) -> list[str]:
        meta = self._load_meta() if meta is None else meta
        entries = self._raw_entries(target)
        now = time.time()
        out: list[str] = []
        for entry in entries:
            info = meta.get(self._key(target, entry))
            if isinstance(info, dict):
                expires = info.get("expires_at")
                if isinstance(expires, (int, float)) and expires > 0 and expires <= now:
                    continue
            out.append(entry)
        return out

    def _entries(self, target: str) -> list[str]:
        return self._active(target)

    # -- public API -------------------------------------------------------
    def read(self, target: str) -> str:
        return SEP.join(self._active(target))

    def metadata(self, target: str) -> list[dict]:
        """Return active entries with their provenance/TTL sidecar metadata."""
        meta = self._load_meta()
        now = time.time()
        rows = []
        for entry in self._raw_entries(target):
            key = self._key(target, entry)
            info = meta.get(key) if isinstance(meta.get(key), dict) else {}
            expires = info.get("expires_at")
            if isinstance(expires, (int, float)) and expires > 0 and expires <= now:
                continue
            rows.append({"content": entry, "source": info.get("source", ""),
                         "session_id": info.get("session_id", ""),
                         "created_at": info.get("created_at", 0.0),
                         "expires_at": expires})
        return rows

    def apply(self, target: str, operations: list[dict], *, source: str = "",
              session_id: str = "", ttl_days: float | None = None) -> dict:
        from .platform_utils import file_lock
        self._path(target)  # validate target before mutating anything
        self.dir.mkdir(parents=True, exist_ok=True)
        with file_lock(self.dir / "memory.lock"):
            return self._apply_locked(target, operations, source=source,
                                      session_id=session_id, ttl_days=ttl_days)

    def _apply_locked(self, target: str, operations: list[dict], *, source: str = "",
                      session_id: str = "", ttl_days: float | None = None) -> dict:
        meta = self._load_meta()
        now = time.time()
        raw_entries = self._raw_entries(target)
        entries = self._active(target, meta)
        # Drop metadata for expired/deleted entries of this target only; keep
        # other targets' provenance untouched.
        active_keys = {self._key(target, entry) for entry in entries}
        target_keys = {self._key(target, entry) for entry in raw_entries}
        for entry in raw_entries:
            if entry not in entries:
                meta.pop(self._key(target, entry), None)
        for key in list(meta):
            if key not in target_keys and key not in active_keys:
                continue
            info = meta.get(key)
            if isinstance(info, dict):
                expires = info.get("expires_at")
                if isinstance(expires, (int, float)) and expires > 0 and expires <= now:
                    meta.pop(key, None)
        for operation in operations or []:
            action = operation.get("action")
            content = str(operation.get("content") or "")
            old_text = str(operation.get("old_text") or "")
            op_source = str(operation.get("source") or source or "")
            op_session = str(operation.get("session_id") or session_id or "")
            op_ttl = operation.get("ttl_days", ttl_days)
            try:
                ttl_value = float(op_ttl) if op_ttl not in (None, "") else 0.0
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid ttl_days: {op_ttl!r}") from exc
            if action == "add":
                if not content.strip():
                    raise ValueError("add requires non-empty content")
                text = content.strip()
                entries.append(text)
                meta[self._key(target, text)] = {
                    "source": op_source, "session_id": op_session,
                    "created_at": now,
                    "expires_at": (now + ttl_value * 86400.0) if ttl_value > 0 else None,
                }
            elif action == "patch":
                if not old_text:
                    raise ValueError("patch requires old_text")
                for index, entry in enumerate(entries):
                    if old_text in entry:
                        old_key = self._key(target, entry)
                        new_entry = entry.replace(old_text, content, 1)
                        entries[index] = new_entry
                        previous = meta.pop(old_key, None) if isinstance(meta.get(old_key), dict) else None
                        info = dict(previous or {
                            "source": op_source, "session_id": op_session,
                            "created_at": now, "expires_at": None})
                        if op_source:
                            info["source"] = op_source
                        if op_session:
                            info["session_id"] = op_session
                        if ttl_value > 0:
                            info["expires_at"] = now + ttl_value * 86400.0
                        meta[self._key(target, new_entry)] = info
                        break
                else:
                    raise ValueError("patch old_text not found in memory")
            elif action == "remove":
                if not old_text:
                    raise ValueError("remove requires old_text")
                for index, entry in enumerate(entries):
                    if old_text in entry:
                        meta.pop(self._key(target, entry), None)
                        del entries[index]
                        break
                else:
                    raise ValueError("remove old_text not found in memory")
            else:
                raise ValueError(f"unknown memory action: {action}")
        text = SEP.join(_escape_entry(entry) for entry in entries)
        limit = int(self.budgets.get(target, 0) or 0)
        if limit and len(text) > limit:
            raise MemoryBudgetError(
                f"{target} memory full: {len(text)} > {limit} chars; remove or patch entries in the same batch")
        path = self._path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(text)
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
        self._save_meta(meta)
        return {"target": target, "entries": text, "current_chars": len(text), "limit": limit}

    def refresh(self) -> None:
        self._snapshot = None

    def snapshot(self) -> str:
        if self._snapshot is None:
            parts = []
            memory = self.read("memory").strip()
            user = self.read("user").strip()
            workspace = self.read("workspace").strip()
            agent = self.read("agent").strip()
            if memory:
                parts.append("## Memory\n" + memory)
            if user:
                parts.append("## User Profile\n" + user)
            if workspace:
                parts.append("## Workspace Memory\n" + workspace)
            if agent:
                parts.append("## Agent Memory\n" + agent)
            self._snapshot = "\n\n".join(parts)
        return self._snapshot
