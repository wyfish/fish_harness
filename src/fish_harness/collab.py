"""Shared blackboard and inbox messaging for parent/subagents.

File-backed under ``<home>/collab`` so all threads/subagents sharing the same
harness home can post plan notes, ask peers, and read inboxes.  Writes use
short locked append/atomic updates; message reads are tracked per agent so
``inbox`` only returns unread items by default.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import threading
import time
import uuid

_LOCK = threading.RLock()


def _safe(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value or "default")).strip("-.")
    return (cleaned or "default")[:60]


class CollabStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.root = self.home / "collab"

    def _board_path(self, board: str) -> pathlib.Path:
        return self.root / "boards" / f"{_safe(board)}.jsonl"

    def _messages_path(self) -> pathlib.Path:
        return self.root / "messages.jsonl"

    def _read_path(self, agent: str) -> pathlib.Path:
        return self.root / "reads" / f"{_safe(agent)}.json"

    def post(self, board: str, text: str, author: str = "") -> dict:
        text = str(text or "").strip()
        if not text:
            raise ValueError("post text must not be empty")
        row = {"id": uuid.uuid4().hex[:12], "ts": time.time(),
               "board": _safe(board or "general"), "author": str(author or ""),
               "text": text[:4000]}
        path = self._board_path(row["board"])
        from .platform_utils import file_lock
        with _LOCK:
            with file_lock(self.root / ".collab.lock"):
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def board(self, board: str = "general", limit: int = 50) -> list[dict]:
        path = self._board_path(board or "general")
        if not path.is_file():
            return []
        rows = []
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if isinstance(item, dict):
                    rows.append(item)
        except OSError:
            return []
        return rows[-max(1, int(limit or 50)):]

    def send(self, to: str, text: str, sender: str = "") -> dict:
        target = str(to or "").strip()
        text = str(text or "").strip()
        if not target:
            raise ValueError("recipient is required")
        if not text:
            raise ValueError("message text must not be empty")
        row = {"id": uuid.uuid4().hex[:12], "ts": time.time(),
               "from": str(sender or ""), "to": target, "text": text[:4000]}
        path = self._messages_path()
        from .platform_utils import file_lock
        with _LOCK:
            with file_lock(self.root / ".collab.lock"):
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row

    def _load_reads(self, agent: str) -> set[str]:
        path = self._read_path(agent)
        if not path.is_file():
            return set()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return set(data.get("ids") or []) if isinstance(data, dict) else set()
        except (OSError, ValueError):
            return set()

    def _save_reads(self, agent: str, ids: set[str]) -> None:
        path = self._read_path(agent)
        from .platform_utils import file_lock
        path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(self.root / ".collab.lock"):
            tmp = path.with_suffix(f".{os.getpid()}.json.tmp")
            tmp.write_text(json.dumps({"ids": sorted(ids)[-2000:]}) + "\n", encoding="utf-8")
            os.replace(tmp, path)

    def inbox(self, agent: str, *, mark_read: bool = True, include_read: bool = False,
              limit: int = 50) -> list[dict]:
        name = str(agent or "default")
        path = self._messages_path()
        if not path.is_file():
            return []
        reads = self._load_reads(name) if not include_read else set()
        rows: list[dict] = []
        try:
            for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    item = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(item, dict):
                    continue
                target = str(item.get("to") or "")
                if target not in (name, "all", "*"):
                    continue
                if not include_read and str(item.get("id")) in reads:
                    continue
                rows.append(item)
        except OSError:
            return []
        rows = rows[-max(1, int(limit or 50)):]
        if mark_read and rows and not include_read:
            reads.update(str(item.get("id")) for item in rows)
            with _LOCK:
                self._save_reads(name, reads)
        return rows
