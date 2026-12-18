"""Persistent per-session goal / task ledger (Cline Focus Chain style).

Keeps the current goal and checklist outside the conversation so compaction
cannot drift a long task. Stored as markdown at ``<home>/goals/<session_id>.md``.
"""
from __future__ import annotations

import pathlib
import re

_SESSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _check_session(session_id: str) -> str:
    session_id = str(session_id or "default")
    if not _SESSION_RE.match(session_id) or ".." in session_id:
        raise ValueError(f"invalid session id: {session_id!r}")
    return session_id


class GoalStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.dir = self.home / "goals"

    def path(self, session_id: str) -> pathlib.Path:
        return self.dir / f"{_check_session(session_id)}.md"

    def _parse(self, text: str) -> dict:
        goal = ""
        tasks: list[dict] = []
        section = ""
        for raw in (text or "").splitlines():
            line = raw.strip()
            if line.startswith("# Goal"):
                section = "goal"
                continue
            if line.startswith("## Tasks"):
                section = "tasks"
                continue
            if section == "goal" and line:
                goal = (goal + " " + line).strip() if goal else line
            elif section == "tasks":
                match = re.match(r"^- \[([ xX])\] (.+)$", line)
                if match:
                    tasks.append({"text": match.group(2).strip(),
                                  "done": match.group(1).lower() == "x"})
        return {"goal": goal, "tasks": tasks}

    def _render(self, state: dict) -> str:
        lines = ["# Goal", state.get("goal", "").strip() or "(not set)", "", "## Tasks"]
        for task in state.get("tasks", []):
            mark = "x" if task.get("done") else " "
            lines.append(f"- [{mark}] {task['text']}")
        return "\n".join(lines) + "\n"

    def _load(self, session_id: str) -> dict:
        path = self.path(session_id)
        if not path.is_file():
            return {"goal": "", "tasks": []}
        try:
            return self._parse(path.read_text(encoding="utf-8"))
        except OSError:
            return {"goal": "", "tasks": []}

    def _save(self, session_id: str, state: dict) -> None:
        path = self.path(session_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self._render(state), encoding="utf-8")

    def state(self, session_id: str) -> dict:
        data = self._load(session_id)
        data["path"] = str(self.path(session_id))
        return data

    def read(self, session_id: str) -> str:
        path = self.path(session_id)
        if not path.is_file():
            return ""
        try:
            return path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def set_goal(self, session_id: str, goal: str) -> dict:
        text = str(goal or "").strip()
        if not text:
            raise ValueError("goal text must not be empty")
        state = self._load(session_id)
        state["goal"] = text
        self._save(session_id, state)
        return self.state(session_id)

    def add_task(self, session_id: str, text: str) -> dict:
        item = str(text or "").strip()
        if not item:
            raise ValueError("task text must not be empty")
        state = self._load(session_id)
        state["tasks"].append({"text": item, "done": False})
        self._save(session_id, state)
        return self.state(session_id)

    def complete_task(self, session_id: str, match: str) -> bool:
        needle = str(match or "").strip().lower()
        if not needle:
            return False
        state = self._load(session_id)
        for task in state["tasks"]:
            text = task["text"].lower()
            if needle == text or needle in text:
                task["done"] = True
                self._save(session_id, state)
                return True
        return False
