"""Append-only MCP activity log (servers, tests, tool calls) stored as JSONL."""
from __future__ import annotations

import json
import pathlib
import re
import threading
import time
import uuid

MAX_ENTRIES = 4000
MAX_TEXT = 600


def _clean(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    # Avoid persisting accidental secret material in error/detail snippets.
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[redacted]", text)
    text = re.sub(r"(?i)((?:api[_-]?key|token|secret|password)\s*[=:]\s*)\S+",
                  r"\1[redacted]", text)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "…"
    return text


class McpLogStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.path = self.home / "mcp_logs.jsonl"
        self._lock = threading.RLock()

    def append(self, kind: str, server: str, *, tool: str | None = None,
               ok: bool = True, duration_ms: int | None = None,
               error: str | None = None, detail: str | None = None,
               count: int | None = None) -> dict:
        entry = {
            "id": uuid.uuid4().hex[:10],
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + "Z",
            "kind": str(kind),
            "server": str(server or ""),
            "tool": _clean(tool),
            "ok": bool(ok),
            "duration_ms": None if duration_ms is None else int(duration_ms),
            "error": _clean(error),
            "detail": _clean(detail),
            "count": None if count is None else int(count),
        }
        with self._lock:
            self.home.mkdir(parents=True, exist_ok=True)
            try:
                existing = self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                existing = []
            existing.append(json.dumps(entry, ensure_ascii=False))
            if len(existing) > MAX_ENTRIES:
                existing = existing[-MAX_ENTRIES:]
            tmp = self.path.with_suffix(".jsonl.tmp")
            tmp.write_text("\n".join(existing) + "\n", encoding="utf-8")
            tmp.replace(self.path)
        return entry

    def recent(self, limit: int = 50, server: str | None = None) -> list[dict]:
        limit = max(1, min(500, int(limit or 50)))
        with self._lock:
            try:
                lines = self.path.read_text(encoding="utf-8").splitlines()
            except OSError:
                return []
        rows: list[dict] = []
        for line in reversed(lines):
            line = line.strip()
            if not line:
                continue
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if server and item.get("server") != server:
                continue
            rows.append(item)
            if len(rows) >= limit:
                break
        return rows
