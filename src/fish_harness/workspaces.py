"""Workspaces (projects) and their folder partitions backed by sqlite."""
from __future__ import annotations

import os
import pathlib
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _norm(path) -> str:
    return str(pathlib.Path(str(path)).expanduser().resolve())


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")
    return slug[:48] or "workspace"


class WorkspaceStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.db_path = self.home / "projects.db"
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        from .platform_utils import configure_sqlite
        configure_sqlite(self._conn)
        self._lock = threading.RLock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS workspaces (
                    id TEXT PRIMARY KEY,
                    slug TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    color TEXT DEFAULT '',
                    primary_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    archived INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS workspace_folders (
                    workspace_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    UNIQUE(workspace_id, path)
                );
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
                """
            )
            self._conn.commit()

    def _folders(self, workspace_id: str) -> list[str]:
        rows = self._conn.execute(
            "SELECT path FROM workspace_folders WHERE workspace_id=? ORDER BY path", (workspace_id,)
        ).fetchall()
        return [r["path"] for r in rows]

    def _to_dict(self, row) -> dict:
        return {
            "id": row["id"], "slug": row["slug"], "name": row["name"],
            "description": row["description"], "color": row["color"],
            "primary_path": row["primary_path"], "created_at": row["created_at"],
            "archived": bool(row["archived"]), "folders": self._folders(row["id"]),
        }

    def _unique_slug(self, base: str) -> str:
        candidate = base
        index = 2
        while self._conn.execute("SELECT 1 FROM workspaces WHERE slug=?", (candidate,)).fetchone():
            candidate = f"{base}-{index}"
            index += 1
        return candidate

    def create(self, name: str, path=".", slug: str | None = None, description: str = "",
               color: str = "") -> dict:
        if not str(name or "").strip():
            raise ValueError("workspace name required")
        slug_base = _slugify(slug or name)
        workspace_id = uuid.uuid4().hex[:8]
        with self._lock:
            unique = self._unique_slug(slug_base)
            self._conn.execute(
                "INSERT INTO workspaces (id, slug, name, description, color, primary_path, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (workspace_id, unique, name, description, color, _norm(path), _now()),
            )
            self._conn.commit()
        return self.require(workspace_id)

    def list(self, include_archived: bool = False) -> list[dict]:
        sql = "SELECT * FROM workspaces"
        if not include_archived:
            sql += " WHERE archived=0"
        sql += " ORDER BY created_at, id"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
        return [self._to_dict(r) for r in rows]

    def get(self, key: str):
        if not key:
            return None
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM workspaces WHERE id=? OR slug=?", (key, key)
            ).fetchone()
        return self._to_dict(row) if row else None

    def require(self, key: str) -> dict:
        ws = self.get(key)
        if ws is None:
            raise KeyError(f"unknown workspace: {key}")
        return ws

    @staticmethod
    def _under(target: str, root: str) -> bool:
        return target == root or target.startswith(root.rstrip(os.sep) + os.sep)

    def rename(self, key: str, name: str) -> dict:
        ws = self.require(key)
        clean = str(name or "").strip()
        if not clean:
            raise ValueError("workspace name required")
        with self._lock:
            self._conn.execute("UPDATE workspaces SET name=? WHERE id=?", (clean, ws["id"]))
            self._conn.commit()
        return self.require(ws["id"])

    def add_folder(self, key: str, path) -> dict:
        ws = self.require(key)
        folder = _norm(path)
        with self._lock:
            self._conn.execute(
                "INSERT OR IGNORE INTO workspace_folders (workspace_id, path) VALUES (?, ?)",
                (ws["id"], folder),
            )
            self._conn.commit()
        return self.require(ws["id"])

    def remove_folder(self, key: str, path) -> bool:
        ws = self.require(key)
        folder = _norm(path)
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM workspace_folders WHERE workspace_id=? AND path=?", (ws["id"], folder))
            self._conn.commit()
        return cur.rowcount > 0

    def folders(self, key: str) -> list[str]:
        return self.require(key)["folders"]

    def partitions(self, key: str | None = None) -> list[dict]:
        workspaces = [self.require(key)] if key else self.list()
        out: list[dict] = []
        for ws in workspaces:
            out.append({"workspace_id": ws["id"], "slug": ws["slug"], "path": ws["primary_path"],
                        "role": "primary"})
            for folder in ws["folders"]:
                out.append({"workspace_id": ws["id"], "slug": ws["slug"], "path": folder,
                            "role": "folder"})
        return out

    def resolve_path(self, path) -> dict | None:
        target = _norm(path)
        best = None
        best_len = -1
        for ws in self.list():
            roots = [ws["primary_path"], *ws["folders"]]
            for root in roots:
                if self._under(target, root) and len(root) > best_len:
                    best, best_len = ws, len(root)
        return best

    def set_active(self, key: str) -> dict:
        ws = self.require(key)
        with self._lock:
            self._conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('active_id', ?)",
                               (ws["id"],))
            self._conn.commit()
        return ws

    def get_active(self):
        with self._lock:
            row = self._conn.execute("SELECT value FROM meta WHERE key='active_id'").fetchone()
        if not row:
            return None
        ws = self.get(row["value"])
        if ws is None or ws["archived"]:
            return None
        return ws

    def clear_active(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM meta WHERE key='active_id'")
            self._conn.commit()

    def archive(self, key: str, archived: bool = True) -> bool:
        ws = self.require(key)
        with self._lock:
            self._conn.execute("UPDATE workspaces SET archived=? WHERE id=?",
                               (1 if archived else 0, ws["id"]))
            if archived:
                self._conn.execute("DELETE FROM meta WHERE key='active_id' AND value=?", (ws["id"],))
            self._conn.commit()
        return True

    def delete(self, key: str) -> bool:
        ws = self.get(key)
        if ws is None:
            return False
        with self._lock:
            self._conn.execute("DELETE FROM workspace_folders WHERE workspace_id=?", (ws["id"],))
            self._conn.execute("DELETE FROM workspaces WHERE id=?", (ws["id"],))
            self._conn.execute("DELETE FROM meta WHERE key='active_id' AND value=?", (ws["id"],))
            self._conn.commit()
        return True
