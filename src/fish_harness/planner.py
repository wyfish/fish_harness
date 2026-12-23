"""Structured per-session task plan with dependencies, status and acceptance.

Unlike the free-form goal checklist, each task has an id, status
(``pending|in_progress|blocked|done``), optional owner, acceptance criteria and
``depends_on`` ids.  Dependency resolution is enforced fail-closed, so a task
cannot be completed before its prerequisites and the model can ask for the
next ready task.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import time
import uuid

_SESSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,128}$")
_STATUSES = ("pending", "in_progress", "blocked", "done")


def _check_session(session_id: str) -> str:
    value = str(session_id or "default")
    if not _SESSION_RE.match(value) or ".." in value:
        raise ValueError(f"invalid session id: {value!r}")
    return value


def _clean_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, (list, tuple, set)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


class PlanStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.dir = self.home / "plans"

    def path(self, session_id: str) -> pathlib.Path:
        return self.dir / f"{_check_session(session_id)}.json"

    def _empty(self, session_id: str) -> dict:
        return {"session_id": _check_session(session_id), "goal": "", "tasks": [],
                "updated_at": 0.0}

    def load(self, session_id: str) -> dict:
        path = self.path(session_id)
        if not path.is_file():
            return self._empty(session_id)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return self._empty(session_id)
        if not isinstance(data, dict):
            return self._empty(session_id)
        data.setdefault("session_id", _check_session(session_id))
        data.setdefault("goal", "")
        data.setdefault("tasks", [])
        return data

    def _save(self, state: dict) -> None:
        path = self.path(state["session_id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        state["updated_at"] = time.time()
        tmp = path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)

    @staticmethod
    def _find(state: dict, task_id: str) -> dict | None:
        needle = str(task_id or "").strip()
        if not needle:
            return None
        for task in state.get("tasks") or []:
            if str(task.get("id")) == needle:
                return task
        # Allow a unique title/prefix match for convenience.
        matches = [task for task in state.get("tasks") or []
                   if needle.lower() in str(task.get("title") or "").lower()]
        if len(matches) == 1:
            return matches[0]
        return None

    @staticmethod
    def _cycle(state: dict, task_id: str, depends_on: list[str]) -> bool:
        graph = {str(t.get("id")): list(t.get("depends_on") or [])
                 for t in state.get("tasks") or []}
        graph[str(task_id)] = list(depends_on)

        def visit(node, trail):
            if node in trail:
                return True
            for dep in graph.get(node, []):
                if dep in graph and visit(dep, trail | {node}):
                    return True
            return False

        return visit(str(task_id), set())

    def set_goal(self, session_id: str, goal: str) -> dict:
        state = self.load(session_id)
        state["goal"] = str(goal or "").strip()
        self._save(state)
        return self.state(session_id)

    def add(self, session_id: str, title: str, *, owner: str = "",
            depends_on=None, acceptance: str = "", priority: int = 0) -> dict:
        text = str(title or "").strip()
        if not text:
            raise ValueError("task title must not be empty")
        state = self.load(session_id)
        task_id = f"t{len(state['tasks']) + 1}"
        while any(str(task.get("id")) == task_id for task in state["tasks"]):
            task_id = "t" + uuid.uuid4().hex[:6]
        deps = _clean_list(depends_on)
        known = {str(task.get("id")) for task in state["tasks"]}
        missing = [dep for dep in deps if dep not in known]
        if missing:
            raise ValueError(f"unknown dependency task(s): {', '.join(missing)}")
        if task_id in deps:
            raise ValueError("task cannot depend on itself")
        task = {
            "id": task_id,
            "title": text,
            "status": "pending",
            "owner": str(owner or "").strip(),
            "depends_on": deps,
            "acceptance": str(acceptance or "").strip(),
            "priority": int(priority or 0),
            "created_at": time.time(),
            "updated_at": time.time(),
        }
        state["tasks"].append(task)
        self._save(state)
        return self.state(session_id)

    def update(self, session_id: str, task_id: str, **fields) -> dict:
        state = self.load(session_id)
        task = self._find(state, task_id)
        if task is None:
            raise KeyError(f"unknown task: {task_id}")
        if "depends_on" in fields and fields["depends_on"] is not None:
            deps = _clean_list(fields["depends_on"])
            known = {str(item.get("id")) for item in state["tasks"]}
            missing = [dep for dep in deps if dep not in known]
            if missing:
                raise ValueError(f"unknown dependency task(s): {', '.join(missing)}")
            if self._cycle(state, str(task["id"]), deps):
                raise ValueError("dependency cycle detected")
            task["depends_on"] = deps
        if "owner" in fields and fields["owner"] is not None:
            task["owner"] = str(fields["owner"]).strip()
        if "acceptance" in fields and fields["acceptance"] is not None:
            task["acceptance"] = str(fields["acceptance"]).strip()
        if "priority" in fields and fields["priority"] is not None:
            try:
                task["priority"] = int(fields["priority"])
            except (TypeError, ValueError):
                pass
        if "status" in fields and fields["status"] is not None:
            self._set_status(state, task, str(fields["status"]))
        elif "title" in fields and fields["title"] is not None:
            task["title"] = str(fields["title"]).strip() or task["title"]
        task["updated_at"] = time.time()
        self._save(state)
        return self.state(session_id)

    def _set_status(self, state: dict, task: dict, status: str) -> None:
        status = str(status or "").strip().lower()
        if status not in _STATUSES:
            raise ValueError(f"invalid task status: {status!r}")
        if status in ("in_progress", "done"):
            unmet = [dep for dep in task.get("depends_on") or []
                     if (self._find(state, dep) or {}).get("status") != "done"]
            if unmet:
                raise ValueError(
                    f"task {task['id']} blocked by incomplete dependencies: {', '.join(unmet)}")
        task["status"] = status

    def complete(self, session_id: str, task_id: str, verification: str = "") -> dict:
        state = self.load(session_id)
        task = self._find(state, task_id)
        if task is None:
            raise KeyError(f"unknown task: {task_id}")
        self._set_status(state, task, "done")
        if verification:
            task["verification"] = str(verification)[:1000]
        task["updated_at"] = time.time()
        self._save(state)
        return self.state(session_id)

    def next_ready(self, session_id: str) -> dict | None:
        state = self.load(session_id)
        by_id = {str(task.get("id")): task for task in state["tasks"]}
        ready = []
        for task in state["tasks"]:
            if task.get("status") != "pending":
                continue
            deps = list(task.get("depends_on") or [])
            if all((by_id.get(dep) or {}).get("status") == "done" for dep in deps):
                ready.append(task)
        if not ready:
            return None
        ready.sort(key=lambda item: (-int(item.get("priority", 0) or 0), item.get("id", "")))
        return ready[0]

    def state(self, session_id: str) -> dict:
        state = self.load(session_id)
        state["path"] = str(self.path(session_id))
        state["next"] = self.next_ready(session_id)
        return state

    def read(self, session_id: str) -> str:
        state = self.load(session_id)
        if not state.get("goal") and not state.get("tasks"):
            return ""
        lines = []
        if state.get("goal"):
            lines.append(f"Goal: {state['goal']}")
        marks = {"pending": " ", "in_progress": "~", "blocked": "!", "done": "x"}
        for task in state.get("tasks") or []:
            mark = marks.get(str(task.get("status")), " ")
            extra = []
            if task.get("owner"):
                extra.append(f"owner={task['owner']}")
            if task.get("depends_on"):
                extra.append("depends_on=" + ",".join(task["depends_on"]))
            if task.get("acceptance"):
                extra.append(f"acceptance={task['acceptance']}")
            suffix = (" (" + "; ".join(extra) + ")") if extra else ""
            lines.append(f"- [{mark}] {task['id']}: {task['title']}{suffix}")
        ready = self.next_ready(session_id)
        if ready is not None:
            lines.append(f"Next ready task: {ready['id']} — {ready['title']}")
        return "\n".join(lines)
