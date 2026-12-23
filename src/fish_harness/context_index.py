"""Rebuildable SQLite materialized projection for context management.

The append-only session JSONL remains the single source of truth.  This module
derives a disposable ``context_index.db`` (WAL, stdlib sqlite3) for fast
queries: event index, compaction timeline, ledger facts, artifact index and
FTS5 search (with LIKE fallback).  The database can be deleted and rebuilt at
any time from ``sessions/*.jsonl``, ``context_ledgers/*.json`` and
``artifacts/archive_index.jsonl``.
"""
from __future__ import annotations

import json
import os
import pathlib
import sqlite3
import threading
from datetime import datetime, timezone

_SCHEMA_VERSION = "1"
_INDEXED_EVENT_TYPES = (
    "compaction", "compaction/start", "compaction/end", "compaction_blocked",
    "compaction_failed", "compaction_skipped", "compaction_thrashed",
    "tool_prune", "micro_compaction", "checkpoint/restore", "image_offload",
    "context_overflow_recovery", "context_drift_report", "session/end-seed",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sig(path: pathlib.Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return int(st.st_size), int(st.st_mtime_ns)
    except OSError:
        return -1, -1


class ContextIndex:
    """SQLite projection of context artifacts (never the source of truth)."""

    def __init__(self, home, db_path=None):
        self.home = pathlib.Path(home)
        self.db_path = pathlib.Path(db_path) if db_path else self.home / "context_index.db"
        self.home.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False,
                                     timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        self.fts_enabled = False
        try:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA synchronous=NORMAL")
            self._conn.execute("PRAGMA busy_timeout=5000")
        except sqlite3.OperationalError:
            pass
        self._init_schema()

    # -- lifecycle --------------------------------------------------------
    def close(self) -> None:
        with self._lock:
            try:
                self._conn.close()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False

    def _init_schema(self) -> None:
        with self._lock:
            c = self._conn
            c.executescript("""
                CREATE TABLE IF NOT EXISTS meta (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    path TEXT,
                    size INTEGER,
                    mtime_ns INTEGER,
                    ledger_sig TEXT,
                    events_count INTEGER,
                    updated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS context_events (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    ts TEXT,
                    type TEXT,
                    tokens_before INTEGER,
                    tokens_after INTEGER,
                    degraded INTEGER,
                    checkpoint_depth INTEGER,
                    rehydrated INTEGER,
                    compaction_id TEXT,
                    payload TEXT,
                    PRIMARY KEY (session_id, seq)
                );
                CREATE TABLE IF NOT EXISTS compactions (
                    session_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    compaction_id TEXT,
                    ts TEXT,
                    trigger TEXT,
                    auto_reason TEXT,
                    tokens_before INTEGER,
                    tokens_after INTEGER,
                    degraded INTEGER,
                    checkpoint_depth INTEGER,
                    rehydrated INTEGER,
                    summary_route TEXT,
                    summary_chars INTEGER,
                    summary_text TEXT,
                    PRIMARY KEY (session_id, seq)
                );
                CREATE TABLE IF NOT EXISTS ledger_facts (
                    session_id TEXT NOT NULL,
                    fact_id TEXT NOT NULL,
                    kind TEXT,
                    key TEXT,
                    text TEXT,
                    pinned INTEGER,
                    confidence REAL,
                    provenance TEXT,
                    updated_at TEXT,
                    PRIMARY KEY (session_id, fact_id)
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    session_id TEXT,
                    seq INTEGER,
                    name TEXT,
                    path TEXT,
                    chars INTEGER,
                    created_at TEXT,
                    PRIMARY KEY (session_id, seq, name, path)
                );
                CREATE INDEX IF NOT EXISTS idx_events_session_type
                    ON context_events(session_id, type);
                CREATE INDEX IF NOT EXISTS idx_compactions_session
                    ON compactions(session_id, seq);
            """)
            try:
                c.executescript("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS artifacts_fts USING fts5(
                        session_id UNINDEXED, seq UNINDEXED, name, path);
                    CREATE VIRTUAL TABLE IF NOT EXISTS facts_fts USING fts5(
                        session_id UNINDEXED, fact_id UNINDEXED, kind UNINDEXED, text);
                """)
                self.fts_enabled = True
            except sqlite3.OperationalError:
                self.fts_enabled = False
            c.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
                      (_SCHEMA_VERSION,))
            c.commit()

    # -- sync / rebuild ---------------------------------------------------
    def _session_path(self, session_id: str) -> pathlib.Path:
        return self.home / "sessions" / f"{session_id}.jsonl"

    def _ledger_path(self, session_id: str) -> pathlib.Path:
        return self.home / "context_ledgers" / f"{session_id}.json"

    def _archive_index_path(self) -> pathlib.Path:
        return self.home / "artifacts" / "archive_index.jsonl"

    def sync_session(self, session_id: str, *, log=None, ledger=None,
                     force: bool = False) -> dict:
        """Refresh one session's projection from its JSONL log / ledger / archive."""
        from .session import _parse_events  # shared tolerant parser

        path = self._session_path(session_id)
        size, mtime_ns = _sig(path)
        if size < 0 and log is None:
            with self._lock:
                self._delete_session(session_id)
                self._conn.commit()
            return {"session_id": session_id, "indexed": False, "reason": "missing"}
        ledger_path = self._ledger_path(session_id)
        lsize, lmtime = _sig(ledger_path)
        ledger_sig = f"{lsize}:{lmtime}"
        with self._lock:
            row = self._conn.execute(
                "SELECT size, mtime_ns, ledger_sig FROM sessions WHERE session_id=?",
                (session_id,)).fetchone()
            unchanged = (not force and row is not None and log is None and ledger is None
                         and int(row["size"] or -1) == size
                         and int(row["mtime_ns"] or -1) == mtime_ns
                         and str(row["ledger_sig"] or "") == ledger_sig)
            if unchanged:
                return {"session_id": session_id, "indexed": False, "reason": "unchanged"}
            raw = ""
            if log is not None:
                raw = "\n".join(json.dumps(event.to_dict(), ensure_ascii=False)
                                for event in getattr(log, "events", []) or [])
                size = len(raw.encode("utf-8"))
                mtime_ns = 0
            elif path.is_file():
                try:
                    raw = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    raw = ""
            events, _damaged = _parse_events(raw) if raw else ([], False)
            # Refuse to wipe a good projection on a transiently unreadable log.
            if not events and row is not None and not force and log is None:
                return {"session_id": session_id, "indexed": False, "reason": "empty"}
            self._delete_session(session_id, keep_sessions_row=True)
            c = self._conn
            event_rows = []
            artifacts: dict[tuple, dict] = {}
            for event in events:
                data = event.data if isinstance(event.data, dict) else {}
                if event.type in _INDEXED_EVENT_TYPES or event.type.startswith("compaction"):
                    event_rows.append((
                        session_id, event.seq, event.ts, event.type,
                        _as_int(data.get("tokens_before")), _as_int(data.get("tokens_after")),
                        1 if data.get("degraded") else 0,
                        _as_int(data.get("checkpoint_depth")),
                        1 if data.get("rehydrated") else 0,
                        str(data.get("compaction_id") or ""),
                        json.dumps(data, ensure_ascii=False)[:4000]))
                if event.type == "compaction":
                    summary = str(data.get("summary") or "")
                    c.execute(
                        "INSERT OR REPLACE INTO compactions(session_id, seq, compaction_id, ts, "
                        "trigger, auto_reason, tokens_before, tokens_after, degraded, "
                        "checkpoint_depth, rehydrated, summary_route, summary_chars, summary_text) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (session_id, event.seq, str(data.get("compaction_id") or ""), event.ts,
                         str(data.get("trigger") or ""), str(data.get("auto_reason") or ""),
                         _as_int(data.get("tokens_before")), _as_int(data.get("tokens_after")),
                         1 if data.get("degraded") else 0,
                         _as_int(data.get("checkpoint_depth")),
                         1 if data.get("rehydrated") else 0,
                         str(data.get("summary_route") or ""), len(summary), summary))
                if event.type == "context_drift_report":
                    pass
                for entry in _artifact_entries(data):
                    entry.setdefault("session_id", session_id)
                    key = (entry.get("seq"), entry.get("name") or "", entry.get("path") or "")
                    artifacts[key] = entry
            if event_rows:
                c.executemany(
                    "INSERT OR REPLACE INTO context_events(session_id, seq, ts, type, "
                    "tokens_before, tokens_after, degraded, checkpoint_depth, rehydrated, "
                    "compaction_id, payload) VALUES(?,?,?,?,?,?,?,?,?,?,?)", event_rows)
            self._index_archive_entries(session_id, artifacts)
            for entry in artifacts.values():
                self._insert_artifact(entry)
            self._index_ledger(session_id, ledger, ledger_path)
            c.execute(
                "INSERT OR REPLACE INTO sessions(session_id, path, size, mtime_ns, ledger_sig, "
                "events_count, updated_at) VALUES(?,?,?,?,?,?,?)",
                (session_id, str(path), int(size), int(mtime_ns), ledger_sig,
                 len(events), _now()))
            self._conn.commit()
            return {"session_id": session_id, "indexed": True, "events": len(events),
                    "artifacts": len(artifacts)}

    def _delete_session(self, session_id: str, *, keep_sessions_row: bool = False) -> None:
        c = self._conn
        for table in ("context_events", "compactions", "ledger_facts", "artifacts"):
            c.execute(f"DELETE FROM {table} WHERE session_id=?", (session_id,))
        if self.fts_enabled:
            try:
                c.execute("DELETE FROM artifacts_fts WHERE session_id=?", (session_id,))
                c.execute("DELETE FROM facts_fts WHERE session_id=?", (session_id,))
            except sqlite3.OperationalError:
                self.fts_enabled = False
        if not keep_sessions_row:
            c.execute("DELETE FROM sessions WHERE session_id=?", (session_id,))

    def _index_archive_entries(self, session_id: str, artifacts: dict) -> None:
        path = self._archive_index_path()
        if not path.is_file():
            return
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if not isinstance(item, dict):
                continue
            sid = str(item.get("session_id") or item.get("session") or "")
            if sid != session_id:
                continue
            entry = {"session_id": session_id, "seq": _as_int(item.get("seq")),
                     "name": str(item.get("name") or ""),
                     "path": str(item.get("path") or ""),
                     "chars": _as_int(item.get("chars")),
                     "created_at": str(item.get("created_at") or "")}
            key = (entry["seq"], entry["name"], entry["path"])
            artifacts.setdefault(key, entry)

    def _insert_artifact(self, entry: dict) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO artifacts(session_id, seq, name, path, chars, created_at) "
            "VALUES(?,?,?,?,?,?)",
            (str(entry.get("session_id") or ""), _as_int(entry.get("seq")),
             str(entry.get("name") or ""), str(entry.get("path") or ""),
             _as_int(entry.get("chars")), str(entry.get("created_at") or "")))
        if self.fts_enabled:
            try:
                self._conn.execute(
                    "INSERT INTO artifacts_fts(session_id, seq, name, path) VALUES(?,?,?,?)",
                    (str(entry.get("session_id") or ""), _as_int(entry.get("seq")),
                     str(entry.get("name") or ""), str(entry.get("path") or "")))
            except sqlite3.OperationalError:
                self.fts_enabled = False

    def _index_ledger(self, session_id: str, ledger, ledger_path: pathlib.Path) -> None:
        data = None
        if ledger is not None:
            data = ledger.to_dict() if hasattr(ledger, "to_dict") else ledger
        elif ledger_path.is_file():
            try:
                data = json.loads(ledger_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
        if not isinstance(data, dict):
            return
        for fact in data.get("facts") or []:
            if not isinstance(fact, dict):
                continue
            fact_id = str(fact.get("fact_id") or "")
            if not fact_id:
                continue
            text = str(fact.get("text") or "")
            self._conn.execute(
                "INSERT OR REPLACE INTO ledger_facts(session_id, fact_id, kind, key, text, "
                "pinned, confidence, provenance, updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (session_id, fact_id, str(fact.get("kind") or ""), str(fact.get("key") or ""),
                 text, 1 if fact.get("pinned") else 0,
                 float(fact.get("confidence") or 0.0),
                 json.dumps(fact.get("provenance") or [], ensure_ascii=False), _now()))
            if self.fts_enabled:
                try:
                    self._conn.execute(
                        "INSERT INTO facts_fts(session_id, fact_id, kind, text) VALUES(?,?,?,?)",
                        (session_id, fact_id, str(fact.get("kind") or ""), text))
                except sqlite3.OperationalError:
                    self.fts_enabled = False

    def sync_all(self, force: bool = False) -> dict:
        sessions: list[str] = []
        sdir = self.home / "sessions"
        if sdir.is_dir():
            sessions = [p.stem for p in sorted(sdir.glob("*.jsonl"))]
        for path in (self.home / "context_ledgers").glob("*.json") if (
                self.home / "context_ledgers").is_dir() else []:
            if path.stem not in sessions:
                sessions.append(path.stem)
        indexed = 0
        for session_id in sessions:
            try:
                result = self.sync_session(session_id, force=force)
                if result.get("indexed"):
                    indexed += 1
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                continue
        return {"sessions": len(sessions), "indexed": indexed,
                "metrics": self.metrics()}

    def rebuild(self) -> dict:
        """Drop every projection table and rebuild from JSONL/ledger/archive truth."""
        with self._lock:
            for table in ("context_events", "compactions", "ledger_facts", "artifacts",
                          "sessions", "meta"):
                self._conn.execute(f"DELETE FROM {table}")
            if self.fts_enabled:
                try:
                    self._conn.execute("DELETE FROM artifacts_fts")
                    self._conn.execute("DELETE FROM facts_fts")
                except sqlite3.OperationalError:
                    self.fts_enabled = False
            self._conn.commit()
        result = self.sync_all(force=True)
        result["rebuilt"] = True
        return result

    # -- queries ----------------------------------------------------------
    def timeline(self, session_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM compactions WHERE session_id=? ORDER BY seq", (session_id,)
            ).fetchall()
        out = []
        for row in rows:
            item = dict(row)
            item["summary_preview"] = (item.pop("summary_text") or "")[:240]
            item["degraded"] = bool(item.get("degraded"))
            item["rehydrated"] = bool(item.get("rehydrated"))
            out.append(item)
        return out

    def facts(self, session_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM ledger_facts WHERE session_id=? ORDER BY pinned DESC, kind, key",
                (session_id,)).fetchall()
        return [dict(row) for row in rows]

    def events(self, session_id: str, types=None, limit: int = 200) -> list[dict]:
        sql = "SELECT * FROM context_events WHERE session_id=?"
        params: list = [session_id]
        if types:
            marks = ",".join("?" for _ in types)
            sql += f" AND type IN ({marks})"
            params.extend(list(types))
        sql += " ORDER BY seq DESC LIMIT ?"
        params.append(int(limit))
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def artifacts(self, session_id: str | None = None) -> list[dict]:
        with self._lock:
            if session_id:
                rows = self._conn.execute(
                    "SELECT * FROM artifacts WHERE session_id=? ORDER BY seq", (session_id,)
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM artifacts ORDER BY session_id, seq").fetchall()
        return [dict(row) for row in rows]

    def search(self, query: str, session_id: str | None = None, limit: int = 20) -> dict:
        query = str(query or "").strip()
        result = {"query": query, "artifacts": [], "facts": []}
        if not query:
            return result
        with self._lock:
            if self.fts_enabled:
                phrase = '"' + query.replace('"', '""') + '"'
                try:
                    if session_id:
                        art_rows = self._conn.execute(
                            "SELECT a.* FROM artifacts_fts f JOIN artifacts a "
                            "ON a.session_id=f.session_id AND a.seq=f.seq AND a.name=f.name "
                            "WHERE artifacts_fts MATCH ? AND f.session_id=? LIMIT ?",
                            (phrase, session_id, int(limit))).fetchall()
                        fact_rows = self._conn.execute(
                            "SELECT l.* FROM facts_fts f JOIN ledger_facts l "
                            "ON l.session_id=f.session_id AND l.fact_id=f.fact_id "
                            "WHERE facts_fts MATCH ? AND f.session_id=? LIMIT ?",
                            (phrase, session_id, int(limit))).fetchall()
                    else:
                        art_rows = self._conn.execute(
                            "SELECT a.* FROM artifacts_fts f JOIN artifacts a "
                            "ON a.session_id=f.session_id AND a.seq=f.seq AND a.name=f.name "
                            "WHERE artifacts_fts MATCH ? LIMIT ?",
                            (phrase, int(limit))).fetchall()
                        fact_rows = self._conn.execute(
                            "SELECT l.* FROM facts_fts f JOIN ledger_facts l "
                            "ON l.session_id=f.session_id AND l.fact_id=f.fact_id "
                            "WHERE facts_fts MATCH ? LIMIT ?",
                            (phrase, int(limit))).fetchall()
                except sqlite3.OperationalError:
                    art_rows, fact_rows = self._like_search(query, session_id, limit)
            else:
                art_rows, fact_rows = self._like_search(query, session_id, limit)
        result["artifacts"] = [dict(row) for row in art_rows]
        result["facts"] = [dict(row) for row in fact_rows]
        return result

    def _like_search(self, query: str, session_id: str | None, limit: int):
        like = "%" + query.replace("%", "\\%").replace("_", "\\_") + "%"
        cond = " AND session_id=?" if session_id else ""
        params: list = [like, like] + ([session_id] if session_id else [])
        art_rows = self._conn.execute(
            "SELECT * FROM artifacts WHERE (name LIKE ? ESCAPE '\\' OR path LIKE ? ESCAPE '\\')"
            + cond + " LIMIT ?", params + [int(limit)]).fetchall()
        params_f: list = [like] + ([session_id] if session_id else [])
        fact_rows = self._conn.execute(
            "SELECT * FROM ledger_facts WHERE text LIKE ? ESCAPE '\\'" + cond + " LIMIT ?",
            params_f + [int(limit)]).fetchall()
        return art_rows, fact_rows

    def metrics(self, session_id: str | None = None) -> dict:
        with self._lock:
            where = " WHERE session_id=?" if session_id else ""
            params = (session_id,) if session_id else ()
            def one(sql: str) -> int:
                try:
                    return int(self._conn.execute(sql, params).fetchone()[0] or 0)
                except sqlite3.Error:
                    return 0
            sessions = one("SELECT COUNT(*) FROM sessions" + where)
            events = one("SELECT COUNT(*) FROM context_events" + where)
            compactions = one("SELECT COUNT(*) FROM compactions" + where)
            degraded = one("SELECT COUNT(*) FROM compactions WHERE degraded=1" +
                           (" AND session_id=?" if session_id else ""))
            saved = one("SELECT COALESCE(SUM(MAX(tokens_before - tokens_after, 0)), 0) "
                        "FROM compactions" + where)
            facts = one("SELECT COUNT(*) FROM ledger_facts" + where)
            pinned = one("SELECT COUNT(*) FROM ledger_facts WHERE pinned=1" +
                         (" AND session_id=?" if session_id else ""))
            artifacts = one("SELECT COUNT(*) FROM artifacts" + where)
            rehydrated = one("SELECT COUNT(*) FROM compactions WHERE rehydrated=1" +
                             (" AND session_id=?" if session_id else ""))
        return {"sessions": sessions, "events": events, "compactions": compactions,
                "degraded": degraded, "tokens_saved": saved, "facts": facts,
                "pinned_facts": pinned, "artifacts": artifacts,
                "rehydrated": rehydrated, "fts": bool(self.fts_enabled),
                "db_path": str(self.db_path)}

    def status(self) -> dict:
        with self._lock:
            rows = self._conn.execute(
                "SELECT session_id, size, mtime_ns, events_count, updated_at "
                "FROM sessions ORDER BY session_id").fetchall()
        return {"db_path": str(self.db_path), "schema_version": _SCHEMA_VERSION,
                "fts": self.fts_enabled, "metrics": self.metrics(),
                "sessions": [dict(row) for row in rows]}


def _as_int(value) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _artifact_entries(data: dict) -> list[dict]:
    entries: list[dict] = []
    for key in ("archived_tool_outputs", "archived"):
        raw = data.get(key)
        if isinstance(raw, list):
            for item in raw:
                if isinstance(item, dict):
                    path = str(item.get("path") or item.get("ref") or item.get("file") or "")
                    if not path:
                        continue
                    entries.append({
                        "seq": _as_int(item.get("seq")),
                        "name": str(item.get("name") or pathlib.Path(path).name),
                        "path": path,
                        "chars": _as_int(item.get("chars") or item.get("size")),
                        "created_at": str(item.get("created_at") or ""),
                    })
                elif isinstance(item, str) and item:
                    entries.append({"seq": 0, "name": pathlib.Path(item).name,
                                    "path": item, "chars": 0, "created_at": ""})
    return entries
