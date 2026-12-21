"""Settings store: dotted-path read/write over ``<home>/config.json`` and ``${VAR}`` expansion."""
from __future__ import annotations

import copy
import json
import os
import pathlib
import re
from typing import Any

_ENV_RE = re.compile(r"\$\{(?:env:)?([A-Za-z_][A-Za-z0-9_]*)\}")


def config_path(home) -> pathlib.Path:
    return pathlib.Path(home) / "config.json"


def load_home_config(home) -> dict:
    path = config_path(home)
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_home_config(home, data: dict) -> pathlib.Path:
    path = config_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def parse_value(text: str):
    """Parse a CLI value as JSON when possible, otherwise keep the raw string."""
    if not isinstance(text, str):
        return text
    try:
        return json.loads(text)
    except ValueError:
        return text


def dotted_get(data: Any, path: str, default=None):
    node = data
    for part in [p for p in str(path).split(".") if p]:
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return default
    return node


def dotted_set(data: dict, path: str, value: Any) -> dict:
    parts = [p for p in str(path).split(".") if p]
    if not parts:
        raise ValueError("empty config path")
    node = data
    for part in parts[:-1]:
        nxt = node.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            node[part] = nxt
        node = nxt
    node[parts[-1]] = value
    return data


def dotted_unset(data: dict, path: str) -> bool:
    parts = [p for p in str(path).split(".") if p]
    if not parts:
        return False
    stack: list[tuple[dict, str]] = []
    node: Any = data
    for part in parts[:-1]:
        if not isinstance(node, dict) or part not in node:
            return False
        stack.append((node, part))
        node = node[part]
    if isinstance(node, dict) and parts[-1] in node:
        del node[parts[-1]]
        for parent, key in reversed(stack):
            if isinstance(parent.get(key), dict) and not parent[key]:
                del parent[key]
            else:
                break
        return True
    return False


def config_get(home, path: str, default=None):
    return dotted_get(load_home_config(home), path, default)


def set_config_value(home, path: str, value) -> dict:
    data = load_home_config(home)
    dotted_set(data, path, value)
    save_home_config(home, data)
    return data


def unset_config_value(home, path: str) -> bool:
    data = load_home_config(home)
    changed = dotted_unset(data, path)
    if changed:
        save_home_config(home, data)
    return changed


def expand_env(value: Any, env=None) -> Any:
    """Recursively expand ``${VAR}`` / ``${env:VAR}``; unresolved references stay literal."""
    environ = os.environ if env is None else env

    def _sub(match):
        name = match.group(1)
        return str(environ[name]) if name in environ and environ[name] is not None else match.group(0)

    if isinstance(value, str):
        return _ENV_RE.sub(_sub, value)
    if isinstance(value, list):
        return [expand_env(item, environ) for item in value]
    if isinstance(value, dict):
        return {key: expand_env(item, environ) for key, item in value.items()}
    return value


def clone_config(data: dict) -> dict:
    return copy.deepcopy(data)

# ---------------------------------------------------------------------------
# home .env helpers (provider API keys; never echoed by APIs)
# ---------------------------------------------------------------------------

_DOTENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def dotenv_path(home) -> pathlib.Path:
    return pathlib.Path(home) / ".env"


def parse_dotenv(path) -> dict:
    path = pathlib.Path(path)
    values: dict = {}
    if not path.is_file():
        return values
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return values
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("export "):
            key = key[len("export "):].strip()
        if not _DOTENV_KEY_RE.match(key):
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[key] = value
    return values


def load_dotenv(home) -> dict:
    if not home:
        return {}
    return parse_dotenv(dotenv_path(home))


def set_dotenv_value(home, key: str, value: str) -> pathlib.Path:
    key = str(key or "").strip()
    if not _DOTENV_KEY_RE.match(key):
        raise ValueError(f"invalid env key name: {key!r}")
    path = dotenv_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if path.is_file():
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            lines = []
    out: list[str] = []
    replaced = False
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            existing_key = stripped.split("=", 1)[0].strip()
            if existing_key.startswith("export "):
                existing_key = existing_key[len("export "):].strip()
            if existing_key == key:
                out.append(f"{key}={value}")
                replaced = True
                continue
        out.append(raw)
    if not replaced:
        out.append(f"{key}={value}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


def delete_dotenv_value(home, key: str) -> bool:
    key = str(key or "").strip()
    if not _DOTENV_KEY_RE.match(key):
        return False
    path = dotenv_path(home)
    if not path.is_file():
        return False
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    out = []
    removed = False
    for raw in lines:
        stripped = raw.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            existing_key = stripped.split("=", 1)[0].strip()
            if existing_key.startswith("export "):
                existing_key = existing_key[len("export "):].strip()
            if existing_key == key:
                removed = True
                continue
        out.append(raw)
    if not removed:
        return False
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(("\n".join(out).rstrip("\n") + "\n") if out else "", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return True


def env_with_dotenv(home, env: dict | None = None) -> dict:
    base = dict(os.environ if env is None else env)
    merged = load_dotenv(home) if home else {}
    merged.update(base)
    return merged
