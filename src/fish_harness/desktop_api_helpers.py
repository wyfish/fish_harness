"""Pure helpers and constants for desktop_api."""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import unquote

from . import __version__, models, profiles, settings
from .agents import AgentStore
from .config import load_config
from .connections import ConnectionStore, MessagingStore
from .conversations import ConversationIndex
from .im import Gateway, PairingStore
from .mcp import McpManager
from .pluginsys import PluginManager, load_manifest
from . import wave3_api as wave3
from . import wave4_api as wave4
from .sandbox import sandbox_available
from .scheduler import CronStore, Scheduler, parse_schedule
from .skillhub import SkillHub
from .routines import create_from_template, get_template, list_templates
from .stream_jobs import SessionBusyError, TurnJobManager
from .terminals import TerminalManager
from .workspaces import WorkspaceStore


_TURN_JOBS = TurnJobManager()

_TERMINALS = TerminalManager()

_PUT_AGENT_FIELDS = ("display_name", "description", "model", "provider", "skills", "toolsets",
                     "disabled_tools", "permission_mode", "workspace", "avatar_color",
                     "mcp_servers", "plugins")

COMPOSER_MODES = ("standard", "chat", "ptc", "minimal", "creator")

REASONING_EFFORTS = ("", "none", "minimal", "low", "medium", "high", "xhigh")

_SECRET_KEYS = ("api_key", "apikey", "token", "secret", "password", "authorization",
                "auth", "headers", "env", "client_secret")

_SESSION_COLORS = {"red", "orange", "yellow", "green", "blue", "purple", "pink", "gray"}

_IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic", "heif", "tif", "tiff"}

_LIBRARY_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".hermes",
                      ".idea", ".vscode", "dist", "build", "resources", "release", "coverage",
                      "target", "__MACOSX", ".next", ".nuxt", ".cache", ".turbo",
                      ".mypy_cache", ".pytest_cache"}

_WORKSPACE_TEXT_EXTS = {
    "txt", "md", "markdown", "rst", "py", "pyi", "js", "jsx", "ts", "tsx", "json", "jsonl",
    "yaml", "yml", "toml", "ini", "cfg", "conf", "env", "sh", "bash", "zsh", "fish", "swift",
    "html", "htm", "css", "scss", "less", "xml", "svg", "sql", "graphql", "go", "rs", "java",
    "kt", "c", "h", "cc", "cpp", "hpp", "m", "mm", "rb", "php", "lua", "pl", "r", "tex",
    "csv", "tsv", "lock", "gitignore", "dockerfile", "makefile", "plist", "pbxproj",
}

_WORKSPACE_MAX_ENTRIES = 500

_WORKSPACE_MAX_PREVIEW = 200_000

_WORKSPACE_MAX_IMAGE = 2_000_000

_SEMANTIC_SYNONYMS = {
    "部署": ["安装", "发布", "deploy", "deployment", "release", "install"],
    "安装": ["部署", "配置", "setup", "install", "deploy"],
    "发布": ["部署", "发布", "release", "deploy", "deployment"],
    "说明": ["文档", "指南", "readme", "docs", "guide", "documentation"],
    "文档": ["说明", "指南", "readme", "docs", "guide", "documentation"],
    "指南": ["说明", "文档", "guide", "docs"],
    "配置": ["设置", "config", "configuration", "setup"],
    "设置": ["配置", "config", "configuration", "settings"],
    "错误": ["报错", "error", "errors", "failure"],
    "报错": ["错误", "error"],
    "任务": ["作业", "job", "task", "cron"],
    "作业": ["任务", "job", "task"],
    "对话": ["会话", "chat", "session", "conversation"],
    "会话": ["对话", "chat", "session"],
    "技能": ["skill", "skills"],
    "插件": ["plugin", "plugins"],
    "图片": ["图像", "image", "images", "photo"],
    "权限": ["permission", "permissions"],
}


def effective_home(console) -> tuple[pathlib.Path, str]:
    try:
        return profiles.resolve_home(console.home, None, os.environ)
    except KeyError:
        return pathlib.Path(console.home), "default"


def effective_config(console, home: pathlib.Path) -> dict:
    cfg = load_config(console.cwd, home=str(home), env=dict(os.environ))
    for key in ("provider", "model"):
        if console.config.get(key) and not settings.config_get(home, key):
            cfg[key] = console.config[key]
    return cfg


def _bool(value, default=False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).lower() in ("1", "true", "yes", "on")


def _apply_composer_mode(cfg: dict, mode) -> dict:
    value = str(mode if mode is not None else "standard").strip().lower() or "standard"
    if value not in COMPOSER_MODES:
        raise ValueError(f"invalid composer mode: {value!r}")
    merged = dict(cfg or {})
    merged["composer_mode"] = value
    if value in ("chat", "minimal"):
        merged["permission_mode"] = "read-only"
    return merged


def _expand_references(home: pathlib.Path, cfg: dict, cwd, text: str) -> str:
    raw = str(text or "")
    if "@" not in raw:
        return raw
    notes: list[str] = []
    try:
        plugin_names = re.findall(r"@plugin:([a-zA-Z0-9_-]+)", raw)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
        plugin_names = []
    if plugin_names:
        try:
            manager = PluginManager(home, cwd=str(cwd), config=cfg)
            dirs = manager.discover()
            for name in dict.fromkeys(plugin_names):
                path = dirs.get(name)
                if path is None:
                    notes.append(f"Referenced plugin: {name} (not installed)")
                    continue
                manifest = load_manifest(path) or {}
                notes.append(
                    f"Referenced plugin: {name} (path={path}, enabled={manager.enabled(name)}, "
                    f"version={manifest.get('version', '')})")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass
    for sid in dict.fromkeys(re.findall(r"@session:([A-Za-z0-9_-]+)", raw)):
        try:
            index = ConversationIndex(home)
            row = index.get(sid)
            if row is None:
                notes.append(f"Referenced session: {sid} (not found)")
                continue
            excerpt = ""
            try:
                events = index.sessions.open(sid).events
                for event in reversed(events):
                    if event.type in ("assistant_message", "user_message", "assistant_delta"):
                        data = event.data or {}
                        snippet = str(data.get("text") or data.get("content") or "").strip()
                        if snippet:
                            excerpt = snippet[:400]
                            break
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
                excerpt = ""
            notes.append(
                f"Referenced session: {sid} (title={row.get('title') or row.get('id')}, "
                f"excerpt={excerpt or '(empty)'})")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass
    for sname in dict.fromkeys(re.findall(r"@skill:([a-zA-Z0-9_-]+)", raw)):
        try:
            from .skillhub import SkillHub
            detail = SkillHub(home, cwd).skill_detail(sname)
            if detail:
                notes.append(f"Referenced skill: {sname} (path={detail.get('path')}, "
                             f"description={detail.get('description', '')[:200]})")
            else:
                notes.append(f"Referenced skill: {sname} (not found)")
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
            pass
    if not notes:
        return raw
    return raw + "\n\n" + "\n".join(notes)


def _run_turn(console, home: pathlib.Path, cfg: dict, text: str, session_id: str,
              agent: str | None = None) -> str:
    from . import runtime_cache
    from .types import UserInput

    text = _expand_references(home, cfg, console.cwd, text)
    runtime, _reused = runtime_cache.get_runtime(
        session_id=session_id, home=home, cwd=console.cwd, cfg=cfg, agent=agent)
    session = runtime.sessions.open(session_id)
    thread = runtime.create_thread(session=session)
    thread.start()
    try:
        thread.submit(UserInput(text=text))
        thread.wait_idle(timeout=120)
        return thread.log.last_assistant_text()
    finally:
        thread.stop(timeout=3)


def _validate_provider_choice(cfg: dict, provider) -> str:
    value = str(provider or "").strip()
    if not value:
        raise ValueError("provider must not be empty")
    if value in ("mock", "echo", "openai", "openai-compatible"):
        return value
    name = value.split(":", 1)[1] if value.startswith("custom:") else value
    if name not in (cfg.get("providers") or {}):
        raise ValueError(f"unknown provider: {value}")
    return value


def _validate_reasoning(value) -> str:
    effort = str(value if value is not None else "")
    if effort not in REASONING_EFFORTS:
        raise ValueError(f"invalid reasoning_effort: {value!r}")
    return effort


def _apply_session_overrides(cfg: dict, row: dict | None) -> dict:
    merged = dict(cfg or {})
    if row:
        # "echo" is the legacy placeholder stored when a session was created
        # without an explicit model; never let it override a real configured model.
        row_model = str(row.get("model") or "").strip()
        configured_model = str(merged.get("model") or "").strip()
        if row_model and not (row_model == "echo" and configured_model not in ("", "echo")):
            merged["model"] = row_model
        row_provider = str(row.get("provider") or "").strip()
        configured_provider = str(merged.get("provider") or "").strip()
        if row_provider and not (row_provider == "echo" and configured_provider not in ("", "echo")):
            merged["provider"] = row_provider
        if row.get("reasoning_effort") is not None:
            merged["reasoning_effort"] = row.get("reasoning_effort") or ""
    return merged


def _overrides_from_body(body: dict, cfg: dict) -> dict:
    overrides: dict = {}
    if "model" in body:
        model = str(body.get("model") or "").strip()
        if model:
            overrides["model"] = model
    if "provider" in body and str(body.get("provider") or "").strip():
        overrides["provider"] = _validate_provider_choice(cfg, body.get("provider"))
    if "reasoning_effort" in body and body.get("reasoning_effort") is not None:
        overrides["reasoning_effort"] = _validate_reasoning(body.get("reasoning_effort"))
    return overrides


def _event_to_dict(event) -> dict:
    try:
        return event.to_dict()
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError, subprocess.SubprocessError):
        pass
    data = getattr(event, "data", {}) or {}
    return {"seq": getattr(event, "seq", 0), "ts": getattr(event, "ts", ""),
            "type": getattr(event, "type", ""), "data": data}


def _build_trajectory(index, sid: str) -> dict:
    events = index.sessions.open(sid).events
    items: list[dict] = []
    for raw in events:
        event = _event_to_dict(raw)
        etype = str(event.get("type") or "")
        data = event.get("data") if isinstance(event.get("data"), dict) else {}
        if etype == "user_message":
            kind, title = "user", "用户"
            detail = str(data.get("text") or data.get("content") or "")
        elif etype in ("assistant_message", "assistant_delta"):
            kind, title = "assistant", "助手"
            detail = str(data.get("text") or data.get("content") or "")
        elif etype.startswith("tool") or etype.startswith("approval"):
            kind, title = "tool", etype
            detail = json.dumps(data, ensure_ascii=False)[:1200]
        elif etype == "compaction":
            kind, title = "compaction", "上下文压缩"
            detail = str(data.get("summary") or json.dumps(data, ensure_ascii=False))
        elif etype == "error":
            kind, title = "error", "错误"
            detail = str(data.get("message") or data.get("error") or "")
        elif etype.startswith("turn"):
            kind, title = "turn", etype
            detail = json.dumps(data, ensure_ascii=False)[:600]
        elif etype.startswith("step"):
            kind, title = "step", etype
            detail = json.dumps(data, ensure_ascii=False)[:600]
        else:
            kind, title = "event", etype
            detail = json.dumps(data, ensure_ascii=False)[:600]
        items.append({"seq": event.get("seq"), "ts": event.get("ts"), "type": etype,
                      "kind": kind, "title": title, "detail": detail[:2000]})
    return {"session_id": sid, "items": items, "count": len(items)}


def _enrich_provider(home, name: str, entry: dict, cfg: dict) -> dict:
    from . import hermes_catalog

    enriched = dict(entry)
    # Never echo inline secrets; expose only presence + key status.
    if "api_key" in enriched:
        enriched.pop("api_key", None)
        enriched["has_inline_api_key"] = True
    base = str(entry.get("base_url") or entry.get("api") or "")
    if base:
        enriched["base_url"] = base
    catalog = hermes_catalog.get_provider(name) or {}
    enriched["key_status"] = models.provider_key_status(home, name, cfg)
    transport = str(entry.get("api_mode") or entry.get("transport") or catalog.get("transport")
                    or "chat_completions")
    try:
        from .providers import normalize_api_mode
        transport = normalize_api_mode(transport)
    except ValueError:
        if transport == "openai_chat":
            transport = "chat_completions"
    enriched["transport"] = transport
    enriched["doc"] = catalog.get("doc") or ""
    raw_models = entry.get("models")
    if isinstance(raw_models, dict):
        models_list = [str(item) for item in raw_models.keys()]
    elif isinstance(raw_models, list):
        models_list = [str(item) for item in raw_models]
    else:
        models_list = []
    enriched["models"] = models_list
    enriched["models_count"] = len(models_list)
    return enriched


def _is_secret_key(name: str) -> bool:
    norm = str(name or "").strip().lower().replace("-", "_")
    if not norm:
        return False
    if norm in ("key_env", "api_key_env", "token_env", "token_budget", "max_tokens"):
        return False
    if norm.endswith("_env"):
        return False
    if norm in ("auth", "authorization", "api_key", "apikey", "api_key_env", "token", "secret",
                "password", "passwd", "client_secret", "auth_key", "bearer", "cookie"):
        return True
    return any(part in norm for part in ("api_key", "apikey", "client_secret", "secret",
                                         "password", "passwd", "token", "authorization",
                                         "auth_key", "bearer")) or norm.endswith("_key")


def _redact_config(value, key: str = ""):
    """Redact credential-shaped values before returning config over HTTP."""
    if isinstance(value, dict):
        return {str(k): _redact_config(v, str(k)) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_config(item, key) for item in value]
    if isinstance(value, str) and value and _is_secret_key(key):
        return "***"
    return value


def _merge_masked(new, old):
    """Keep existing secret values when the client echoes back the '***' mask."""
    if new == "***":
        return old if old is not None else new
    if isinstance(new, dict):
        old_dict = old if isinstance(old, dict) else {}
        return {str(k): _merge_masked(v, old_dict.get(k) if isinstance(old_dict, dict) else None)
                for k, v in new.items()}
    if isinstance(new, list):
        old_list = old if isinstance(old, list) else []
        merged = []
        for index, item in enumerate(new):
            previous = old_list[index] if index < len(old_list) else None
            merged.append(_merge_masked(item, previous))
        return merged
    return new


def _nested_current(current, key: str):
    node = current
    for part in str(key or "").split("."):
        if isinstance(node, dict) and part in node:
            node = node[part]
        else:
            return None
    return node


def _iso_mtime(path: pathlib.Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return ""


def _workspace_root(console, home) -> pathlib.Path:
    """Resolve the workspace root for the panel (explicit path/workspace or console cwd)."""
    return pathlib.Path(console.cwd).resolve()


def _workspace_relative(root: pathlib.Path, requested: str) -> pathlib.Path:
    """Resolve a relative path inside ``root``; rejects absolute and traversal paths."""
    if not requested:
        return root
    candidate = pathlib.Path(str(requested))
    if candidate.is_absolute():
        raise ValueError("path must be relative")
    resolved = (root / candidate).resolve()
    try:
        resolved.relative_to(root)
    except ValueError:
        raise ValueError("path escapes workspace")
    return resolved


def _semantic_terms(query: str) -> dict[str, float]:
    q = str(query or "").lower()
    terms: dict[str, float] = {}
    for word in re.findall(r"[a-z0-9_]{2,}", q):
        terms[word] = max(terms.get(word, 0), 2.0)
        if word.endswith("s") and len(word) > 3:
            terms[word[:-1]] = max(terms.get(word[:-1], 0), 1.5)
    for run in re.findall(r"[\u4e00-\u9fff]+", q):
        for ch in run:
            terms[ch] = max(terms.get(ch, 0), 0.4)
        for i in range(len(run) - 1):
            terms[run[i:i + 2]] = max(terms.get(run[i:i + 2], 0), 2.0)
    expanded: dict[str, float] = dict(terms)
    for key, syns in _SEMANTIC_SYNONYMS.items():
        if key == q or key in terms or key in q:
            for syn in [key] + list(syns):
                if len(syn) >= 2:
                    expanded[syn.lower()] = max(expanded.get(syn.lower(), 0), 1.2)
    for term, weight in terms.items():
        for key, syns in _SEMANTIC_SYNONYMS.items():
            if term == key.lower() or term in [s.lower() for s in syns]:
                for syn in [key] + list(syns):
                    if len(syn) >= 2:
                        expanded[syn.lower()] = max(expanded.get(syn.lower(), 0), min(weight, 1.2))
    return expanded


def _term_in_text(term: str, text: str) -> bool:
    if not term:
        return False
    if re.search(r"[a-z0-9_]", term) and not re.search(r"[\u4e00-\u9fff]", term):
        return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", text) is not None
    return term in text


def _semantic_score(query: str, meta_text: str, content: str) -> tuple[float, str, str]:
    q = str(query or "").strip().lower()
    if not q:
        return 0.0, "", ""
    meta_low = str(meta_text or "").lower()
    content_low = str(content or "").lower()
    score = 0.0
    if q in meta_low:
        score += 8.0
    if content_low and q in content_low:
        score += 6.0 + min(4.0, content_low.count(q) * 0.5)
    terms = _semantic_terms(q)
    for term, weight in terms.items():
        if not term:
            continue
        in_meta = _term_in_text(term, meta_low)
        in_content = _term_in_text(term, content_low) if content_low else False
        if in_meta or in_content:
            score += weight
            if len(term) >= 2 and in_content and not in_meta:
                score += 1.0
            if len(term) >= 2 and in_meta and not in_content and not re.search(r"[\u4e00-\u9fff]", term):
                score += 1.0
    if score <= 0:
        return 0.0, "", ""
    # Prefer a match inside the document body for the returned match/snippet.
    match_term = ""
    if content_low:
        if q in content_low:
            match_term = q
        else:
            hits = [(weight, len(term), term) for term, weight in terms.items()
                    if len(term) >= 2 and _term_in_text(term, content_low)]
            if hits:
                match_term = sorted(hits, reverse=True)[0][2]
    if not match_term:
        if q in meta_low:
            match_term = q
        else:
            hits = [(weight, len(term), term) for term, weight in terms.items()
                    if len(term) >= 2 and _term_in_text(term, meta_low)]
            if hits:
                match_term = sorted(hits, reverse=True)[0][2]
    snippet = ""
    source = content if content_low else meta_text
    low = source.lower()
    idx = low.find(match_term) if match_term else -1
    if idx < 0:
        idx = low.find(q)
    if idx >= 0:
        snippet = source[max(0, idx - 50):min(len(source), idx + 150)].replace("\n", " ").strip()
    return round(score, 3), match_term, snippet


def _first(query: dict, key: str, default=None):
    if not query:
        return default
    values = query.get(key)
    if isinstance(values, list):
        return values[0] if values else default
    return values if values is not None else default
