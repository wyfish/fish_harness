"""Conversation index over append-only session logs (list/rename/pin/archive/search/stats)."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import threading
from datetime import datetime, timezone

from .session import SessionStore
from .platform_utils import configure_sqlite


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationIndex:
    def __init__(self, home, sessions: SessionStore | None = None):
        self.home = pathlib.Path(home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.sessions = sessions or SessionStore(self.home / "sessions")
        self.db_path = self.home / "sessions.db"
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        configure_sqlite(self._conn)
        self._lock = threading.RLock()
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    title TEXT DEFAULT '',
                    title_source TEXT DEFAULT 'default',
                    source TEXT DEFAULT 'cli',
                    agent TEXT,
                    workspace_id TEXT,
                    model TEXT,
                    provider TEXT,
                    reasoning_effort TEXT,
                    cwd TEXT,
                    parent_id TEXT,
                    created_at TEXT,
                    updated_at TEXT,
                    message_count INTEGER DEFAULT 0,
                    pinned INTEGER DEFAULT 0,
                    archived INTEGER DEFAULT 0,
                    unread INTEGER DEFAULT 0,
                    color TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    ts TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
                CREATE TABLE IF NOT EXISTS session_files (
                    session_id TEXT PRIMARY KEY,
                    signature TEXT
                );
                """
            )
            self._conn.commit()
            columns = {row["name"] for row in self._conn.execute("PRAGMA table_info(conversations)").fetchall()}
            for column, ddl in (("reasoning_effort", "TEXT"), ("unread", "INTEGER DEFAULT 0"),
                                ("color", "TEXT")):
                if column not in columns:
                    try:
                        self._conn.execute(f"ALTER TABLE conversations ADD COLUMN {column} {ddl}")
                        self._conn.commit()
                    except sqlite3.OperationalError:
                        pass
            self._fts = False
            try:
                existing_fts = self._conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='messages_fts'").fetchone()
                self._conn.executescript(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                        session_id UNINDEXED, seq UNINDEXED, role UNINDEXED, content,
                        tokenize='trigram');
                    CREATE TRIGGER IF NOT EXISTS messages_fts_ai AFTER INSERT ON messages BEGIN
                        INSERT INTO messages_fts(rowid, session_id, seq, role, content)
                        VALUES (new.rowid, new.session_id, new.seq, new.role, new.content);
                    END;
                    CREATE TRIGGER IF NOT EXISTS messages_fts_ad AFTER DELETE ON messages BEGIN
                        DELETE FROM messages_fts WHERE rowid = old.rowid;
                    END;
                    CREATE TRIGGER IF NOT EXISTS messages_fts_au AFTER UPDATE ON messages BEGIN
                        DELETE FROM messages_fts WHERE rowid = old.rowid;
                        INSERT INTO messages_fts(rowid, session_id, seq, role, content)
                        VALUES (new.rowid, new.session_id, new.seq, new.role, new.content);
                    END;
                    """
                )
                if existing_fts is None:
                    # Backfill messages indexed before FTS existed in this DB.
                    self._conn.execute(
                        "INSERT INTO messages_fts(rowid, session_id, seq, role, content) "
                        "SELECT rowid, session_id, seq, role, content FROM messages")
                self._conn.commit()
                self._fts = True
            except sqlite3.OperationalError:
                # Older SQLite without FTS5/trigram: fall back to LIKE search.
                self._fts = False

    # -- helpers ----------------------------------------------------------
    def _row(self, row) -> dict:
        return {
            "id": row["id"], "title": row["title"], "source": row["source"],
            "agent": row["agent"], "workspace_id": row["workspace_id"],
            "model": row["model"], "provider": row["provider"],
            "reasoning_effort": row["reasoning_effort"], "cwd": row["cwd"],
            "parent_id": row["parent_id"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "message_count": row["message_count"],
            "pinned": bool(row["pinned"]), "archived": bool(row["archived"]),
            "unread": bool(row["unread"]), "color": row["color"],
        }

    def _fetch(self, session_id: str):
        return self._conn.execute(
            "SELECT * FROM conversations WHERE id=?", (session_id,)).fetchone()

    def _project(self, log) -> tuple[dict, list[tuple]]:
        meta = {}
        messages: list[tuple] = []
        if log.events and log.events[0].type == "session_created":
            meta = dict(log.events[0].data or {})
        for event in log.events:
            if event.type == "session_settings":
                for key in ("model", "provider", "reasoning_effort"):
                    if key in (event.data or {}):
                        meta[key] = event.data[key]
            if event.type == "user_message":
                text = str(event.data.get("text", ""))
                messages.append((event.seq, "user", text, event.ts))
            elif event.type == "assistant_message":
                text = str(event.data.get("text", ""))
                if text:
                    messages.append((event.seq, "assistant", text, event.ts))
            elif event.type == "compaction":
                messages.append((event.seq, "user", "[compaction] " + str(event.data.get("summary", "")),
                                 event.ts))
        return meta, messages

    def _index_session(self, session_id: str, signature: str | None = None) -> bool:
        log = self.sessions.open(session_id)
        meta, messages = self._project(log)
        created_at = log.events[0].ts if log.events else _now()
        updated_at = log.events[-1].ts if log.events else created_at
        first_user = next((m[2] for m in messages if m[1] == "user"), "")
        default_title = (first_user or str(meta.get("title") or "") or "Untitled")[:60]
        existing = self._fetch(session_id)
        title = existing["title"] if existing is not None and existing["title"] else ""
        title_source = existing["title_source"] if existing is not None else "default"
        if not title or title_source == "default":
            title = str(meta.get("title") or default_title)
            title_source = "manual" if meta.get("title") else "default"
        pinned = existing["pinned"] if existing is not None else 0
        archived = existing["archived"] if existing is not None else 0
        unread = existing["unread"] if existing is not None else 0
        color = existing["color"] if existing is not None else None
        workspace_id = meta.get("workspace_id") if meta.get("workspace_id") is not None else (
            existing["workspace_id"] if existing is not None else None)
        with self._lock:
            self._conn.execute(
                """INSERT OR REPLACE INTO conversations
                   (id, title, title_source, source, agent, workspace_id, model, provider,
                    reasoning_effort, cwd, parent_id, created_at, updated_at, message_count,
                    pinned, archived, unread, color)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (session_id, title, title_source, str(meta.get("source") or "cli"),
                 meta.get("agent"), workspace_id, meta.get("model"),
                 meta.get("provider"), meta.get("reasoning_effort"), meta.get("cwd"),
                 meta.get("parent_id") or log.parent_id, created_at, updated_at, len(messages),
                 pinned, archived, unread, color))
            self._conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            self._conn.executemany(
                "INSERT INTO messages (session_id, seq, role, content, ts) VALUES (?, ?, ?, ?, ?)",
                [(session_id, seq, role, content, ts) for seq, role, content, ts in messages])
            if signature is not None:
                self._conn.execute(
                    "INSERT OR REPLACE INTO session_files (session_id, signature) VALUES (?, ?)",
                    (session_id, signature))
            self._conn.commit()
        return True

    # -- lifecycle --------------------------------------------------------
    def create(self, *, source: str = "cli", agent: str | None = None,
               workspace_id: str | None = None, title: str | None = None,
               cwd: str | None = None, model: str = "mock-model",
               provider: str | None = None, parent_id: str | None = None,
               reasoning_effort: str | None = None) -> dict:
        extra = {"source": source, "agent": agent, "workspace_id": workspace_id,
                 "title": title, "provider": provider, "reasoning_effort": reasoning_effort}
        log = self.sessions.create(cwd=cwd or ".", model=model, parent_id=parent_id, extra=extra)
        self._index_session(log.session_id)
        return self.get(log.session_id)

    def update_settings(self, session_id: str, *, model: str | None = None,
                        provider: str | None = None,
                        reasoning_effort: str | None = None) -> dict:
        allowed_efforts = ("", "none", "minimal", "low", "medium", "high", "xhigh")
        if reasoning_effort is not None and str(reasoning_effort) not in allowed_efforts:
            raise ValueError(f"invalid reasoning_effort: {reasoning_effort!r}")
        log = self.sessions.open(session_id)
        payload: dict = {}
        if model is not None:
            value = str(model).strip()
            if not value:
                raise ValueError("model must not be empty")
            payload["model"] = value
        if provider is not None:
            value = str(provider).strip()
            if not value:
                raise ValueError("provider must not be empty")
            payload["provider"] = value
        if reasoning_effort is not None:
            payload["reasoning_effort"] = str(reasoning_effort)
        if not payload:
            raise ValueError("no settings provided")
        log.append("session_settings", **payload)
        self._index_session(session_id)
        return self.get(session_id)

    def register(self, log, *, source: str = "cli", agent: str | None = None,
                 workspace_id: str | None = None, title: str | None = None) -> dict:
        if log.path is not None:
            self._index_session(log.session_id)
        else:
            meta = {"source": source, "agent": agent, "workspace_id": workspace_id, "title": title}
            with self._lock:
                self._conn.execute(
                    "INSERT OR REPLACE INTO conversations (id, title, source, agent, workspace_id,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (log.session_id, title or "Untitled", source, agent, workspace_id, _now(), _now()))
                self._conn.commit()
        return self.get(log.session_id)

    def sync(self) -> int:
        changed = 0
        root = self.sessions.root
        if not root.is_dir():
            return 0
        for path in sorted(root.glob("*.jsonl")):
            session_id = path.stem
            try:
                stat = path.stat()
            except OSError:
                continue
            signature = f"{stat.st_size}:{stat.st_mtime_ns}"
            with self._lock:
                row = self._conn.execute(
                    "SELECT signature FROM session_files WHERE session_id=?", (session_id,)).fetchone()
            if row is not None and row["signature"] == signature and self._fetch(session_id) is not None:
                continue
            try:
                self._index_session(session_id, signature)
                changed += 1
            except (OSError, ValueError, KeyError):
                continue
        return changed

    def get(self, session_id: str):
        self.sync()
        with self._lock:
            row = self._fetch(session_id)
        return self._row(row) if row else None

    def list(self, *, include_archived: bool = False, workspace_id: str | None = None,
             agent: str | None = None, source: str | None = None) -> list[dict]:
        self.sync()
        clauses = []
        params: list = []
        if not include_archived:
            clauses.append("archived=0")
        if workspace_id:
            clauses.append("workspace_id=?")
            params.append(workspace_id)
        if agent:
            clauses.append("agent=?")
            params.append(agent)
        if source:
            clauses.append("source=?")
            params.append(source)
        sql = "SELECT * FROM conversations"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY pinned DESC, updated_at DESC, id"
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [self._row(r) for r in rows]

    def rename(self, session_id: str, title: str) -> bool:
        if not self.get(session_id):
            return False
        with self._lock:
            self._conn.execute(
                "UPDATE conversations SET title=?, title_source='manual', updated_at=? WHERE id=?",
                (str(title), _now(), session_id))
            self._conn.commit()
        return True

    def pin(self, session_id: str, pinned: bool = True) -> bool:
        if not self.get(session_id):
            return False
        with self._lock:
            self._conn.execute("UPDATE conversations SET pinned=? WHERE id=?",
                               (1 if pinned else 0, session_id))
            self._conn.commit()
        return True

    def archive(self, session_id: str, archived: bool = True) -> bool:
        if not self.get(session_id):
            return False
        with self._lock:
            self._conn.execute("UPDATE conversations SET archived=? WHERE id=?",
                               (1 if archived else 0, session_id))
            self._conn.commit()
        return True

    def set_unread(self, session_id: str, unread: bool = True) -> bool:
        if not self.get(session_id):
            return False
        with self._lock:
            self._conn.execute("UPDATE conversations SET unread=? WHERE id=?",
                               (1 if unread else 0, session_id))
            self._conn.commit()
        return True

    def set_color(self, session_id: str, color: str | None = None) -> bool:
        if not self.get(session_id):
            return False
        value = str(color).strip() if color not in (None, "") else None
        with self._lock:
            self._conn.execute("UPDATE conversations SET color=? WHERE id=?",
                               (value, session_id))
            self._conn.commit()
        return True

    def set_workspace(self, session_id: str, workspace_id: str | None = None) -> bool:
        if not self.get(session_id):
            return False
        value = str(workspace_id).strip() if workspace_id not in (None, "") else None
        with self._lock:
            self._conn.execute("UPDATE conversations SET workspace_id=? WHERE id=?",
                               (value, session_id))
            self._conn.commit()
        return True

    def export_markdown(self, session_id: str) -> dict | None:
        row = self.get(session_id)
        if row is None:
            return None
        try:
            log = self.sessions.open(session_id)
        except (OSError, ValueError, KeyError):
            return None
        title = row.get("title") or "无标题会话"
        lines = [f"# {title}", "",
                 f"- 会话 ID: `{session_id}`",
                 f"- 模型: {row.get('model') or '—'}",
                 f"- 创建时间: {row.get('created_at') or '—'}",
                 f"- 更新时间: {row.get('updated_at') or '—'}", ""]
        for event in log.events:
            data = event.data or {}
            if event.type == "user_message":
                text = str(data.get("text") or "")
                lines.extend(["## 用户", "", text, ""])
            elif event.type == "assistant_message":
                text = str(data.get("text") or "")
                if text:
                    lines.extend(["## 助手", "", text, ""])
            elif event.type == "compaction":
                summary = str(data.get("summary") or "")
                lines.extend(["> [上下文压缩]", "", summary, ""])
        slug = "".join(ch if (ch.isalnum() or ch in "-_") else "-" for ch in title).strip("-")[:50]
        filename = f"{slug or session_id}.md"
        return {"session_id": session_id, "title": title, "filename": filename,
                "markdown": "\n".join(lines).rstrip() + "\n"}

    def delete(self, session_id: str) -> bool:
        try:
            path = self.sessions._path(session_id)
        except ValueError:
            return False
        exists = self.get(session_id) is not None
        if path.is_file():
            try:
                path.unlink()
            except OSError:
                return False
        with self._lock:
            self._conn.execute("DELETE FROM conversations WHERE id=?", (session_id,))
            self._conn.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
            self._conn.execute("DELETE FROM session_files WHERE session_id=?", (session_id,))
            self._conn.commit()
        return exists

    def fork(self, session_id: str) -> dict:
        child = self.sessions.fork(session_id)
        self._index_session(child.session_id)
        return self.get(child.session_id)

    def search(self, query: str, limit: int = 20) -> list[dict]:
        self.sync()
        text = str(query or "").strip()
        if not text:
            return []
        escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = []
        used_fts = False
        if getattr(self, "_fts", False) and len(text) >= 3:
            try:
                phrase = '"' + text.replace('"', '""') + '"'
                with self._lock:
                    rows = self._conn.execute(
                        """SELECT m.session_id, m.seq, m.role, m.content, c.title
                           FROM messages_fts
                           JOIN messages m ON m.rowid = messages_fts.rowid
                           JOIN conversations c ON c.id = m.session_id
                           WHERE messages_fts MATCH ?
                           ORDER BY bm25(messages_fts), c.updated_at DESC LIMIT ?""",
                        (phrase, int(limit))).fetchall()
                used_fts = True
            except sqlite3.OperationalError:
                rows = []
        if not used_fts:
            with self._lock:
                rows = self._conn.execute(
                    """SELECT m.session_id, m.seq, m.role, m.content, c.title
                       FROM messages m JOIN conversations c ON c.id = m.session_id
                       WHERE m.content LIKE ? ESCAPE '\\'
                       ORDER BY c.updated_at DESC, m.seq LIMIT ?""",
                    (f"%{escaped}%", int(limit))).fetchall()
        hits = []
        lowered = text.lower()
        for row in rows:
            content = row["content"]
            position = content.lower().find(lowered)
            start = max(0, position - 30) if position >= 0 else 0
            snippet = content[start:start + 120].replace("\n", " ")
            hits.append({"session_id": row["session_id"], "seq": row["seq"],
                         "role": row["role"], "title": row["title"], "snippet": snippet})
        return hits

    def stats(self) -> dict:
        rows = self.list(include_archived=True)
        by_agent: dict[str, int] = {}
        for row in rows:
            key = row["agent"] or "default"
            by_agent[key] = by_agent.get(key, 0) + 1
        with self._lock:
            messages = self._conn.execute("SELECT COUNT(*) AS n FROM messages").fetchone()["n"]
        return {
            "sessions": len(rows),
            "messages": int(messages),
            "pinned": sum(1 for r in rows if r["pinned"]),
            "archived": sum(1 for r in rows if r["archived"]),
            "by_agent": by_agent,
        }
