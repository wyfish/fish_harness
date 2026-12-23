"""Skill learning, usage accounting, curation and learning journal.

Borrows Hermes' learning loop in a dependency-free form:

* authoring standards enforced on ``skill_manage`` writes;
* a usage ledger (views / created_by / last_used / related_skills / state);
* a curator that ages managed skills active -> stale -> archived (recoverable,
  never deleted), flags duplicate descriptions and can merge skills;
* the ``/learn`` prompt that turns a topic or sources into a skill;
* a turn journal that detects repeated tool workflows as learning candidates,
  drafts skills from accepted candidates, and renders the learning graph.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import shutil
import threading
import uuid
from datetime import datetime, timedelta, timezone

STANDARD_MAX_DESC = 60
_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
MARKETING_WORDS = ("powerful", "comprehensive", "seamless", "advanced", "robust",
                   "ultimate", "revolutionary", "cutting-edge", "best-in-class")
_MARKETING_RE = re.compile(r"\b(" + "|".join(re.escape(w) for w in MARKETING_WORDS) + r")\b", re.I)
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {"the", "and", "for", "with", "from", "that", "this", "into", "your", "you",
              "are", "was", "were", "use", "uses", "using", "run", "runs", "via", "not",
              "but", "all", "can", "any", "has", "have", "its", "our", "out", "per"}

SEP = "\n§\n"


def _utc(now=None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if isinstance(now, str):
        text = now.replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    return now if now.tzinfo else now.replace(tzinfo=timezone.utc)


def _iso(now=None) -> str:
    return _utc(now).isoformat()


def _atomic_write(path: pathlib.Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------------------
# authoring standards
# ---------------------------------------------------------------------------

def validate_skill(name: str, description: str, body: str) -> list[str]:
    """Return a list of standard violations (empty means valid)."""
    errors: list[str] = []
    name = str(name or "")
    if not _NAME_RE.match(name):
        errors.append("name must match ^[a-z0-9][a-z0-9_-]{0,63}$ (lowercase, digits, hyphen, underscore)")
    description = str(description or "").strip()
    if not description:
        errors.append("description is required")
    else:
        if "\n" in description or "\r" in description:
            errors.append("description must be a single line")
        if len(description) > STANDARD_MAX_DESC:
            errors.append(f"description must be <= {STANDARD_MAX_DESC} characters (got {len(description)})")
        if not description.endswith("."):
            errors.append(f"description must end with a period (limit {STANDARD_MAX_DESC} chars)")
        marketing = sorted(set(m.group(1).lower() for m in _MARKETING_RE.finditer(description)))
        if marketing:
            errors.append("description must not contain marketing words: " + ", ".join(marketing))
    if not str(body or "").strip():
        errors.append("body must not be empty")
    return errors


def authoring_guidelines() -> str:
    return f"""Skill authoring standards (enforced by skill_manage):
- name: lowercase-hyphenated, <=64 chars, no spaces.
- description: ONE sentence, <= {STANDARD_MAX_DESC} characters, ends with a period; state the capability, not the implementation; no marketing words ({", ".join(MARKETING_WORDS[:5])}); do not repeat the skill name.
- body: concise markdown with when to use, concrete steps, pitfalls and verification. Put long material in references/ files (skill_view supports a file parameter) and keep SKILL.md an index.
- metadata: author=fish_harness, version=0.1.0; pass related_skills to link sibling skills.
"""


def build_learn_prompt(topic: str, sources: list[str] | None = None,
                       existing_skills: list[str] | None = None) -> str:
    sources = [str(s) for s in (sources or []) if str(s).strip()]
    unit = "## Sources" if len(sources) != 1 else "## Source"
    source_block = "\n".join(f"- {s}" for s in sources) if sources else "- (none provided: inspect the workspace and conversation context)"
    existing = ", ".join(existing_skills or []) or "(none)"
    return (
        f"# Learn a reusable skill\n\n"
        f"Topic: {topic}\n\n"
        f"You are authoring ONE reusable skill from the material below. Gather the facts first with your "
        f"existing tools (read_file, grep, shell, session_search) before writing; do not guess. "
        f"Check the existing skills list first: if a related skill already exists, update it instead of "
        f"creating a duplicate and link it with related_skills.\n\n"
        f"{unit}\n{source_block}\n\n"
        f"Existing skills: {existing}\n\n"
        f"Deliverable: call skill_manage with action=create (or action=update) using:\n"
        f"- a lowercase-hyphenated name;\n"
        f"- a single-sentence description of at most {STANDARD_MAX_DESC} characters ending with a period;\n"
        f"- a markdown body with: When to use, Procedure (numbered steps), Pitfalls, Verification;\n"
        f"- optional related_skills and references/ files for long knowledge-base material.\n\n"
        f"{authoring_guidelines()}\n"
        f"Do not include secrets, credentials or environment-specific absolute paths. "
        f"Finish by replying with the saved skill name and one line on what it covers."
    )


# ---------------------------------------------------------------------------
# usage ledger
# ---------------------------------------------------------------------------

class SkillLedger:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.path = self.home / "skills" / ".usage.json"
        self._lock = threading.RLock()
        self._data = self._load()

    def _load(self) -> dict:
        if self.path.is_file():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("skills"), dict):
                    return data
            except (OSError, ValueError):
                pass
        return {"skills": {}}

    def _persist(self) -> None:
        _atomic_write(self.path, json.dumps(self._data, ensure_ascii=False, indent=2) + "\n")

    def all(self) -> dict:
        with self._lock:
            return {name: dict(entry) for name, entry in self._data["skills"].items()}

    def get(self, name: str) -> dict | None:
        with self._lock:
            entry = self._data["skills"].get(name)
            return dict(entry) if entry else None

    def _ensure(self, name: str, now=None) -> dict:
        entry = self._data["skills"].get(name)
        if entry is None:
            stamp = _iso(now)
            entry = {"views": 0, "created": stamp, "last_used": stamp, "created_by": "user",
                     "source_session": None, "version": "0.1.0", "related_skills": [],
                     "pinned": False, "state": "active", "description": "", "archive_path": None}
            self._data["skills"][name] = entry
        return entry

    def record_save(self, name: str, description: str = "", created_by: str = "agent",
                    session_id: str | None = None, related_skills: list | None = None,
                    version: str = "0.1.0", now=None, last_used=None) -> dict:
        with self._lock:
            entry = self._ensure(name, now=now)
            entry["description"] = description or entry.get("description", "")
            if created_by:
                entry["created_by"] = created_by
            entry["version"] = version
            if related_skills is not None:
                entry["related_skills"] = list(related_skills)
            if session_id is not None:
                entry["source_session"] = session_id
            if entry.get("state") == "archived" and last_used is None:
                entry["state"] = "active"
                entry["archive_path"] = None
            entry["last_used"] = _iso(last_used if last_used is not None else now)
            self._persist()
            return dict(entry)

    def record_use(self, name: str, session_id: str | None = None, now=None) -> dict:
        with self._lock:
            entry = self._ensure(name, now=now)
            entry["views"] = int(entry.get("views", 0)) + 1
            entry["last_used"] = _iso(now)
            if session_id is not None:
                entry["last_session"] = session_id
            self._persist()
            return dict(entry)

    def pin(self, name: str, pinned: bool = True) -> dict:
        with self._lock:
            entry = self._ensure(name)
            entry["pinned"] = bool(pinned)
            self._persist()
            return dict(entry)

    def set_state(self, name: str, state: str) -> dict:
        with self._lock:
            entry = self._ensure(name)
            entry["state"] = state
            if state != "archived":
                entry["archive_path"] = None
            self._persist()
            return dict(entry)

    def record_archive(self, name: str, archive_path) -> dict:
        with self._lock:
            entry = self._ensure(name)
            entry["state"] = "archived"
            entry["archive_path"] = str(archive_path)
            self._persist()
            return dict(entry)


# ---------------------------------------------------------------------------
# curator
# ---------------------------------------------------------------------------

def _tokens(text: str) -> set:
    return {token for token in _TOKEN_RE.findall(str(text or "").lower())
            if len(token) >= 3 and token not in _STOPWORDS}


def _jaccard(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _archive_dir(library, name: str, now=None) -> pathlib.Path:
    skill = library.get(name)
    root = pathlib.Path(skill.root) if skill is not None and skill.root else library.roots[0]
    archive_root = root / ".archive"
    archive_root.mkdir(parents=True, exist_ok=True)
    dest = archive_root / name
    if dest.exists():
        dest = archive_root / f"{name}-{int(_utc(now).timestamp())}"
    shutil.move(str(skill.path.parent), str(dest))
    return dest


class SkillCurator:
    def __init__(self, home, library, ledger: SkillLedger | None = None, stale_after_days: int = 14,
                 archive_after_days: int = 30, interval_hours: int = 168, min_idle_hours: int = 2,
                 clock=None):
        self.home = pathlib.Path(home)
        self.library = library
        self.ledger = ledger or SkillLedger(home)
        self.stale_after_days = stale_after_days
        self.archive_after_days = archive_after_days
        self.interval_hours = interval_hours
        self.min_idle_hours = min_idle_hours
        self.state_path = self.home / "skills" / ".curator_state.json"
        self.proposals_path = self.home / "skills" / ".curator_proposals.json"

    def _read_state(self) -> dict:
        if self.state_path.is_file():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
        return {}

    def _write_state(self, state: dict) -> None:
        _atomic_write(self.state_path, json.dumps(state, ensure_ascii=False, indent=2) + "\n")

    def _idle_days(self, entry: dict, now: datetime) -> float:
        stamp = entry.get("last_used") or entry.get("created")
        if not stamp:
            return 0.0
        try:
            delta = now - _utc(stamp)
        except ValueError:
            return 0.0
        return max(0.0, delta.total_seconds() / 86400.0)

    def apply_transitions(self, now=None) -> dict:
        now = _utc(now)
        result = {"stale": [], "archived": []}
        for name, entry in self.ledger.all().items():
            if entry.get("pinned") or entry.get("state") == "archived":
                continue
            idle = self._idle_days(entry, now)
            if idle >= self.archive_after_days:
                if self.library.get(name) is not None:
                    dest = _archive_dir(self.library, name, now=now)
                    self.ledger.record_archive(name, dest)
                else:
                    self.ledger.set_state(name, "archived")
                result["archived"].append(name)
            elif idle >= self.stale_after_days and entry.get("state") != "stale":
                self.ledger.set_state(name, "stale")
                result["stale"].append(name)
        return result

    def proposals(self) -> list[dict]:
        entries = [(name, entry) for name, entry in self.ledger.all().items()
                   if entry.get("state") != "archived"]
        descriptions = {}
        for name, entry in entries:
            description = entry.get("description") or ""
            if not description:
                skill = self.library.get(name)
                description = skill.description if skill is not None else ""
            descriptions[name] = description
        found: list[dict] = []
        names = sorted(descriptions)
        for i, first in enumerate(names):
            for second in names[i + 1:]:
                score = _jaccard(_tokens(descriptions[first]), _tokens(descriptions[second]))
                if score >= 0.6:
                    found.append({"skills": [first, second], "reason": "similar descriptions",
                                  "similarity": round(score, 2)})
        return found

    def save_proposals(self, proposals: list[dict]) -> pathlib.Path:
        _atomic_write(self.proposals_path,
                      json.dumps({"proposals": proposals}, ensure_ascii=False, indent=2) + "\n")
        return self.proposals_path

    def maybe_run(self, now=None) -> dict:
        now = _utc(now)
        state = self._read_state()
        last = state.get("last_run")
        if last:
            try:
                if now - _utc(last) < timedelta(hours=self.interval_hours):
                    return {"ran": False, "stale": [], "archived": [], "proposals": []}
            except ValueError:
                pass
        transitions = self.apply_transitions(now=now)
        proposals = self.proposals()
        if proposals:
            self.save_proposals(proposals)
        state.update({"last_run": now.isoformat(),
                      "runs": int(state.get("runs", 0)) + 1})
        self._write_state(state)
        return {"ran": True, "stale": transitions["stale"], "archived": transitions["archived"],
                "proposals": proposals}


def merge_skills(library, ledger: SkillLedger, primary: str, secondary: str) -> dict:
    primary_skill = library.get(primary)
    secondary_skill = library.get(secondary)
    if primary_skill is None:
        raise KeyError(f"unknown primary skill: {primary}")
    if secondary_skill is None:
        raise KeyError(f"unknown secondary skill: {secondary}")
    if primary == secondary:
        raise ValueError("cannot merge a skill into itself")
    entry = ledger.get(primary) or {}
    related = list(entry.get("related_skills") or [])
    if secondary not in related:
        related.append(secondary)
    body = (primary_skill.body.rstrip() + f"\n\n## Merged from {secondary}\n\n"
            + secondary_skill.body.strip())
    version = str(entry.get("version") or "0.1.0")
    extra = {"version": version, "author": primary_skill.meta.get("author", "fish_harness"),
             "related_skills": ", ".join(related)}
    library.save(primary, primary_skill.description, body, extra=extra)
    dest = _archive_dir(library, secondary)
    ledger.record_save(primary, primary_skill.description,
                       created_by=entry.get("created_by", "agent"),
                       related_skills=related, version=version)
    ledger.record_archive(secondary, dest)
    return {"primary": f"{primary} (merged from {secondary})", "name": primary,
            "secondary": secondary, "related_skills": related, "archived_to": str(dest)}


# ---------------------------------------------------------------------------
# learning journal + candidates + graph
# ---------------------------------------------------------------------------

class LearningJournal:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.dir = self.home / "learning"
        self.events_path = self.dir / "events.jsonl"
        self.candidates_path = self.dir / "candidates.json"
        self._lock = threading.RLock()

    def events(self) -> list[dict]:
        if not self.events_path.is_file():
            return []
        out = []
        for line in self.events_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out

    def _stored_candidates(self) -> dict:
        if self.candidates_path.is_file():
            try:
                data = json.loads(self.candidates_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except (OSError, ValueError):
                pass
        return {}

    def _save_candidates(self, mapping: dict) -> None:
        _atomic_write(self.candidates_path, json.dumps(mapping, ensure_ascii=False, indent=2) + "\n")

    def record_turn(self, session_id: str, user_text: str, outcome: str = "completed",
                    tools_used=None, skills_used=None, files_touched=None, errors: int = 0,
                    summary: str | None = None, now=None) -> dict:
        tools = [str(t) for t in (tools_used or []) if t]
        event = {
            "id": uuid.uuid4().hex[:12],
            "ts": _iso(now),
            "session_id": session_id,
            "user_text": str(user_text or "")[:2000],
            "outcome": outcome,
            "tools_used": tools,
            "skills_used": [str(s) for s in (skills_used or [])],
            "files_touched": [str(f) for f in (files_touched or [])],
            "errors": int(errors or 0),
            "summary": summary,
            "signature": ",".join(tools),
        }
        with self._lock:
            self.dir.mkdir(parents=True, exist_ok=True)
            try:
                from .platform_utils import rotate_jsonl
                rotate_jsonl(self.events_path, 5_000_000, backup_count=2)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
            with self.events_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._refresh_candidates()
        return event

    def _derive(self, min_repeats: int = 2, min_tools: int = 3) -> dict:
        events = self.events()
        grouped: dict[str, list[dict]] = {}
        for event in events:
            tools = event.get("tools_used") or []
            if event.get("outcome") != "completed" or len(tools) < min_tools:
                continue
            grouped.setdefault(event.get("signature") or ",".join(tools), []).append(event)
        stored = self._stored_candidates()
        derived: dict[str, dict] = {}
        for signature, group in grouped.items():
            if len(group) < min_repeats:
                continue
            candidate_id = hashlib.sha1(signature.encode("utf-8")).hexdigest()[:10]
            tools = group[0]["tools_used"]
            files: list[str] = []
            for event in group:
                for path in event.get("files_touched") or []:
                    if path not in files:
                        files.append(path)
            slug_bits = [tools[-1]] + ([pathlib.Path(files[0]).stem] if files else [])
            suggested = "learned-" + "-".join(re.findall(r"[a-z0-9]+", "-".join(slug_bits).lower()))[:48].strip("-")
            suggested = suggested.rstrip("-") or "learned-workflow"
            prior = stored.get(candidate_id) or {}
            derived[candidate_id] = {
                "id": candidate_id,
                "signature": signature,
                "count": len(group),
                "tools_used": tools,
                "files_touched": files,
                "sessions": sorted({event["session_id"] for event in group}),
                "sample_tasks": [event.get("user_text", "")[:160] for event in group[:3]],
                "suggested_name": suggested,
                "title": "Workflow using " + " -> ".join(tools),
                "status": prior.get("status", "pending"),
                "skill": prior.get("skill"),
                "first_seen": min(event["ts"] for event in group),
                "last_seen": max(event["ts"] for event in group),
            }
        return derived

    def _refresh_candidates(self) -> dict:
        with self._lock:
            derived = self._derive()
            self._save_candidates(derived)
            return derived

    def candidates(self, min_repeats: int = 2, min_tools: int = 3) -> list[dict]:
        with self._lock:
            stored = self._stored_candidates()
            derived = self._derive(min_repeats=min_repeats, min_tools=min_tools)
            for candidate_id, candidate in derived.items():
                prior = stored.get(candidate_id)
                if prior:
                    candidate["status"] = prior.get("status", "pending")
                    candidate["skill"] = prior.get("skill")
            merged = dict(stored)
            merged.update(derived)
            self._save_candidates(merged)
            return sorted(derived.values(), key=lambda item: (-item["count"], item["id"]))

    def dismiss(self, candidate_id: str) -> bool:
        with self._lock:
            mapping = self._stored_candidates()
            self.candidates()
            mapping = self._stored_candidates()
            if candidate_id not in mapping:
                return False
            mapping[candidate_id]["status"] = "dismissed"
            self._save_candidates(mapping)
            return True

    def accept(self, candidate_id: str, library, ledger: SkillLedger,
               session_id: str | None = None) -> dict:
        matches = [c for c in self.candidates() if c["id"] == candidate_id]
        if not matches:
            raise KeyError(f"unknown learning candidate: {candidate_id}")
        candidate = matches[0]
        if candidate.get("status") == "accepted" and candidate.get("skill"):
            return {"skill": candidate["skill"], "candidate_id": candidate_id, "already": True}
        name = candidate["suggested_name"]
        if not _NAME_RE.match(name):
            name = "learned-workflow"
        tools = candidate.get("tools_used") or []
        files = candidate.get("files_touched") or []
        samples = candidate.get("sample_tasks") or []
        description = f"Repeatable {' / '.join(tools[:2])} workflow.".strip()
        if len(description) > STANDARD_MAX_DESC or not description.endswith("."):
            description = "Learned reusable workflow."
        body_lines = [
            f"# {candidate['title']}",
            "",
            "## When to use",
            f"Observed {candidate['count']} times across sessions ({', '.join(candidate['sessions'][:4])}).",
        ]
        for sample in samples:
            body_lines.append(f"- example task: {sample}")
        body_lines += ["", "## Procedure"]
        for index, tool in enumerate(tools, start=1):
            body_lines.append(f"{index}. Use `{tool}`")
        if files:
            body_lines += ["", "## Files", *[f"- {path}" for path in files]]
        body_lines += [
            "", "## Pitfalls",
            "- Check the files and commands above before repeating the workflow; confirm assumptions with tools.",
            "", "## Verification",
            "- Re-run the checks you used in the original turns and confirm the outcome before finishing.",
        ]
        body = "\n".join(body_lines)
        try:
            extra = {"version": "0.1.0", "author": "fish_harness", "created_by": "learned",
                     "source_session": session_id or ""}
            path = library.save(name, description, body, extra=extra)
        except FileExistsError:
            raise
        ledger.record_save(name, description, created_by="learned", session_id=session_id,
                           related_skills=[], version="0.1.0")
        mapping = self._stored_candidates()
        self.candidates()
        mapping = self._stored_candidates()
        mapping[candidate_id] = dict(candidate)
        mapping[candidate_id]["status"] = "accepted"
        mapping[candidate_id]["skill"] = name
        self._save_candidates(mapping)
        return {"skill": name, "path": str(path), "candidate_id": candidate_id,
                "description": description}

    def graph(self, ledger: SkillLedger | None = None, library=None, memory_store=None) -> dict:
        from .memory import MemoryStore
        from .skills import SkillLibrary

        ledger = ledger or SkillLedger(self.home)
        library = library or SkillLibrary([self.home / "skills"])
        memory_store = memory_store or MemoryStore(self.home)
        nodes: list[dict] = []
        edges: list[dict] = []
        entries = ledger.all()
        library_skills = {entry["name"]: entry for entry in library.list()}
        names = sorted(set(entries) | set(library_skills))
        skill_texts: dict[str, set] = {}
        for name in names:
            entry = entries.get(name, {})
            skill = library.get(name)
            description = entry.get("description") or (skill.description if skill is not None else "")
            body = skill.body if skill is not None else ""
            nodes.append({"id": f"skill:{name}", "type": "skill", "label": name,
                          "description": description, "state": entry.get("state", "active"),
                          "created_by": entry.get("created_by", "user"),
                          "views": entry.get("views", 0), "pinned": bool(entry.get("pinned"))})
            skill_texts[name] = _tokens(name.replace("-", " ") + " " + description + " " + body[:800])
            for related in entry.get("related_skills") or []:
                edges.append({"source": f"skill:{name}", "target": f"skill:{related}", "kind": "related"})
        memory_text = memory_store.read("memory")
        entries_list = [chunk for chunk in memory_text.split(SEP) if chunk.strip()]
        for index, chunk in enumerate(entries_list):
            node_id = f"memory:{index}"
            nodes.append({"id": node_id, "type": "memory", "label": chunk.strip()[:80], "content": chunk.strip()})
            terms = _tokens(chunk)
            for name in names:
                overlap = sorted(terms & skill_texts.get(name, set()))
                if overlap:
                    edges.append({"source": node_id, "target": f"skill:{name}", "kind": "overlap",
                                  "terms": overlap[:5]})
        return {"nodes": nodes, "edges": edges}


def learn_with_agent(agent, topic: str, sources: list[str] | None = None,
                     existing_skills: list[str] | None = None) -> str:
    return agent.run(build_learn_prompt(topic, sources, existing_skills))
