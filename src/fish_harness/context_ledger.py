"""ContextFactLedger and drift guards (Phase 4).

Facts are extracted deterministically with raw-event provenance; pinned facts
(user constraints/acceptance) are verified against every summary and injected
back into a visible Verified facts block when the summary omitted them.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field, asdict

from .context_retention import redact_text

_PATH_RE = re.compile(r"(?<![\w/.:-])(?:~?/)?(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+"
                      r"(?:\.[A-Za-z0-9]{1,8})?")
_FILE_RE = re.compile(r"(?<![\w/.-])[A-Za-z0-9_-]+\.(?:py|md|json|toml|ya?ml|sh|ts|tsx|js|sql|txt)")
_CMD_RE = re.compile(r"\b(?:pytest|python3(?:\.\d+)?|npm|unittest|git|fish)\b[^\n,;。；]*")
_CONSTRAINT_MARKERS = re.compile(
    r"(必须|不要|不能|禁止|验收|acceptance|must\b|never\b|always\b|do not\b|required\b)",
    re.IGNORECASE)
_ACCEPTANCE_MARKERS = re.compile(
    r"(验收|acceptance criteria|done when|pass criteria|definition of done|必须通过)",
    re.IGNORECASE)
_DECISION_MARKERS = re.compile(
    r"(决定|采用|改用|decision|decided|we will use|use .+ instead)",
    re.IGNORECASE)
_OPEN_TASK_MARKERS = re.compile(
    r"(待办|未完成|下一步|todo|follow[- ]?up|remaining work|open task)",
    re.IGNORECASE)
_SENTENCE_SPLIT = re.compile(r"[。；;\n]+")
_ANCHOR_PATTERNS = (
    re.compile(r"\b(?:sa-\d+-[A-Za-z0-9]+|(?:task|job|deleg|op|run)-[A-Za-z0-9][A-Za-z0-9-]{3,})\b"),
    re.compile(r"\b(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b"),
    re.compile(r"\b[A-Z][A-Z0-9]{2,}(?:_[A-Z0-9]+)+\b"),
    re.compile(r"`[a-z][a-z0-9]*(?:_[a-z0-9]+)+`"),
    re.compile(r"(?<!\w)#\d+\b"),
    re.compile(r"\b[A-Za-z][A-Za-z0-9]*Error\b"),
)


def extract_anchors(messages, limit: int = 40) -> list[str]:
    """Collect stable identifiers that summaries should not silently drop."""
    seen: list[str] = []

    def add(value: str) -> bool:
        value = str(value or "").strip().strip("`").strip()
        if not value:
            return False
        if any(value in existing or existing in value for existing in seen):
            return False
        seen.append(value[:120])
        return len(seen) >= limit

    for message in messages or []:
        if getattr(message, "role", "") not in ("user", "assistant", "tool"):
            continue
        content = str(getattr(message, "content", "") or "")
        # Carry forward anchors already indexed by a previous compaction summary.
        lines = content.splitlines()
        for index, line in enumerate(lines):
            if "Anchors (auto-indexed):" in line:
                for follow in lines[index + 1:]:
                    stripped = follow.strip()
                    if stripped.startswith("- "):
                        if add(stripped[2:]):
                            return seen
                    elif stripped:
                        break
        if content.startswith("[compaction summary]"):
            continue
        for pattern in _ANCHOR_PATTERNS:
            for match in pattern.findall(content):
                if add(match):
                    return seen
    return seen


def ensure_anchors(summary: str, anchors, *, max_extra_chars: int | None = None) -> str:
    text = str(summary or "")
    missing = [a for a in (anchors or []) if a and a not in text]
    if not missing:
        return text
    header = "\n\nAnchors (auto-indexed):\n"
    budget = None if max_extra_chars is None else max(0, int(max_extra_chars))
    used = len(header)
    lines: list[str] = []
    for anchor in missing:
        line = f"- {anchor}"
        cost = len(line) + 1
        if budget is not None:
            room = budget - used - 1
            if room <= 0:
                break
            if cost > room:
                if not lines and room > 20:
                    lines.append(line[:room])
                break
        lines.append(line)
        used += cost
    if not lines:
        return text
    return (text + header + "\n".join(lines)).strip()


def _fact_id(kind: str, key: str, text: str) -> str:
    return hashlib.sha256(f"{kind}\x00{key}\x00{text}".encode("utf-8")).hexdigest()[:16]


def _norm_text(value) -> str:
    return " ".join(str(value or "").split())


def _visible_text(fact: "ContextFact") -> str:
    """Redacted fact text that is safe to re-inject into a summary."""
    return redact_text(fact.text)[0]


@dataclass
class ContextFact:
    kind: str
    key: str
    text: str
    provenance: list = field(default_factory=list)
    pinned: bool = False
    confidence: float = 1.0
    source_kind: str = "deterministic"
    conflict_with: list = field(default_factory=list)
    fact_id: str = ""

    def __post_init__(self):
        if not self.fact_id:
            self.fact_id = _fact_id(self.kind, self.key, self.text)

    def to_dict(self) -> dict:
        return asdict(self)


def _provenance(message) -> list:
    seq = getattr(message, "seq", None)
    return [seq] if isinstance(seq, int) else []


def extract_facts(messages) -> list[ContextFact]:
    facts: list[ContextFact] = []
    for message in messages or []:
        role = getattr(message, "role", "")
        content = str(getattr(message, "content", "") or "")
        if content.startswith("[compaction summary]"):
            continue
        seqs = _provenance(message)
        if role == "user":
            for sentence in _SENTENCE_SPLIT.split(content):
                sentence = sentence.strip().lstrip("-*").strip()
                if not sentence:
                    continue
                kind = ""
                pinned = False
                if _ACCEPTANCE_MARKERS.search(sentence):
                    kind, pinned = "acceptance", True
                elif _DECISION_MARKERS.search(sentence):
                    kind = "decision"
                elif _OPEN_TASK_MARKERS.search(sentence):
                    kind = "open_task"
                elif _CONSTRAINT_MARKERS.search(sentence):
                    kind, pinned = "user_constraint", True
                if kind:
                    facts.append(ContextFact(
                        kind=kind, key=sentence[:80], text=sentence[:400],
                        provenance=seqs, pinned=pinned))
            for match in set(_PATH_RE.findall(content) + _FILE_RE.findall(content)):
                facts.append(ContextFact(kind="file_path", key=match, text=match,
                                         provenance=seqs))
            for match in set(_CMD_RE.findall(content)):
                command = match.strip()
                if command:
                    facts.append(ContextFact(kind="command", key=command[:100],
                                             text=command[:300], provenance=seqs))
        elif role == "tool":
            for line in content.splitlines():
                if re.search(r"\b(?:Error|Exception|Traceback)\b", line):
                    snippet = line.strip()[:300]
                    if snippet:
                        facts.append(ContextFact(kind="error_fix", key=snippet[:100],
                                                 text=snippet, provenance=seqs))
    return facts


class ContextFactLedger:
    def __init__(self, *, max_facts: int = 200, max_chars: int = 20000):
        self.max_facts = max(1, int(max_facts or 1))
        self.max_chars = max(200, int(max_chars or 200))
        self._facts: dict[str, ContextFact] = {}

    def add(self, fact: ContextFact) -> ContextFact:
        self._facts[fact.fact_id] = fact
        for other in list(self._facts.values()):
            if other.fact_id == fact.fact_id:
                continue
            if other.kind == fact.kind and other.key == fact.key and other.text != fact.text:
                if other.fact_id not in fact.conflict_with:
                    fact.conflict_with.append(other.fact_id)
                if fact.fact_id not in other.conflict_with:
                    other.conflict_with.append(fact.fact_id)
        self._enforce_budget()
        return fact

    def ingest(self, messages) -> list[ContextFact]:
        added = []
        for fact in extract_facts(messages):
            before = set(self._facts)
            self.add(fact)
            if fact.fact_id not in before:
                added.append(fact)
        return added

    def all(self) -> list[ContextFact]:
        return list(self._facts.values())

    def pinned(self) -> list[ContextFact]:
        return [f for f in self._facts.values() if f.pinned]

    def _enforce_budget(self) -> None:
        facts = list(self._facts.values())
        if len(facts) > self.max_facts:
            ranked = sorted(facts, key=lambda f: (not f.pinned, -f.confidence))
            kept = {f.fact_id for f in ranked[:self.max_facts]}
            self._facts = {k: v for k, v in self._facts.items() if k in kept}
            facts = list(self._facts.values())
        while len(facts) > 1 and sum(len(f.text) for f in facts) > self.max_chars:
            # Non-pinned facts are evicted first; when every remaining fact is
            # pinned the lowest-confidence pinned fact is dropped so the hard
            # character budget still holds.
            victim = sorted(facts, key=lambda f: (f.pinned, f.confidence))[0]
            self._facts.pop(victim.fact_id, None)
            facts = list(self._facts.values())

    def verify_summary(self, summary: str) -> list[ContextFact]:
        text = _norm_text(summary)
        return [f for f in self.pinned() if _norm_text(_visible_text(f)) not in text]

    def missing_facts(self, summary: str) -> list["ContextFact"]:
        text = _norm_text(summary)
        return [f for f in self.all() if _norm_text(_visible_text(f)) not in text]

    def ensure_pinned(self, summary: str, *, limit: int = 40,
                      max_extra_chars: int | None = None) -> str:
        missing_all = self.missing_facts(summary)
        if not missing_all:
            return str(summary or "")
        # Pinned facts come first, then remaining regular facts until the
        # configured character budget is exhausted.
        missing = ([f for f in missing_all if f.pinned]
                   + [f for f in missing_all if not f.pinned])
        base = str(summary or "")
        header = "\n\nVerified facts (pinned ledger):\n"
        budget = None if max_extra_chars is None else max(0, int(max_extra_chars))
        used = len(header)
        lines: list[str] = []
        for fact in missing[:limit]:
            line = f"- {_visible_text(fact)}"
            cost = len(line) + 1
            if budget is not None:
                room = budget - used - 1
                if room <= 0:
                    break
                if cost > room:
                    if not lines and room > 24:
                        lines.append(line[:room])
                    break
            lines.append(line)
            used += cost
        if not lines:
            return base
        return (base + header + "\n".join(lines)).strip()

    def to_dict(self) -> dict:
        return {"facts": [f.to_dict() for f in self._facts.values()],
                "max_facts": self.max_facts, "max_chars": self.max_chars}

    @classmethod
    def from_dict(cls, data: dict | None) -> "ContextFactLedger":
        data = data if isinstance(data, dict) else {}
        try:
            max_facts = int(data.get("max_facts") or 200)
        except (TypeError, ValueError):
            max_facts = 200
        try:
            max_chars = int(data.get("max_chars") or 20000)
        except (TypeError, ValueError):
            max_chars = 20000
        ledger = cls(max_facts=max(1, min(max_facts, 5000)),
                     max_chars=max(200, min(max_chars, 500000)))
        for row in data.get("facts") or []:
            if isinstance(row, dict):
                if not isinstance(row.get("kind"), str) or not isinstance(row.get("key"), str) \
                        or not isinstance(row.get("text"), str):
                    continue
                provenance = row.get("provenance")
                if not isinstance(provenance, (list, tuple)):
                    provenance = []
                provenance = [item for item in provenance if isinstance(item, int)]
                try:
                    confidence = float(row.get("confidence", 1.0))
                except (TypeError, ValueError):
                    confidence = 1.0
                conflict = row.get("conflict_with")
                if not isinstance(conflict, (list, tuple)):
                    conflict = []
                ledger.add(ContextFact(
                    kind=row["kind"], key=row["key"], text=row["text"],
                    provenance=provenance, pinned=bool(row.get("pinned", False)),
                    confidence=confidence, source_kind=str(row.get("source_kind") or "deterministic"),
                    conflict_with=[str(item) for item in conflict],
                    fact_id=str(row.get("fact_id") or "")))
        return ledger

    def drift_report(self, summary: str | None = None) -> dict:
        conflict = [f.to_dict() for f in self.all() if f.conflict_with]
        missing = self.verify_summary(summary) if summary is not None else []
        return {"fact_count": len(self._facts), "pinned_count": len(self.pinned()),
                "conflict_count": len(conflict), "missing_pinned": [f.fact_id for f in missing],
                "conflicts": conflict,
                "drift": bool(conflict or missing)}

    def verify_provenance(self, events) -> dict:
        """Check that every fact's provenance seq exists and its text is grounded."""
        by_seq = {}
        for event in events or []:
            seq = getattr(event, "seq", None)
            if isinstance(seq, int):
                data = getattr(event, "data", {}) or {}
                haystack = _norm_text(" ".join(str(data.get(k, "")) for k in ("text", "content")))
                by_seq[seq] = haystack
        invalid = []
        valid = []
        for fact in self._facts.values():
            if not fact.provenance:
                invalid.append(fact.fact_id)
                continue
            ok = True
            probe = _norm_text(fact.text)
            for seq in fact.provenance:
                haystack = by_seq.get(seq)
                if haystack is None:
                    ok = False
                    break
                if probe and probe not in haystack:
                    ok = False
                    break
            (valid if ok else invalid).append(fact.fact_id)
        return {"valid": len(valid), "invalid": len(invalid),
                "invalid_ids": invalid, "ok": not invalid}

    def prune_unverified(self, events) -> int:
        report = self.verify_provenance(events)
        removed = 0
        for fact_id in report.get("invalid_ids") or []:
            if self._facts.pop(fact_id, None) is not None:
                removed += 1
        return removed

    def reground(self, events) -> dict:
        """Re-verify every fact against raw events and drop ungrounded ones."""
        report = self.verify_provenance(events)
        removed = 0
        for fact_id in report.get("invalid_ids") or []:
            if self._facts.pop(fact_id, None) is not None:
                removed += 1
        drift = self.drift_report()
        return {
            "verified": int(report.get("valid", 0)),
            "invalid": int(report.get("invalid", 0)),
            "pruned": removed,
            "pinned_count": drift.get("pinned_count", 0),
            "conflict_count": drift.get("conflict_count", 0),
            "missing_pinned": drift.get("missing_pinned", []),
            "drift": bool(report.get("invalid") or drift.get("drift")),
        }

    def save_atomic(self, path) -> None:
        """Atomically persist the ledger (0600, tmp + fsync + replace)."""
        import json
        import os
        import pathlib
        import uuid
        target = pathlib.Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
