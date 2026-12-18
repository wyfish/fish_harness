"""Bounded persistent memory: MEMORY.md + USER.md with hard char budgets.

Mirrors Hermes' semantics: a frozen snapshot is injected at session start,
writes are atomic batches (add/patch/remove) and exceeding the budget raises
instead of silently dropping entries.
"""
from __future__ import annotations

import pathlib
from typing import Any

SEP = "\n§\n"
FILES = {"memory": "MEMORY.md", "user": "USER.md"}


class MemoryBudgetError(RuntimeError):
    pass


class MemoryStore:
    def __init__(self, home, budgets=None):
        self.home = pathlib.Path(home)
        self.dir = self.home / "memories"
        self.budgets = dict(budgets or {"memory": 2200, "user": 1375})
        self._snapshot: str | None = None

    def _path(self, target: str) -> pathlib.Path:
        if target not in FILES:
            raise ValueError(f"unknown memory target: {target}")
        return self.dir / FILES[target]

    def _entries(self, target: str) -> list[str]:
        path = self._path(target)
        if not path.is_file():
            return []
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return []
        return [entry for entry in text.split(SEP) if entry.strip()]

    def read(self, target: str) -> str:
        return SEP.join(self._entries(target))

    def apply(self, target: str, operations: list[dict]) -> dict:
        entries = self._entries(target)
        for operation in operations or []:
            action = operation.get("action")
            content = str(operation.get("content") or "")
            old_text = str(operation.get("old_text") or "")
            if action == "add":
                if not content.strip():
                    raise ValueError("add requires non-empty content")
                entries.append(content.strip())
            elif action == "patch":
                if not old_text:
                    raise ValueError("patch requires old_text")
                for index, entry in enumerate(entries):
                    if old_text in entry:
                        entries[index] = entry.replace(old_text, content, 1)
                        break
                else:
                    raise ValueError("patch old_text not found in memory")
            elif action == "remove":
                if not old_text:
                    raise ValueError("remove requires old_text")
                for index, entry in enumerate(entries):
                    if old_text in entry:
                        del entries[index]
                        break
                else:
                    raise ValueError("remove old_text not found in memory")
            else:
                raise ValueError(f"unknown memory action: {action}")
        text = SEP.join(entries)
        limit = int(self.budgets.get(target, 0))
        if limit and len(text) > limit:
            raise MemoryBudgetError(
                f"{target} memory full: {len(text)} > {limit} chars; remove or patch entries in the same batch")
        path = self._path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(path)
        return {"target": target, "entries": text, "current_chars": len(text), "limit": limit}

    def refresh(self) -> None:
        self._snapshot = None

    def snapshot(self) -> str:
        if self._snapshot is None:
            memory = self.read("memory").strip()
            user = self.read("user").strip()
            parts = []
            if memory:
                parts.append("## Memory\n" + memory)
            if user:
                parts.append("## User Profile\n" + user)
            self._snapshot = "\n\n".join(parts)
        return self._snapshot
