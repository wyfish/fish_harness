"""Skills: progressive-disclosure SKILL.md libraries (Hermes-compatible).

Level 0 lists name + description only; level 1 loads the full body via
``get()``; level 2 reads linked reference files via ``read_file()``.
Project skills shadow user skills; ``save()`` creates/updates a skill.
"""
from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass, field

_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


@dataclass
class Skill:
    name: str
    description: str
    body: str
    path: pathlib.Path
    meta: dict = field(default_factory=dict)
    root: pathlib.Path | None = None


def parse_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---"):
        return {}, text
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, text
    meta: dict = {}
    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
        line = lines[index]
        if ":" in line:
            key, value = line.split(":", 1)
            meta[key.strip()] = value.strip().strip('"').strip("'")
    if end is None:
        return {}, text
    body = "\n".join(lines[end + 1:]).strip()
    return meta, body


def render_skill(name: str, description: str, body: str, extra: dict | None = None) -> str:
    lines = ["---", f"name: {name}", f"description: {description}"]
    for key, value in (extra or {}).items():
        lines.append(f"{key}: {value}")
    lines.append("---")
    lines.append("")
    lines.append(body.strip())
    lines.append("")
    return "\n".join(lines)


class SkillLibrary:
    def __init__(self, roots, allowed=None, extra=None, user_root=None, save_root=None):
        self.roots = [pathlib.Path(root) for root in roots]
        self.allowed = set(allowed) if allowed is not None else None
        self.extra = extra if extra is not None else {}
        self.user_root = pathlib.Path(user_root) if user_root is not None else None
        self.save_root = pathlib.Path(save_root) if save_root is not None else None

    def _scan(self) -> dict[str, Skill]:
        found: dict[str, Skill] = {}
        for root in self.roots:
            if not root.is_dir():
                continue
            candidates = sorted(set(root.glob("*/SKILL.md")) | set(root.glob("*/*/SKILL.md")))
            for skill_md in candidates:
                try:
                    rel_parts = skill_md.relative_to(root).parts
                except ValueError:
                    continue
                if any(part.startswith(".") for part in rel_parts):
                    continue
                try:
                    text = skill_md.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                meta, body = parse_frontmatter(text)
                name = meta.get("name") or skill_md.parent.name
                if self.allowed is not None and name not in self.allowed:
                    continue
                if name in found:
                    continue  # earlier (project) root wins
                found[name] = Skill(name=name, description=meta.get("description", ""),
                                    body=body, path=skill_md, meta=meta, root=root)
        for name, skill in (self.extra or {}).items():
            if self.allowed is not None and name not in self.allowed:
                continue
            found.setdefault(name, skill)
        return found

    def list(self) -> list[dict]:
        skills = self._scan()
        return [{"name": s.name, "description": s.description, "path": str(s.path)}
                for _, s in sorted(skills.items())]

    def get(self, name: str) -> Skill | None:
        return self._scan().get(name)

    def read_file(self, name: str, relpath: str) -> str:
        skill = self.get(name)
        if skill is None:
            raise KeyError(name)
        rel = pathlib.Path(relpath)
        if rel.is_absolute() or ".." in rel.parts:
            raise ValueError(f"path escapes skill directory: {relpath}")
        base = skill.path.parent.resolve()
        target = (base / rel).resolve()
        if base not in target.parents and target != base:
            raise ValueError(f"path escapes skill directory: {relpath}")
        if not target.is_file():
            raise FileNotFoundError(relpath)
        return target.read_text(encoding="utf-8", errors="replace")

    def _default_save_root_index(self) -> int:
        """Prefer the user skills root (explicit), never a project root."""
        if self.save_root is not None:
            for index, root in enumerate(self.roots):
                try:
                    if pathlib.Path(root).resolve() == self.save_root.resolve():
                        return index
                except OSError:
                    continue
        if self.user_root is not None:
            for index, root in enumerate(self.roots):
                try:
                    if pathlib.Path(root).resolve() == self.user_root.resolve():
                        return index
                except OSError:
                    continue
        for index, root in enumerate(self.roots):
            if ".fish_harness" not in pathlib.Path(root).parts:
                return index
        return 0

    def save(self, name: str, description: str, body: str, root_index: int | None = None,
             extra: dict | None = None) -> pathlib.Path:
        if not _NAME_RE.match(name or ""):
            raise ValueError(f"invalid skill name: {name!r}")
        if root_index is None:
            root_index = self._default_save_root_index()
        root = self.roots[root_index]
        target = root / name / "SKILL.md"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render_skill(name, description, body, extra=extra), encoding="utf-8")
        return target

    def delete(self, name: str) -> bool:
        skill = self.get(name)
        if skill is None:
            return False
        try:
            skill.path.unlink()
            return True
        except OSError:
            return False

    def index_text(self, max_chars: int = 2000) -> str:
        skills = self._scan()
        if not skills:
            return ""
        entries = sorted(skills.values(), key=lambda skill: skill.name)
        standalone: list[Skill] = []
        packed: dict[str, list[Skill]] = {}
        pack_desc: dict[str, str] = {}
        for skill in entries:
            try:
                rel_parts = skill.path.relative_to(skill.root).parts if skill.root else ()
            except ValueError:
                rel_parts = ()
            # Nested skill inside a pack directory that has its own SKILL.md
            if len(rel_parts) >= 3 and (skill.path.parent.parent / "SKILL.md").is_file():
                pack_dir = skill.path.parent.parent
                pack_skill = next((item for item in entries if item.path.parent == pack_dir), None)
                pack_name = pack_skill.name if pack_skill else pack_dir.name
                if pack_skill is not None:
                    pack_desc[pack_name] = pack_skill.description
                packed.setdefault(pack_name, []).append(skill)
                continue
            standalone.append(skill)
        head = ["Available skills (load with skill_view):"]
        for skill in standalone:
            head.append(f"- {skill.name}: {skill.description}")
        packs: list[tuple[str, str, list[str]]] = []
        for pack_name in sorted(packed):
            members = sorted(packed[pack_name], key=lambda item: item.name)
            packs.append((pack_name, pack_desc.get(pack_name, ""), [item.name for item in members]))
        full_lines = [f"- {p} (pack, {len(names)} skills): {desc} — {', '.join(names)}"
                      for p, desc, names in packs]
        text = "\n".join(head + full_lines)
        if len(text) <= max_chars:
            return text
        # Over budget: keep every pack visible and compact descriptions/member
        # lists instead of silently cutting off later packs.
        avail = max(80, max_chars - sum(len(line) + 1 for line in head))
        share = max(56, avail // max(1, len(packs)))
        lines = list(head)
        for pack_name, desc, names in packs:
            prefix = f"- {pack_name} (pack, {len(names)} skills)"
            names_room = max(len(prefix) + len(names[0]) + 10 if names else 0, share)
            line = prefix
            if desc:
                desc_cap = max(0, names_room // 3 - len(prefix))
                if desc_cap > 4:
                    line += f": {desc[:desc_cap].rstrip()}"
            line += " — "
            shown = 0
            for index, item_name in enumerate(names):
                remainder = len(names) - index - 1
                suffix = f", +{remainder} more" if remainder else ""
                candidate = (", " if shown else "") + item_name
                if shown and len(line) + len(candidate) + len(suffix) > names_room:
                    line += f", +{len(names) - index} more"
                    break
                line += candidate
                shown += 1
            else:
                line = line.rstrip()
            if shown == 0 and names:
                tail = f", +{len(names)} more"
                keep = max(len(prefix) + 3, names_room - len(tail))
                line = line[:keep].rstrip() + tail
            lines.append(line)
        result = "\n".join(lines)
        if len(result) <= max_chars:
            return result
        marker = "\n…(truncated)"
        return result[:max_chars - len(marker)] + marker
