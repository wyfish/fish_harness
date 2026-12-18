"""Agent definitions: persona (SOUL.md), model/provider, skills, toolsets and workspace binding."""
from __future__ import annotations

import copy
import json
import os
import pathlib
import re
import shutil
import uuid
from datetime import datetime, timezone

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
RESERVED_NAMES = {"hermes", "test", "tmp", "root", "sudo"}
MAX_SECTION_NAME = 40

TOOLSET_TOOLS = {
    "file": {"read_file", "write_file", "edit_file", "apply_patch", "glob", "grep"},
    "shell": {"shell"},
    "skills": {"skills_list", "skill_view", "skill_manage"},
    "memory": {"memory"},
    "agent": {"delegate_task"},
}
FIELDS = ("name", "display_name", "description", "model", "provider", "skills", "toolsets",
          "disabled_tools", "permission_mode", "workspace", "section_id", "avatar_color",
          "mcp_servers", "plugins")
ALLOWED_TOOLSETS = set(TOOLSET_TOOLS) | {"mcp"}


def _validate_toolsets(toolsets) -> None:
    if toolsets is None:
        return
    unknown = [item for item in toolsets if item not in ALLOWED_TOOLSETS]
    if unknown:
        raise ValueError(f"unknown toolset(s): {', '.join(map(str, unknown))}")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentStore:
    def __init__(self, home):
        self.home = pathlib.Path(home)
        self.root = self.home / "agents"
        self.root.mkdir(parents=True, exist_ok=True)
        self.active_file = self.root / "active"
        self.sections_file = self.root / "sections.json"

    # -- user sections (local folders for agents) --------------------------
    @staticmethod
    def _clean_section_name(name) -> str:
        clean = str(name or "").strip()
        if not clean:
            raise ValueError("section name must not be empty")
        if len(clean) > MAX_SECTION_NAME:
            raise ValueError(f"section name too long (max {MAX_SECTION_NAME})")
        return clean

    def list_sections(self) -> list[dict]:
        if not self.sections_file.is_file():
            return []
        try:
            raw = json.loads(self.sections_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(raw, list):
            return []
        seen: set[str] = set()
        out: list[dict] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("id") or "").strip()
            name = str(item.get("name") or "").strip()
            if not sid or not name or sid in seen:
                continue
            seen.add(sid)
            out.append({"id": sid, "name": name})
        return out

    def _write_sections(self, sections: list[dict]) -> list[dict]:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.sections_file.with_name(self.sections_file.name + ".tmp")
        tmp.write_text(json.dumps(sections, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.sections_file)
        return sections

    def create_section(self, name: str) -> dict:
        clean = self._clean_section_name(name)
        sections = self.list_sections()
        existing = {item["id"] for item in sections}
        sid = f"sec-{uuid.uuid4().hex[:10]}"
        while sid in existing:
            sid = f"sec-{uuid.uuid4().hex[:10]}"
        section = {"id": sid, "name": clean}
        self._write_sections(sections + [section])
        return section

    def rename_section(self, section_id: str, name: str) -> dict:
        clean = self._clean_section_name(name)
        sections = self.list_sections()
        found = None
        for item in sections:
            if item["id"] == section_id:
                item["name"] = clean
                found = item
                break
        if found is None:
            raise KeyError(f"unknown section: {section_id}")
        self._write_sections(sections)
        return found

    def move_section(self, section_id: str, delta: int) -> list[dict]:
        sections = self.list_sections()
        index = next((i for i, item in enumerate(sections) if item["id"] == section_id), None)
        if index is None:
            raise KeyError(f"unknown section: {section_id}")
        target = max(0, min(len(sections) - 1, index + int(delta)))
        if target != index:
            item = sections.pop(index)
            sections.insert(target, item)
            self._write_sections(sections)
        return sections

    def delete_section(self, section_id: str) -> dict:
        sections = self.list_sections()
        if not any(item["id"] == section_id for item in sections):
            raise KeyError(f"unknown section: {section_id}")
        self._write_sections([item for item in sections if item["id"] != section_id])
        moved = 0
        for directory in sorted(self.root.iterdir()) if self.root.is_dir() else []:
            if not directory.is_dir() or not (directory / "agent.json").is_file():
                continue
            spec = self.get(directory.name)
            if spec is not None and spec.get("section_id") == section_id:
                spec["section_id"] = None
                spec["updated_at"] = _now()
                self._write(spec)
                moved += 1
        return {"deleted": section_id, "moved": moved}

    def move_agent_to_section(self, name: str, section_id: str | None) -> dict:
        spec = self.require(name)
        if section_id in (None, ""):
            spec["section_id"] = None
        else:
            if not any(item["id"] == section_id for item in self.list_sections()):
                raise KeyError(f"unknown section: {section_id}")
            spec["section_id"] = section_id
        spec["updated_at"] = _now()
        return self._write(spec)

    @staticmethod
    def _validate(name: str) -> None:
        if not NAME_RE.match(str(name or "")):
            raise ValueError(f"invalid agent name: {name!r}")

    def _dir(self, name: str) -> pathlib.Path:
        self._validate(name)
        return self.root / name

    def _write(self, spec: dict) -> dict:
        directory = self._dir(spec["name"])
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "agent.json").write_text(json.dumps(spec, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
        return spec

    def create(self, name: str, description: str = "", persona: str = "", model: str | None = None,
               provider: str | None = None, skills: list | None = None, toolsets: list | None = None,
               disabled_tools: list | None = None, permission_mode: str | None = None,
               workspace: str | None = None, display_name: str | None = None,
               section_id: str | None = None, avatar_color: str | None = None,
               mcp_servers: list | None = None, plugins: list | None = None) -> dict:
        _validate_toolsets(toolsets)
        if str(name or "") in RESERVED_NAMES:
            raise ValueError(f"reserved agent name: {name}")
        directory = self._dir(name)
        if (directory / "agent.json").exists():
            raise FileExistsError(f"agent already exists: {name}")
        if section_id not in (None, ""):
            if not any(item["id"] == section_id for item in self.list_sections()):
                raise KeyError(f"unknown section: {section_id}")
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "SOUL.md").write_text(persona or "", encoding="utf-8")
        spec = {
            "name": name,
            "display_name": str(display_name).strip() if display_name else None,
            "description": description, "model": model, "provider": provider,
            "skills": list(skills) if skills is not None else None,
            "toolsets": list(toolsets) if toolsets is not None else None,
            "disabled_tools": list(disabled_tools or []),
            "permission_mode": permission_mode, "workspace": workspace,
            "section_id": section_id if section_id not in (None, "") else None,
            "avatar_color": avatar_color,
            "mcp_servers": list(mcp_servers) if mcp_servers is not None else None,
            "plugins": list(plugins) if plugins is not None else None,
            "created_at": _now(), "updated_at": _now(),
        }
        return self._write(spec)

    def get(self, name: str):
        try:
            path = self._dir(name) / "agent.json"
        except ValueError:
            return None
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def require(self, name: str) -> dict:
        spec = self.get(name)
        if spec is None:
            raise KeyError(f"unknown agent: {name}")
        return spec

    def list(self) -> list[dict]:
        out = []
        for directory in sorted(self.root.iterdir()) if self.root.is_dir() else []:
            if directory.is_dir() and (directory / "agent.json").is_file():
                spec = self.get(directory.name)
                if spec is not None:
                    out.append(spec)
        return out

    def update(self, name: str, **fields) -> dict:
        spec = self.require(name)
        _validate_toolsets(fields.get("toolsets"))
        if fields.get("section_id") not in (None, ""):
            if not any(item["id"] == fields["section_id"] for item in self.list_sections()):
                raise KeyError(f"unknown section: {fields['section_id']}")
        for key, value in fields.items():
            if key in FIELDS and key not in ("name",):
                if value is None:
                    if key != "disabled_tools":
                        spec[key] = None
                else:
                    spec[key] = list(value) if isinstance(value, list) else value
        spec["updated_at"] = _now()
        return self._write(spec)

    def persona(self, name: str) -> str:
        path = self._dir(name) / "SOUL.md"
        try:
            return path.read_text(encoding="utf-8") if path.is_file() else ""
        except OSError:
            return ""

    def set_persona(self, name: str, persona: str) -> None:
        self.require(name)
        (self._dir(name) / "SOUL.md").write_text(persona, encoding="utf-8")

    def use(self, name: str) -> str:
        self.require(name)
        self.active_file.write_text(name + "\n", encoding="utf-8")
        return name

    def active(self) -> str | None:
        if not self.active_file.is_file():
            return None
        try:
            name = self.active_file.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return name if name and self.get(name) is not None else None

    def current(self):
        name = self.active()
        return self.get(name) if name else None

    def clear_active(self) -> None:
        self.active_file.unlink(missing_ok=True)

    def delete(self, name: str) -> bool:
        directory = self._dir(name)
        if not directory.is_dir():
            return False
        if self.active() == name:
            raise ValueError("cannot delete the active agent; switch or clear first")
        shutil.rmtree(directory)
        return True


def apply_agent_to_config(config: dict, spec: dict) -> dict:
    merged = copy.deepcopy(config or {})
    for key in ("model", "provider", "permission_mode"):
        if spec.get(key):
            merged[key] = spec[key]
    return merged


def allowed_tool_names(spec: dict):
    toolsets = spec.get("toolsets")
    if toolsets is None:
        return None
    allowed: set[str] = set()
    for toolset in toolsets:
        allowed.update(TOOLSET_TOOLS.get(toolset) or ())
    if "mcp" in toolsets:
        allowed.add("mcp__*")
    return allowed


def _mcp_prefix(server: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9_]", "_", str(server))
    return f"mcp__{clean}__"


def filter_plugin_tools(registry, spec: dict, loaded: dict | None) -> list[str]:
    """Disable tools of plugins the agent has not selected (None = all)."""
    selected = spec.get("plugins")
    if selected is None:
        return []
    allowed = set(selected)
    removed: list[str] = []
    for plugin_name, record in (loaded or {}).items():
        if plugin_name in allowed or not isinstance(record, dict):
            continue
        for tool_name in record.get("tools") or []:
            if registry.get(tool_name) is not None:
                registry.remove(tool_name)
                removed.append(tool_name)
    return removed


def filter_registry(registry, spec: dict) -> list[str]:
    allowed = allowed_tool_names(spec)
    disabled = set(spec.get("disabled_tools") or [])
    selected_mcp = spec.get("mcp_servers")
    mcp_prefixes = [_mcp_prefix(server) for server in selected_mcp] if selected_mcp is not None else None
    removed: list[str] = []
    for name in registry.names():
        keep = True
        if allowed is not None:
            if "mcp__*" in allowed and name.startswith("mcp__"):
                pass
            elif name not in allowed:
                keep = False
        if keep and mcp_prefixes is not None and name.startswith("mcp__"):
            if not any(name.startswith(prefix) for prefix in mcp_prefixes):
                keep = False
        if name in disabled:
            keep = False
        if not keep:
            registry.remove(name)
            removed.append(name)
    return removed
