"""Plugin system: manifest discovery, register(ctx) API, reversible unload, install/remove."""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import re
import shutil
import sys
import tempfile
from datetime import datetime, timezone

from . import settings
from .git_source import clone_git_source, is_git_source
from .hooks import HookResult, HookRunner
from .skillhub import copy_local_safe, safe_zip_extract
from .skills import Skill, SkillLibrary
from .tools import ToolRegistry

_PLUGIN_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _scalar(text: str):
    value = str(text).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [_scalar(item) for item in inner.split(",") if item.strip()]
    if value.lower() in ("true", "false"):
        return value.lower() == "true"
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if re.fullmatch(r"-?\d+\.\d+", value):
        return float(value)
    return value


def parse_simple_yaml(text: str) -> dict:
    """Minimal YAML subset: nested maps, inline lists, block scalar lists, comments."""
    lines: list[tuple[int, str]] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        lines.append((indent, stripped))
    if not lines:
        return {}

    def parse_block(index: int, indent: int):
        if lines[index][1].startswith("- "):
            items = []
            while (index < len(lines) and lines[index][0] == indent
                   and lines[index][1].startswith("- ")):
                items.append(_scalar(lines[index][1][2:].strip()))
                index += 1
            return items, index
        mapping: dict = {}
        while (index < len(lines) and lines[index][0] == indent
               and not lines[index][1].startswith("- ")):
            content = lines[index][1]
            if ":" not in content:
                raise ValueError(f"invalid yaml line: {content!r}")
            key, _, rest = content.partition(":")
            key = key.strip()
            rest = rest.strip()
            if rest == "":
                if index + 1 < len(lines) and lines[index + 1][0] > indent:
                    value, index = parse_block(index + 1, lines[index + 1][0])
                else:
                    value, index = "", index + 1
            else:
                value, index = _scalar(rest), index + 1
            mapping[key] = value
        return mapping, index

    result, _index = parse_block(0, lines[0][0])
    if not isinstance(result, dict):
        raise ValueError("plugin manifest must be a mapping")
    return result


def load_manifest(plugin_dir: pathlib.Path) -> dict:
    plugin_dir = pathlib.Path(plugin_dir)
    if (plugin_dir / "plugin.json").is_file():
        data = json.loads((plugin_dir / "plugin.json").read_text(encoding="utf-8"))
    elif (plugin_dir / "plugin.yaml").is_file():
        data = parse_simple_yaml((plugin_dir / "plugin.yaml").read_text(encoding="utf-8"))
    else:
        raise ValueError(f"plugin manifest missing: {plugin_dir}")
    if not isinstance(data, dict):
        raise ValueError("plugin manifest must be a mapping")
    name = str(data.get("name") or plugin_dir.name)
    if not _PLUGIN_NAME_RE.match(name):
        raise ValueError(f"invalid plugin name: {name!r}")
    data["name"] = name
    data.setdefault("version", "0.0.0")
    data.setdefault("description", "")
    data.setdefault("kind", "standalone")
    return data


class PluginContext:
    def __init__(self, manager: "PluginManager", name: str, plugin_dir: pathlib.Path):
        self.manager = manager
        self.plugin = name
        self.plugin_dir = pathlib.Path(plugin_dir)
        self.data_dir = manager.home / "plugin-data" / name
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.unload_callbacks: list = []

    @property
    def config(self) -> dict:
        entries = ((self.manager.config or {}).get("plugins") or {}).get("entries") or {}
        return dict(entries.get(self.plugin) or {})

    def register_tool(self, spec=None, **kwargs):
        if isinstance(spec, str):
            name = spec
        elif isinstance(spec, dict):
            name = spec.get("name")
            merged = dict(spec)
            merged.update(kwargs)
            spec = merged
        else:
            raise ValueError("register_tool requires a name or spec dict")
        if not name:
            raise ValueError("plugin tool requires a name")
        tool = {
            "name": name,
            "description": (spec.get("description", "") if isinstance(spec, dict) else kwargs.get("description", "")),
            "parameters": (spec.get("parameters") if isinstance(spec, dict) else kwargs.get("parameters"))
            or {"type": "object", "properties": {}},
            "handler": spec.get("handler") if isinstance(spec, dict) else kwargs.get("handler"),
            "toolset": (spec.get("toolset") if isinstance(spec, dict) else kwargs.get("toolset"))
            or f"plugin:{self.plugin}",
            "read_only": bool((spec.get("read_only") if isinstance(spec, dict) else kwargs.get("read_only", False))),
        }
        self.manager.registry.register(tool)
        self.manager._record(self.plugin, "tools", name)
        return tool

    def register_hook(self, event: str, handler):
        if event not in HookRunner.EVENTS:
            raise ValueError(f"unknown hook event: {event!r}")

        def wrapped(payload):
            outcome = handler(payload)
            if isinstance(outcome, HookResult):
                return outcome
            if isinstance(outcome, dict):
                blocked = outcome.get("decision") == "block"
                return HookResult(blocked=blocked, reason=str(outcome.get("reason", "")),
                                  context=str(outcome.get("context", "")),
                                  modified_args=outcome.get("modified_args")
                                  if isinstance(outcome.get("modified_args"), dict) else None)
            return None

        disposable = self.manager.hooks.on(event, wrapped)
        self.manager._record(self.plugin, "hooks", disposable)
        return disposable

    def register_command(self, name: str, handler) -> None:
        self.manager.commands[str(name)] = handler
        self.manager._record(self.plugin, "commands", str(name))

    def register_skill(self, name: str, description: str = "", body: str = "") -> str:
        key = f"plugin:{self.plugin}:{name}"
        skill = Skill(name=key, description=description, body=body,
                      path=self.plugin_dir / "SKILL.md", root=self.plugin_dir)
        self.manager.skill_library.extra[key] = skill
        self.manager._record(self.plugin, "skills", key)
        return key

    def on_unload(self, callback) -> None:
        self.unload_callbacks.append(callback)


class PluginManager:
    def __init__(self, home, cwd=".", config: dict | None = None, registry=None, hooks=None,
                 skill_library=None):
        self.home = pathlib.Path(home)
        self.cwd = pathlib.Path(cwd)
        self.config = config if config is not None else settings.load_home_config(self.home)
        self.registry = registry if registry is not None else ToolRegistry()
        self.hooks = hooks if hooks is not None else HookRunner({})
        self.skill_library = skill_library if skill_library is not None else SkillLibrary(
            [self.home / "skills", self.cwd / ".fish_harness" / "skills"])
        self.commands: dict = {}
        self.loaded: dict[str, dict] = {}
        self._contexts: dict[str, PluginContext] = {}
        self._modules: dict[str, str] = {}

    # -- discovery --------------------------------------------------------
    def discover(self) -> dict[str, pathlib.Path]:
        found: dict[str, pathlib.Path] = {}
        from .trust import is_project_trusted
        project_trusted = bool((self.config or {}).get("trust_project_plugins")
                               or is_project_trusted(self.home, self.cwd))
        bases = [self.home / "plugins"]
        if project_trusted:
            bases.append(self.cwd / ".fish_harness" / "plugins")
        for base in bases:
            if not base.is_dir():
                continue
            for directory in sorted(base.iterdir()):
                if not directory.is_dir():
                    continue
                if not ((directory / "plugin.json").is_file() or (directory / "plugin.yaml").is_file()):
                    continue
                found[directory.name] = directory
        return found

    def enabled(self, name: str) -> bool:
        cfg = (self.config or {}).get("plugins") or {}
        if name in (cfg.get("disabled") or []):
            return False
        whitelist = cfg.get("enabled") or []
        if whitelist:
            return name in whitelist
        return True

    # -- loading ----------------------------------------------------------
    def _record(self, name: str, bucket: str, item) -> None:
        record = self.loaded.setdefault(name, {"tools": [], "hooks": [], "commands": [], "skills": []})
        record.setdefault(bucket, []).append(item)

    def load(self, name: str) -> dict:
        directories = self.discover()
        record = {"name": name, "status": "failed", "error": None, "manifest": None,
                  "path": str(directories.get(name, "")), "tools": [], "hooks": [],
                  "commands": [], "skills": []}
        if name not in directories:
            record["error"] = f"plugin not found: {name}"
            self.loaded[name] = record
            return record
        plugin_dir = directories[name]
        try:
            manifest = load_manifest(plugin_dir)
        except (ValueError, OSError) as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            self.loaded[name] = record
            return record
        record["manifest"] = manifest
        init_path = plugin_dir / "__init__.py"
        if not init_path.is_file():
            record["error"] = "missing __init__.py"
            self.loaded[name] = record
            return record
        module_name = "fish_plugin_" + re.sub(r"[^a-zA-Z0-9_]", "_", name)
        ctx = PluginContext(self, name, plugin_dir)
        self.loaded[name] = record
        self._contexts[name] = ctx
        self._modules[name] = module_name
        sys.path.insert(0, str(plugin_dir))
        try:
            spec = importlib.util.spec_from_file_location(module_name, init_path)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load plugin module: {init_path}")
            module = importlib.util.module_from_spec(spec)
            sys.modules[module_name] = module
            spec.loader.exec_module(module)
            register = getattr(module, "register", None)
            if not callable(register):
                raise AttributeError("plugin defines no register(ctx) function")
            register(ctx)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"
            self._rollback(name)
            return record
        finally:
            try:
                sys.path.remove(str(plugin_dir))
            except ValueError:
                pass
        record["status"] = "loaded"
        return record

    def _rollback(self, name: str) -> None:
        record = self.loaded.get(name) or {}
        for name_or_tool in record.get("tools") or []:
            self.registry.remove(name_or_tool)
        for disposable in record.get("hooks") or []:
            try:
                disposable.dispose()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        for command in record.get("commands") or []:
            self.commands.pop(command, None)
        for key in record.get("skills") or []:
            self.skill_library.extra.pop(key, None)
        module_name = self._modules.pop(name, None)
        if module_name:
            sys.modules.pop(module_name, None)
        record["tools"], record["hooks"], record["commands"], record["skills"] = [], [], [], []
        self._contexts.pop(name, None)

    def load_all(self) -> dict:
        records = self.loaded
        for name in sorted(self.discover()):
            if not self.enabled(name):
                records[name] = {"name": name, "status": "disabled", "error": None,
                                 "manifest": None, "path": str(self.discover()[name]),
                                 "tools": [], "hooks": [], "commands": [], "skills": []}
                continue
            self.load(name)
        return records

    def unload(self, name: str) -> bool:
        record = self.loaded.get(name)
        if record is None or record.get("status") != "loaded":
            return False
        ctx = self._contexts.get(name)
        if ctx is not None:
            for callback in reversed(ctx.unload_callbacks):
                try:
                    callback()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
        self._rollback(name)
        record["status"] = "unloaded"
        return True

    # -- install / config -------------------------------------------------
    def install(self, source: str, name: str | None = None, force: bool = False) -> dict:
        staging = pathlib.Path(tempfile.mkdtemp(prefix="plugin-", dir=str(self._cache_dir())))
        try:
            if is_git_source(source):
                root = clone_git_source(source, staging / "git")
            else:
                path = pathlib.Path(source).expanduser()
                if not path.is_absolute():
                    path = pathlib.Path.cwd() / path
                if path.is_dir():
                    root = staging / "root"
                    copy_local_safe(path, root)
                elif path.is_file() and path.suffix.lower() == ".zip":
                    root = staging / "root"
                    safe_zip_extract(path, root)
                else:
                    raise ValueError(f"unsupported plugin source: {source}")
            candidates = [root] + [d for d in sorted(root.iterdir()) if d.is_dir()] if root.is_dir() else []
            plugin_root = next((c for c in candidates
                                if (c / "plugin.json").is_file() or (c / "plugin.yaml").is_file()), None)
            if plugin_root is None:
                raise ValueError("no plugin manifest found in source")
            manifest = load_manifest(plugin_root)
            plugin_name = name or manifest["name"]
            if not _PLUGIN_NAME_RE.match(plugin_name):
                raise ValueError(f"invalid plugin name: {plugin_name!r}")
            target = self.home / "plugins" / plugin_name
            if target.exists():
                if not force:
                    raise FileExistsError(f"plugin already installed: {plugin_name}")
                shutil.rmtree(target)
            self.home.joinpath("plugins").mkdir(parents=True, exist_ok=True)
            shutil.copytree(plugin_root, target)
            return {"name": plugin_name, "path": str(target), "manifest": manifest}
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def remove(self, name: str) -> bool:
        if not isinstance(name, str) or not _PLUGIN_NAME_RE.match(name):
            return False
        directory = self.home / "plugins" / name
        if not directory.is_dir():
            return False
        if (self.loaded.get(name) or {}).get("status") == "loaded":
            self.unload(name)
        shutil.rmtree(directory)
        return True

    def _update_plugins_config(self, mutate) -> None:
        data = settings.load_home_config(self.home)
        plugins = data.setdefault("plugins", {})
        plugins.setdefault("enabled", [])
        plugins.setdefault("disabled", [])
        mutate(plugins)
        settings.save_home_config(self.home, data)
        self.config = data

    def enable(self, name: str) -> None:
        def mutate(plugins):
            if name in plugins["disabled"]:
                plugins["disabled"].remove(name)
            if plugins["enabled"] and name not in plugins["enabled"]:
                plugins["enabled"].append(name)

        self._update_plugins_config(mutate)

    def disable(self, name: str) -> None:
        def mutate(plugins):
            if name in plugins["enabled"]:
                plugins["enabled"].remove(name)
            if name not in plugins["disabled"]:
                plugins["disabled"].append(name)

        self._update_plugins_config(mutate)

    def _cache_dir(self) -> pathlib.Path:
        cache = self.home / "cache"
        cache.mkdir(parents=True, exist_ok=True)
        return cache

    def status(self) -> dict:
        return {name: {"status": record.get("status"), "error": record.get("error"),
                       "manifest": record.get("manifest"), "tools": record.get("tools"),
                       "hooks": len(record.get("hooks") or []),
                       "commands": record.get("commands"), "skills": record.get("skills")}
                for name, record in sorted(self.loaded.items())}
