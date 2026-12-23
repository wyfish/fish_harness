"""Desktop backend API v1: full CRUD surface for the native macOS app.

All endpoints live under ``/api/v1`` (served by webui.ConsoleServer) and return JSON.
The effective home follows the active profile (flag/env not needed: desktop uses the
active_profile pointer written by ``/profiles/<name>/use``).
"""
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


COMPOSER_MODES = ("standard", "chat", "ptc", "minimal", "creator")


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
    except Exception:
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
        except Exception:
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
            except Exception:
                excerpt = ""
            notes.append(
                f"Referenced session: {sid} (title={row.get('title') or row.get('id')}, "
                f"excerpt={excerpt or '(empty)'})")
        except Exception:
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
        except Exception:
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


# ---------------------------------------------------------------------------
REASONING_EFFORTS = ("", "none", "minimal", "low", "medium", "high", "xhigh")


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
        if row.get("model"):
            merged["model"] = row["model"]
        if row.get("provider"):
            merged["provider"] = row["provider"]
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
    except Exception:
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


def _sessions(console, home, query, method, segs, body):
    index = ConversationIndex(home)
    if method == "GET" and len(segs) == 1:
        if _bool(_first(query, "all"), False):
            return 200, index.list(include_archived=True, agent=_first(query, "agent"),
                                   workspace_id=_first(query, "workspace"))
        return 200, index.list(agent=_first(query, "agent"),
                               workspace_id=_first(query, "workspace"))
    if method == "POST" and len(segs) == 1:
        cfg = effective_config(console, home)
        create_model = str(body.get("model") or "echo").strip()
        create_provider = (str(body.get("provider")).strip() if body.get("provider") else None)
        if create_provider:
            create_provider = _validate_provider_choice(cfg, create_provider)
        create_effort = (_validate_reasoning(body.get("reasoning_effort"))
                         if body.get("reasoning_effort") is not None else None)
        workspace_id = body.get("workspace_id")
        create_cwd = str(console.cwd)
        if workspace_id:
            try:
                ws = WorkspaceStore(home).get(str(workspace_id))
                if ws is not None:
                    create_cwd = str(ws.get("primary_path") or create_cwd)
            except Exception:
                pass
        row = index.create(source=body.get("source") or "desktop", agent=body.get("agent"),
                           workspace_id=workspace_id, title=body.get("title"),
                           cwd=create_cwd, model=create_model, provider=create_provider,
                           reasoning_effort=create_effort)
        return 201, row
    if segs[1] == "search":
        q = _first(query, "q")
        if not q:
            return 400, {"error": "q is required"}
        return 200, index.search(q)
    if method == "GET" and len(segs) == 3 and segs[2] == "export":
        data = index.export_markdown(segs[1])
        if data is None:
            raise KeyError(f"unknown session: {segs[1]}")
        return 200, data
    if method == "POST" and segs[1] == "archive-all" and len(segs) == 2:
        count = 0
        for row in index.list(include_archived=True):
            if row.get("archived"):
                continue
            if index.archive(str(row.get("id")), True):
                count += 1
        return 200, {"ok": True, "archived": count}
    sid = segs[1]
    if method == "GET" and len(segs) == 3 and segs[2] == "active-run":
        if index.get(sid) is None:
            raise KeyError(f"unknown session: {sid}")
        snapshot = _TURN_JOBS.latest_for_session(sid, home=home)
        return 200, ({"job": snapshot} if snapshot else {"job": None})
    if len(segs) == 2:
        if method == "GET":
            row = index.get(sid)
            if row is None:
                raise KeyError(f"unknown session: {sid}")
            events = [event.to_dict() for event in index.sessions.open(sid).events]
            return 200, {"session": row, "events": events}
        if method == "DELETE":
            if not index.delete(sid):
                raise KeyError(f"unknown session: {sid}")
            return 200, {"deleted": sid}
    action = segs[2] if len(segs) > 2 else ""
    if method == "GET" and action == "trajectory" and len(segs) == 3:
        if index.get(sid) is None:
            raise KeyError(f"unknown session: {sid}")
        return 200, _build_trajectory(index, sid)
    if method == "GET" and action == "compaction" and len(segs) == 3:
        if index.get(sid) is None:
            raise KeyError(f"unknown session: {sid}")
        summaries = []
        for raw in index.sessions.open(sid).events:
            event = _event_to_dict(raw)
            if event.get("type") != "compaction":
                continue
            data = event.get("data") if isinstance(event.get("data"), dict) else {}
            summaries.append({"seq": event.get("seq"), "ts": event.get("ts"),
                              "summary": str(data.get("summary") or ""),
                              "engine": data.get("engine") or "",
                              "tokens_before": data.get("tokens_before"),
                              "tokens_after": data.get("tokens_after")})
        return 200, {"session_id": sid, "summaries": summaries, "count": len(summaries)}
    if method == "POST" and action == "side" and len(segs) == 3:
        row = index.get(sid)
        if row is None:
            raise KeyError(f"unknown session: {sid}")
        child = index.fork(sid)
        new_id = str(child.get("id"))
        title = "侧栏 · " + str(row.get("title") or sid[:8])
        index.rename(new_id, title[:120])
        return 200, index.get(new_id) or child
    if method == "POST" and action == "chat" and len(segs) >= 4 and segs[3] == "stream":
        row = index.get(sid)
        if row is None:
            raise KeyError(f"unknown session: {sid}")
        text = str(body.get("text", ""))
        if not text.strip():
            return 400, {"error": "text is required"}
        cfg = effective_config(console, home)
        overrides = _overrides_from_body(body, cfg)
        if overrides:
            row = index.update_settings(sid, **overrides)
        cfg = _apply_session_overrides(cfg, row)
        if "mode" in body and body.get("mode") is not None:
            cfg = _apply_composer_mode(cfg, body.get("mode"))
        idem_key = str(body.get("idempotency_key") or "").strip() or None
        text = _expand_references(home, cfg, console.cwd, text)
        job_id = _TURN_JOBS.start(console, home, cfg, text, sid, agent=row.get("agent"),
                                  idempotency_key=idem_key)
        return 200, {"job_id": job_id, "session_id": sid}
    if method == "POST" and action == "chat":
        row = index.get(sid)
        if row is None:
            raise KeyError(f"unknown session: {sid}")
        if _TURN_JOBS.is_busy(sid):
            return 409, {"error": "session busy: another turn is running"}
        text = str(body.get("text", ""))
        cfg = effective_config(console, home)
        overrides = _overrides_from_body(body, cfg)
        if overrides:
            row = index.update_settings(sid, **overrides)
        cfg = _apply_session_overrides(cfg, row)
        if "mode" in body and body.get("mode") is not None:
            cfg = _apply_composer_mode(cfg, body.get("mode"))
        _TURN_JOBS.reserve(sid, owner="sync-chat")
        try:
            reply = _run_turn(console, home, cfg, text, sid, agent=row.get("agent"))
            index.sync()
        finally:
            _TURN_JOBS.release(sid)
        return 200, {"reply": reply, "session_id": sid}
    if method == "POST" and action == "settings":
        row = index.get(sid)
        if row is None:
            raise KeyError(f"unknown session: {sid}")
        cfg = effective_config(console, home)
        payload: dict = {}
        if "model" in body:
            payload["model"] = str(body.get("model") or "").strip()
        if "provider" in body:
            payload["provider"] = _validate_provider_choice(cfg, body.get("provider"))
        if "reasoning_effort" in body:
            payload["reasoning_effort"] = _validate_reasoning(body.get("reasoning_effort"))
        if not payload:
            raise ValueError("no settings provided")
        updated = index.update_settings(sid, **payload)
        return 200, updated
    if method == "POST" and action == "rename":
        if "title" not in body:
            return 400, {"error": "title is required"}
        title = body.get("title")
        text = "" if title is None else str(title)
        if not index.rename(sid, text):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True}
    if method == "POST" and action == "unread":
        unread = _bool(body.get("unread"), True)
        if not index.set_unread(sid, unread):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True, "unread": unread}
    if method == "POST" and action == "color":
        color = body.get("color")
        value = "" if color in (None, "") else str(color).strip()
        if value and value not in _SESSION_COLORS:
            return 400, {"error": f"unsupported session color: {value}"}
        if not index.set_color(sid, value or None):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True, "color": value}
    if method == "POST" and action == "workspace":
        workspace_id = body.get("workspace_id")
        value = "" if workspace_id in (None, "") else str(workspace_id).strip()
        if not index.set_workspace(sid, value or None):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True, "workspace_id": value or None}
    if method == "POST" and action == "pin":
        if not index.pin(sid, _bool(body.get("pinned"), True)):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True}
    if method == "POST" and action == "archive":
        if not index.archive(sid, _bool(body.get("archived"), True)):
            raise KeyError(f"unknown session: {sid}")
        return 200, {"ok": True}
    if method == "POST" and action == "fork":
        if index.get(sid) is None:
            raise KeyError(f"unknown session: {sid}")
        return 200, index.fork(sid)
    if method == "POST" and action == "compact":
        if index.get(sid) is None:
            raise KeyError(f"unknown session: {sid}")
        if _TURN_JOBS.is_busy(sid):
            return 409, {"error": "session busy: another turn is running"}
        from .agent import FishRuntime
        from .types import Compact

        cfg = _apply_session_overrides(effective_config(console, home), index.get(sid))
        _TURN_JOBS.reserve(sid, owner="compact")
        try:
            runtime = FishRuntime(console.cwd, config=cfg, home=home, provider=None)
            try:
                session = runtime.sessions.open(sid)
                thread = runtime.create_thread(session=session)
                thread.start()
                try:
                    thread.submit(Compact(instructions=str(body.get("instructions") or ""), force=True))
                    thread.wait_idle(timeout=60)
                    events = thread.drain_events()
                finally:
                    thread.stop(timeout=3)
            finally:
                try:
                    runtime.mcp.close_all()
                except Exception:
                    pass
            index.sync()
        finally:
            _TURN_JOBS.release(sid)
        final_event = events[-1] if events else None
        compaction_event = next((event for event in reversed(events)
                                 if event.type == "compaction"), None)
        failure_event = next((event for event in reversed(events)
                              if event.type in ("compaction_blocked", "compaction_failed",
                                                "compaction_skipped")), None)
        data = (compaction_event.data if compaction_event is not None else {}) or {}
        ok = compaction_event is not None
        response = {"ok": ok, "session_id": sid, "engine": data.get("engine", "legacy"),
                    "summary": data.get("summary", ""),
                    "tokens_before": data.get("tokens_before"),
                    "tokens_after": data.get("tokens_after"),
                    "summarized_messages": data.get("summarized_messages"),
                    "pruned_tool_results": data.get("pruned_tool_results"),
                    "forgotten_seqs": data.get("forgotten_seqs", [])}
        if not ok:
            failure_data = (failure_event.data if failure_event is not None else {}) or {}
            response["reason"] = str(failure_data.get("reason") or "no_compaction_event")
            response["message"] = str(failure_data.get("message") or "")
            response["stage"] = str(failure_data.get("stage") or "")
            response["remediation"] = str(failure_data.get("remediation") or "")
        return 200, response
    return None


def _context(console, home, query, method, segs, body):
    from .agent import FishRuntime

    if len(segs) >= 2 and segs[1] == "checkpoints" and method == "GET":
        from .context_checkpoint import ContextCheckpointStore
        sid = _first(query, "session") or ""
        root = pathlib.Path(home) / "context_checkpoints"
        store = ContextCheckpointStore(root)
        files = store.list(str(sid)) if sid else sorted(root.glob("*/*.json"))
        rows = []
        for path in files:
            try:
                data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
            except Exception:
                continue
            rows.append({"path": str(path), "name": pathlib.Path(path).name,
                         "session_id": data.get("session_id", sid),
                         "created_at": data.get("created_at"),
                         "reason": data.get("reason", ""),
                         "message_count": data.get("message_count", 0),
                         "tokens_before": data.get("tokens_before", 0)})
        return 200, {"session_id": str(sid), "checkpoints": rows, "count": len(rows)}
    if len(segs) >= 2 and segs[1] == "index" and method == "GET":
        from .context_index import ContextIndex
        sid = str(_first(query, "session") or "")
        with ContextIndex(home) as index:
            if sid:
                index.sync_session(sid)
            else:
                index.sync_all()
            payload = {"metrics": index.metrics(sid or None), "fts": index.fts_enabled}
            if sid:
                payload["timeline"] = index.timeline(sid)
                payload["facts"] = index.facts(sid)
                payload["artifacts"] = index.artifacts(sid)
            return 200, payload
    if len(segs) >= 2 and segs[1] == "search" and method == "GET":
        from .context_index import ContextIndex
        q = str(_first(query, "q") or _first(query, "query") or "")
        sid = str(_first(query, "session") or "") or None
        with ContextIndex(home) as index:
            index.sync_all()
            result = index.search(q, session_id=sid)
        return 200, result
    if len(segs) >= 2 and segs[1] == "restore" and method == "POST":
        from .context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from .session import SessionStore
        sid = str(body.get("session_id") or _first(query, "session") or "")
        checkpoint = str(body.get("checkpoint") or "")
        mode = str(body.get("mode") or "branch")
        if not sid or not checkpoint:
            return 400, {"error": "session_id and checkpoint are required"}
        root = (pathlib.Path(home) / "context_checkpoints").resolve()
        target = pathlib.Path(checkpoint).resolve()
        if root not in target.parents and target != root:
            return 400, {"error": "checkpoint must live under the context_checkpoints directory"}
        try:
            result = restore_checkpoint(
                ContextCheckpointStore(root), SessionStore(pathlib.Path(home) / "sessions"),
                sid, target, mode=mode)
        except Exception as exc:
            return 400, {"error": f"{type(exc).__name__}: {exc}"}
        return 200, result
    if method != "GET":
        return None
    cfg = effective_config(console, home)
    runtime = FishRuntime(console.cwd, config=cfg, home=home, provider=None)
    try:
        report = runtime.context_report(_first(query, "session"))
    finally:
        try:
            runtime.mcp.close_all()
        except Exception:
            pass
    return 200, report


def _agents(console, home, query, method, segs, body):
    store = AgentStore(home)
    if len(segs) >= 2 and segs[1] == "sections":
        if len(segs) == 2:
            if method == "GET":
                return 200, {"sections": store.list_sections()}
            if method == "POST":
                return 201, store.create_section(str(body.get("name") or ""))
        section_id = segs[2] if len(segs) > 2 else ""
        if len(segs) == 3 and method == "PUT":
            return 200, store.rename_section(section_id, str(body.get("name") or ""))
        if len(segs) == 3 and method == "DELETE":
            return 200, store.delete_section(section_id)
        if len(segs) == 4 and segs[3] == "move" and method == "POST":
            return 200, {"sections": store.move_section(section_id, int(body.get("delta") or 0))}
        return None
    if method == "GET" and len(segs) == 1:
        return 200, store.list()
    if method == "POST" and len(segs) == 1:
        name = body.get("name")
        if not name:
            return 400, {"error": "name is required"}
        spec = store.create(
            str(name), description=str(body.get("description", "")),
            persona=str(body.get("persona", "") or ""), model=body.get("model"),
            provider=body.get("provider"), skills=body.get("skills"),
            toolsets=body.get("toolsets"), disabled_tools=body.get("disabled_tools"),
            permission_mode=body.get("permission_mode"), workspace=body.get("workspace"),
            display_name=body.get("display_name"), section_id=body.get("section_id"),
            avatar_color=body.get("avatar_color"), mcp_servers=body.get("mcp_servers"),
            plugins=body.get("plugins"))
        return 201, spec
    if len(segs) == 2 and segs[1] == "current":
        current = store.current()
        if current is None:
            raise KeyError("no active agent")
        return 200, current
    if len(segs) == 2 and segs[1] == "clear-active":
        if method == "POST":
            store.clear_active()
            return 200, {"ok": True}
    name = segs[1]
    if len(segs) == 2:
        if method == "GET":
            spec = store.get(name)
            if spec is None:
                raise KeyError(f"unknown agent: {name}")
            return 200, {**spec, "persona": store.persona(name)}
        if method == "PUT":
            store.require(name)
            updates = {}
            for field in _PUT_AGENT_FIELDS:
                if field in body:
                    updates[field] = body[field]
            if "persona" in body and body["persona"] is not None:
                store.set_persona(name, str(body["persona"]))
            spec = store.update(name, **updates)
            return 200, {**spec, "persona": store.persona(name)}
        if method == "DELETE":
            try:
                removed = store.delete(name)
            except ValueError as exc:
                return 409, {"error": str(exc)}
            if not removed:
                raise KeyError(f"unknown agent: {name}")
            return 200, {"deleted": name}
    action = segs[2] if len(segs) > 2 else ""
    if method == "POST" and action == "use":
        store.use(name)
        return 200, {"ok": True, "current": name}
    if method == "POST" and action == "section":
        return 200, store.move_agent_to_section(name, body.get("section_id"))
    return None


def _workspaces(console, home, query, method, segs, body):
    store = WorkspaceStore(home)
    if method == "GET" and len(segs) == 1:
        return 200, store.list(include_archived=_bool(_first(query, "all"), False))
    if method == "POST" and len(segs) == 1:
        name = body.get("name")
        if not name:
            return 400, {"error": "name is required"}
        ws = store.create(str(name), path=body.get("path") or str(console.cwd),
                          description=str(body.get("description", "")))
        return 201, ws
    if len(segs) == 2 and segs[1] == "current":
        ws = store.get_active()
        if ws is None:
            raise KeyError("no active workspace")
        return 200, ws
    if len(segs) == 2 and segs[1] == "resolve":
        if method != "POST":
            return None
        path = body.get("path") or _first(query, "path")
        ws = store.resolve_path(path or ".")
        if ws is None:
            raise KeyError("no workspace matches path")
        return 200, ws
    key = segs[1]
    if len(segs) == 2:
        if method == "GET":
            return 200, store.require(key)
        if method == "PUT":
            name = body.get("name")
            if not str(name or "").strip():
                return 400, {"error": "name is required"}
            return 200, store.rename(key, str(name))
        if method == "DELETE":
            if not store.delete(key):
                raise KeyError(f"unknown workspace: {key}")
            return 200, {"deleted": key}
    if len(segs) == 3 and method == "POST" and segs[2] == "use":
        return 200, store.set_active(key)
    if len(segs) == 3 and segs[2] == "folders":
        if method == "POST":
            path = body.get("path")
            if not path:
                return 400, {"error": "path is required"}
            return 200, store.add_folder(key, path)
        if method == "DELETE":
            path = _first(query, "path")
            if not path:
                return 400, {"error": "path query is required"}
            removed = store.remove_folder(key, path)
            if not removed:
                raise KeyError("folder not found")
            return 200, {"removed": True}
    return None


def _cron(console, home, query, method, segs, body):
    cfg = effective_config(console, home)
    store = CronStore(home)
    if method == "GET" and len(segs) == 1:
        return 200, store.jobs()
    if method == "GET" and len(segs) == 2 and segs[1] == "templates":
        return 200, {"templates": list_templates()}
    if method == "POST" and len(segs) == 2 and segs[1] == "from-template":
        template_id = str(body.get("template_id") or "").strip()
        if not template_id:
            return 400, {"error": "template_id is required"}
        if get_template(template_id) is None:
            raise KeyError(f"unknown template: {template_id}")
        try:
            job = create_from_template(
                store, template_id,
                name=body.get("name") or None,
                schedule=body.get("schedule") or None,
                workdir=body.get("workdir") or str(console.cwd),
                deliver=body.get("deliver") or None,
            )
        except ValueError as exc:
            return 400, {"error": str(exc)}
        return 201, job
    if method == "POST" and len(segs) == 1:
        schedule = body.get("schedule")
        if not schedule:
            return 400, {"error": "schedule is required"}
        parsed = parse_schedule(schedule)
        job = store.create(name=str(body.get("name") or ""), prompt=str(body.get("prompt") or ""),
                           schedule=parsed, script=body.get("script"),
                           workdir=body.get("workdir") or str(console.cwd),
                           agent=body.get("agent"), model=body.get("model"),
                           provider=body.get("provider"),
                           deliver=str(body.get("deliver") or "local"),
                           repeat_times=body.get("repeat"),
                           max_retries=int(body.get("max_retries") or 0),
                           retry_backoff_seconds=float(body.get("retry_backoff_seconds") or 30.0),
                           notify_url=str(body.get("notify_url") or ""))
        return 201, job
    job_id = segs[1]
    if len(segs) == 2 and method == "GET":
        job = store.get(job_id)
        if job is None:
            raise KeyError(f"unknown job: {job_id}")
        return 200, job
    if len(segs) == 2 and method == "DELETE":
        if not store.delete(job_id):
            raise KeyError(f"unknown job: {job_id}")
        return 200, {"deleted": job_id}
    action = segs[2] if len(segs) > 2 else ""
    sched = Scheduler(home, config=cfg)
    if action == "pause":
        job = sched.pause(job_id)
        if job is None:
            raise KeyError(f"unknown job: {job_id}")
        return 200, job
    if action == "resume":
        job = sched.resume(job_id)
        if job is None:
            raise KeyError(f"unknown job: {job_id}")
        return 200, job
    if action == "run":
        return 200, sched.run_now(job_id)
    if action == "logs":
        if store.get(job_id) is None:
            raise KeyError(f"unknown job: {job_id}")
        if len(segs) >= 4:
            if method != "GET":
                return None
            entry = sched.log(job_id, segs[3])
            if entry is None:
                raise KeyError(f"unknown execution: {segs[3]}")
            return 200, entry
        return 200, sched.logs(job_id, limit=int(_first(query, "limit", "20") or 20))
    return None


def _skills(console, home, query, method, segs, body):
    hub = SkillHub(home, console.cwd)
    if method == "GET" and len(segs) == 1:
        q = _first(query, "query")
        if q:
            return 200, hub.search(q)
        rows = hub.library().list()
        installed = hub._lock().get("installed", {})
        for row in rows:
            record = installed.get(row.get("name"))
            if isinstance(record, dict):
                row["source"] = "installed"
                row["version"] = record.get("version") or ""
                row["install_source"] = record.get("source")
        return 200, rows
    if len(segs) >= 2 and segs[1] == "audit" and method == "GET":
        return 200, hub.audit()
    if len(segs) >= 2 and segs[1] == "taps":
        if method == "GET" and len(segs) == 2:
            return 200, hub.tap_list()
        if method == "POST" and len(segs) == 2:
            name, location = body.get("name"), body.get("location")
            if not name or not location:
                return 400, {"error": "name and location are required"}
            return 201, hub.tap_add(str(name), str(location))
        if len(segs) == 3 and method == "DELETE":
            if not hub.tap_remove(segs[2]):
                raise KeyError(f"unknown tap: {segs[2]}")
            return 200, {"removed": segs[2]}
        if len(segs) == 4 and segs[3] == "install" and method == "POST":
            if not body.get("skill"):
                return 400, {"error": "skill is required"}
            return 200, hub.install_from_tap(segs[2], str(body["skill"]),
                                             force=_bool(body.get("force"), False))
    if method == "POST" and len(segs) == 1:
        name = str(body.get("name") or "").strip()
        if not name:
            return 400, {"error": "name is required"}
        content = body.get("content")
        if content is None:
            content = body.get("body", "")
        return 201, hub.create_skill(name, str(body.get("description") or ""), str(content or ""))
    if method == "PUT" and len(segs) == 2:
        content = body.get("content")
        if content is None:
            content = body.get("body")
        if content is None:
            return 400, {"error": "content is required"}
        description = body.get("description")
        return 200, hub.save_skill(segs[1], None if description is None else str(description), str(content))
    if method == "GET" and len(segs) == 2:
        detail = hub.skill_detail(segs[1])
        if detail is None:
            raise KeyError(f"unknown skill: {segs[1]}")
        return 200, detail
    if method == "GET" and len(segs) == 3 and segs[2] == "file":
        rel = str(_first(query, "path", "") or "")
        if not rel:
            return 400, {"error": "path is required"}
        try:
            return 200, hub.skill_file(segs[1], rel)
        except FileNotFoundError:
            raise KeyError(f"unknown skill file: {rel}")
    if segs[1] == "install" and method == "POST":
        source = body.get("source")
        if not source:
            return 400, {"error": "source is required"}
        record = hub.install(str(source), name=body.get("name"),
                             force=_bool(body.get("force"), False))
        return 201, record
    if segs[1] == "update" and method == "POST":
        return 200, hub.update(body.get("name"))
    if len(segs) == 2 and method == "DELETE":
        if not hub.uninstall(segs[1]):
            raise KeyError(f"unknown skill: {segs[1]}")
        return 200, {"removed": segs[1]}
    return None


def _plugins(console, home, query, method, segs, body):
    cfg = effective_config(console, home)
    manager = PluginManager(home, cwd=str(console.cwd), config=cfg)
    if len(segs) >= 2 and segs[1] == "indexes":
        result = wave3.plugin_indexes(home, query, method, segs, body)
        if result is not None:
            return result
    if len(segs) >= 2 and segs[1] == "discover":
        if len(segs) >= 3 and segs[2] == "install" and method == "POST":
            return wave3.install_discovered_plugin(console, home, body)
        if method == "GET" and len(segs) == 2:
            return wave3.discover_plugins(home, query, body)
        return None
    if len(segs) >= 2 and segs[1] == "builtin":
        import copy
        data = settings.load_home_config(home)
        defaults = {
            "subagents": {"max_depth": 3, "max_parallel": 4,
                          "default_model": "same", "allow_model_choice": True},
            "terminal": {"max_sessions": 16, "timeout_seconds": 120,
                         "max_output_chars": 200000},
            "auto_approval_review": False,
        }
        stored = data.get("builtin_plugins") if isinstance(data.get("builtin_plugins"), dict) else {}
        merged = copy.deepcopy(defaults)
        for section in ("subagents", "terminal"):
            if isinstance(stored.get(section), dict):
                merged[section].update(stored[section])
        if "auto_approval_review" in stored:
            merged["auto_approval_review"] = bool(stored["auto_approval_review"])
        if method == "GET" and len(segs) == 2:
            return 200, merged
        if method in ("POST", "PUT") and len(segs) == 2:
            body_sub = body.get("subagents") if isinstance(body.get("subagents"), dict) else None
            body_term = body.get("terminal") if isinstance(body.get("terminal"), dict) else None
            if body_sub:
                for key, lo, hi in (("max_depth", 1, 16), ("max_parallel", 1, 64)):
                    if key in body_sub:
                        try:
                            value = int(body_sub[key])
                        except (TypeError, ValueError):
                            return 400, {"error": f"subagents.{key} must be an integer"}
                        if value < lo or value > hi:
                            return 400, {"error": f"subagents.{key} out of range"}
                        merged["subagents"][key] = value
                if "default_model" in body_sub:
                    merged["subagents"]["default_model"] = str(body_sub.get("default_model") or "same")
                if "allow_model_choice" in body_sub:
                    merged["subagents"]["allow_model_choice"] = _bool(body_sub.get("allow_model_choice"), True)
            if body_term:
                for key, lo, hi in (("max_sessions", 1, 64), ("timeout_seconds", 1, 3600),
                                    ("max_output_chars", 1000, 2000000)):
                    if key in body_term:
                        try:
                            value = int(body_term[key])
                        except (TypeError, ValueError):
                            return 400, {"error": f"terminal.{key} must be an integer"}
                        if value < lo or value > hi:
                            return 400, {"error": f"terminal.{key} out of range"}
                        merged["terminal"][key] = value
            if "auto_approval_review" in body:
                merged["auto_approval_review"] = _bool(body.get("auto_approval_review"), False)
            data["builtin_plugins"] = merged
            settings.save_home_config(home, data)
            return 200, merged
        return None
    if method == "GET" and len(segs) == 1:
        return 200, [{"name": name, "path": str(path), "enabled": manager.enabled(name)}
                     for name, path in manager.discover().items()]
    if segs[1] == "install" and method == "POST":
        source = body.get("source")
        if not source:
            return 400, {"error": "source is required"}
        return 201, manager.install(str(source), name=body.get("name"),
                                    force=_bool(body.get("force"), False))
    name = segs[1]
    directories = manager.discover()
    if len(segs) == 2:
        if name not in directories:
            raise KeyError(f"unknown plugin: {name}")
        if method == "GET":
            return 200, {"manifest": load_manifest(directories[name]), "enabled": manager.enabled(name),
                         "path": str(directories[name])}
        if method == "DELETE":
            if not manager.remove(name):
                raise KeyError(f"unknown plugin: {name}")
            return 200, {"removed": name}
    if len(segs) == 3 and method == "POST" and segs[2] in ("enable", "disable"):
        if name not in directories:
            raise KeyError(f"unknown plugin: {name}")
        if segs[2] == "enable":
            manager.enable(name)
        else:
            manager.disable(name)
        return 200, {"enabled": manager.enabled(name)}
    return None


def _mcp(console, home, query, method, segs, body):
    from .mcp_logs import McpLogStore

    cfg = effective_config(console, home)
    if len(segs) == 2 and segs[1] == "import" and method == "POST":
        return wave3.mcp_import(home, body)
    data = settings.load_home_config(home)
    servers = data.setdefault("mcp_servers", {})
    log_store = McpLogStore(home)
    manager = McpManager(cfg, cwd=str(console.cwd), log_store=log_store, home=home)

    def record(kind: str, server: str, **fields) -> None:
        try:
            log_store.append(kind, server, **fields)
        except Exception:
            pass

    if method == "GET" and len(segs) == 1:
        return 200, {"servers": manager.list_servers()}
    if method == "GET" and len(segs) == 2 and segs[1] == "logs":
        try:
            limit = int(_first(query, "limit", "50") or 50)
        except (TypeError, ValueError):
            limit = 50
        server_filter = _first(query, "server")
        rows = log_store.recent(limit=limit, server=str(server_filter) if server_filter else None)
        return 200, {"logs": rows, "count": len(rows)}
    if method == "POST" and len(segs) == 1:
        name = body.get("name")
        if not name or not (body.get("command") or body.get("url")):
            return 400, {"error": "name and command/url are required"}
        entry = {"enabled": True}
        if body.get("command"):
            entry["command"] = body["command"]
            entry["args"] = list(body.get("args") or [])
        else:
            entry["url"] = body["url"]
        for key in ("env", "headers", "trust", "timeout"):
            if body.get(key) is not None:
                entry[key] = body[key]
        if isinstance(body.get("oauth"), dict) and body["oauth"]:
            entry["oauth"] = dict(body["oauth"])
        include = body.get("tools_include")
        exclude = body.get("tools_exclude")
        if include is not None or exclude is not None:
            if include is not None and not isinstance(include, list):
                return 400, {"error": "tools_include must be a list"}
            if exclude is not None and not isinstance(exclude, list):
                return 400, {"error": "tools_exclude must be a list"}
            tools_filter: dict = {}
            if include is not None:
                tools_filter["include"] = [str(item) for item in include]
            if exclude is not None:
                tools_filter["exclude"] = [str(item) for item in exclude]
            entry["tools"] = tools_filter
        servers[str(name)] = entry
        settings.save_home_config(home, data)
        record("server_added", str(name), ok=True,
               detail=f"{'http' if body.get('url') else 'stdio'} · trust={entry.get('trust', 'prompt')}")
        return (201, {"name": name, "config": entry})
    if len(segs) == 2 and method == "DELETE":
        if servers.pop(segs[1], None) is None:
            raise KeyError(f"unknown mcp server: {segs[1]}")
        settings.save_home_config(home, data)
        record("server_removed", segs[1], ok=True)
        return 200, {"removed": segs[1]}
    name = segs[1]
    if len(segs) == 4 and segs[2] == "oauth" and method == "POST":
        if name not in servers:
            raise KeyError(f"unknown mcp server: {name}")
        oauth = servers[name].get("oauth") if isinstance(servers[name], dict) else None
        if not isinstance(oauth, dict) or not oauth:
            return 400, {"error": "oauth is not configured for this server"}
        from .mcp_oauth import OAuthTokenManager
        oauth_manager = OAuthTokenManager(name, oauth, home)
        try:
            if segs[3] == "start":
                result = oauth_manager.authorization_url()
                record("oauth_start", name, ok=True, detail="authorization_url_issued")
                return 200, result
            if segs[3] == "callback":
                token = oauth_manager.complete_authorization(
                    str(body.get("code") or ""), str(body.get("state") or ""))
                record("oauth_token", name, ok=True, detail="access_token_stored")
                return 200, {"ok": True, "token_type": token.get("token_type"),
                             "expires_in": token.get("expires_in")}
        except Exception as exc:
            record("oauth_error", name, ok=False, error=f"{type(exc).__name__}: {exc}")
            return 400, {"error": f"{type(exc).__name__}: {exc}"}
        return None
    if len(segs) == 3 and segs[2] in ("resources", "prompts") and method == "GET":
        if name not in servers:
            raise KeyError(f"unknown mcp server: {name}")
        if segs[2] == "resources":
            result = manager.server_resources(name)
            record("resources_listed", name, ok=bool(result.get("ok")),
                   count=int(result.get("count") or 0), error=result.get("error"))
        else:
            result = manager.server_prompts(name)
            record("prompts_listed", name, ok=bool(result.get("ok")),
                   count=int(result.get("count") or 0), error=result.get("error"))
        return 200, result
    if len(segs) == 4 and method == "POST" and segs[2] == "resources" and segs[3] == "read":
        if name not in servers:
            raise KeyError(f"unknown mcp server: {name}")
        result = manager.read_resource(name, str(body.get("uri") or ""))
        record("resource_read", name, ok=bool(result.get("ok")), error=result.get("error"))
        return 200, result
    if len(segs) == 4 and method == "POST" and segs[2] == "prompts" and segs[3] == "get":
        if name not in servers:
            raise KeyError(f"unknown mcp server: {name}")
        result = manager.get_prompt(name, str(body.get("name") or ""), body.get("arguments") or {})
        record("prompt_get", name, ok=bool(result.get("ok")), error=result.get("error"))
        return 200, result
    if len(segs) == 3 and segs[2] == "tools":
        if name not in servers:
            raise KeyError(f"unknown mcp server: {name}")
        if method == "GET":
            result = manager.server_tools(name)
            if result.get("ok"):
                record("tools_listed", name, ok=True, count=int(result.get("count") or 0),
                       detail=f"{result.get('allowed', 0)}/{result.get('count', 0)} allowed")
            else:
                record("tools_listed", name, ok=False, error=result.get("error"))
            return 200, result
        if method == "POST":
            include = body.get("include")
            exclude = body.get("exclude")
            if include is not None and not isinstance(include, list):
                return 400, {"error": "include must be a list or null"}
            if exclude is not None and not isinstance(exclude, list):
                return 400, {"error": "exclude must be a list"}
            tools_filter: dict = {}
            if include is not None:
                tools_filter["include"] = [str(item) for item in include]
            if exclude is not None:
                tools_filter["exclude"] = [str(item) for item in exclude]
            if tools_filter:
                servers[name]["tools"] = tools_filter
            else:
                servers[name].pop("tools", None)
            settings.save_home_config(home, data)
            record("tool_filter_updated", name, ok=True,
                   detail=f"include={tools_filter.get('include')} exclude={tools_filter.get('exclude')}")
            return 200, {"name": name, "tool_filter": {
                "include": tools_filter.get("include"),
                "exclude": list(tools_filter.get("exclude") or []),
            }}
        return None
    if len(segs) == 3 and method == "POST":
        action = segs[2]
        if action == "test":
            result = manager.test_server(name)
            record("test", name, ok=bool(result.get("ok")),
                   error=result.get("error"), count=len(result.get("tools") or []),
                   detail=", ".join(result.get("tools") or []))
            return 200, result
        if action in ("enable", "disable"):
            if name not in servers:
                raise KeyError(f"unknown mcp server: {name}")
            servers[name]["enabled"] = action == "enable"
            settings.save_home_config(home, data)
            record("server_enabled" if action == "enable" else "server_disabled",
                   name, ok=True, detail=action)
            return 200, {"enabled": servers[name]["enabled"]}
    return None


def _models(console, home, query, method, segs, body):
    if method == "GET" and len(segs) == 1:
        cfg = effective_config(console, home)
        from .context import resolve_context_window
        from . import hermes_catalog

        models_by_provider: dict = {}
        for name, spec in (cfg.get("providers") or {}).items():
            if not isinstance(spec, dict):
                continue
            ids: list[str] = []
            raw_models = spec.get("models")
            if isinstance(raw_models, dict):
                ids = [str(item) for item in raw_models.keys()]
            elif isinstance(raw_models, list):
                ids = [str(item) for item in raw_models]
            for key in ("default_model", "model"):
                if spec.get(key) and str(spec[key]) not in ids:
                    ids.append(str(spec[key]))
            catalog_provider = hermes_catalog.get_provider(name) or {}
            overrides = cfg.get("model_context_windows") or {}
            enriched = []
            for mid in ids:
                meta = (catalog_provider.get("models") or {}).get(mid) or {}
                context = int(meta.get("context") or 0)
                try:
                    override = overrides.get(mid) if isinstance(overrides, dict) else None
                    if override:
                        context = int(override)
                except (TypeError, ValueError):
                    pass
                enriched.append({"id": mid, "name": meta.get("name") or mid,
                                 "context": context,
                                 "output": int(meta.get("output") or 0),
                                 "reasoning": bool(meta.get("reasoning")),
                                 "tool_call": bool(meta.get("tool_call")),
                                 "source": "configured", "configured": True})
            models_by_provider[name] = enriched
        return 200, {"model": cfg.get("model"), "provider": cfg.get("provider"),
                     "list": models.list_models(cfg), "providers": sorted((cfg.get("providers") or {})),
                     "active_context_window": resolve_context_window(cfg),
                     "models_by_provider": models_by_provider}
    if method == "POST" and segs[1] == "set":
        name = body.get("model")
        if not name:
            return 400, {"error": "model is required"}
        result = models.set_active_model(home, str(name), body.get("provider"),
                                         add_if_missing=_bool(body.get("add_if_missing"), True))
        return 200, result
    return None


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


def _providers(console, home, query, method, segs, body):
    cfg = effective_config(console, home)
    if method == "GET" and len(segs) == 1:
        raw = settings.load_home_config(home).get("providers") or {}
        enriched = {name: _enrich_provider(home, name, entry, cfg)
                    for name, entry in raw.items() if isinstance(entry, dict)}
        return 200, {"providers": enriched, "active": {"provider": cfg.get("provider"),
                                                       "model": cfg.get("model")},
                     "api_modes": ["chat_completions", "codex_responses", "anthropic_messages"]}
    if method == "POST" and len(segs) == 1:
        name = str(body.get("name") or "").strip()
        base_url = str(body.get("base_url") or body.get("api") or "").strip()
        if not name or not base_url:
            return 400, {"error": "name and base_url are required"}
        from .permissions import validate_outbound_url
        try:
            validate_outbound_url(base_url)
        except ValueError as exc:
            return 400, {"error": f"invalid base_url: {exc}"}
        key_env = str(body.get("key_env") or "").strip()
        api_key = str(body.get("api_key") or "").strip()
        if api_key and not key_env:
            key_env = "".join(ch if ch.isalnum() else "_" for ch in name.upper()) + "_API_KEY"
        if key_env:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", key_env):
                return 400, {"error": "key_env must be an upper-case env var name"}
            existing = settings.load_home_config(home).get("providers") or {}
            if not api_key and any(isinstance(item, dict)
                                   and str(item.get("key_env") or "") == key_env
                                   for item in existing.values()):
                return 400, {"error": "key_env is already used by another provider"}
        entry = models.add_provider(home, name, base_url=base_url, key_env=key_env,
                                    default_model=str(body.get("default_model") or ""),
                                    models=body.get("models"),
                                    api_mode=str(body.get("api_mode") or ""))
        if api_key and key_env:
            settings.set_dotenv_value(home, key_env, api_key)
        return 201, _enrich_provider(home, name, entry, cfg)
    if len(segs) == 2 and method == "PUT":
        from .permissions import validate_outbound_url
        all_providers = settings.load_home_config(home).get("providers") or {}
        before = all_providers.get(segs[1]) or {}
        fields = {key: body.get(key) for key in ("base_url", "api", "key_env", "default_model",
                                                 "model", "api_mode", "name") if body.get(key) not in (None, "")}
        if fields.get("api_mode"):
            from .providers import normalize_api_mode
            fields["api_mode"] = normalize_api_mode(fields["api_mode"])
        if "models" in body and body["models"] is not None:
            fields["models"] = body["models"]
        new_url = str(fields.get("base_url") or fields.get("api") or "").strip()
        if new_url:
            try:
                validate_outbound_url(new_url)
            except ValueError as exc:
                return 400, {"error": f"invalid base_url: {exc}"}
        old_base = str(before.get("base_url") or before.get("api") or "")
        endpoint_changed = bool(new_url and old_base and new_url != old_base)
        new_key_env = str(fields.get("key_env") or "").strip()
        if new_key_env:
            if not re.fullmatch(r"[A-Z][A-Z0-9_]*", new_key_env):
                return 400, {"error": "key_env must be an upper-case env var name"}
            if endpoint_changed and new_key_env != str(before.get("key_env") or ""):
                return 400, {"error": "cannot change base_url and key_env in the same request"}
            if any(name != segs[1] and isinstance(item, dict)
                   and str(item.get("key_env") or "") == new_key_env
                   for name, item in all_providers.items()):
                return 400, {"error": "key_env is already used by another provider"}
        entry = models.update_provider(home, segs[1], fields)
        new_base = str(entry.get("base_url") or entry.get("api") or "")
        if endpoint_changed or (old_base and new_base and old_base != new_base):
            # A changed endpoint must not inherit the previously stored key.
            key_env = str(before.get("key_env") or "").strip()
            shared = any(name != segs[1] and isinstance(item, dict)
                         and str(item.get("key_env") or "") == key_env
                         for name, item in all_providers.items())
            if key_env and not shared:
                settings.delete_dotenv_value(home, key_env)
            data = settings.load_home_config(home)
            providers = data.get("providers") or {}
            if isinstance(providers.get(segs[1]), dict):
                providers[segs[1]].pop("api_key", None)
                settings.save_home_config(home, data)
                entry = providers[segs[1]]
        return 200, {"entry": _enrich_provider(home, segs[1], entry, cfg)}
    if len(segs) == 3 and method == "POST" and segs[2] == "models":
        if isinstance(body.get("models"), list) and body.get("models"):
            entry, added = models.add_provider_models(home, segs[1], body.get("models"))
            return 200, {"entry": _enrich_provider(home, segs[1], entry, cfg), "added": added}
        entry = models.add_provider_model(home, segs[1], str(body.get("model") or ""))
        return 200, {"entry": _enrich_provider(home, segs[1], entry, cfg), "added": [str(body.get("model"))]}
    if len(segs) == 4 and method == "PUT" and segs[2] == "models":
        new_model = body.get("model") or body.get("new_model")
        entry = models.rename_provider_model(home, segs[1], segs[3], str(new_model or ""),
                                             body.get("context_window"))
        return 200, {"entry": _enrich_provider(home, segs[1], entry, cfg)}
    if len(segs) == 4 and method == "DELETE" and segs[2] == "models":
        entry = models.remove_provider_model(home, segs[1], segs[3])
        return 200, {"entry": _enrich_provider(home, segs[1], entry, cfg)}
    if len(segs) == 3 and method == "POST" and segs[2] == "sync-models":
        result = models.fetch_provider_models(home, segs[1], cfg)
        return 200, result
    if len(segs) == 3 and segs[2] == "key" and method == "POST":
        raw_providers = settings.load_home_config(home).get("providers") or {}
        if segs[1] not in raw_providers:
            raise KeyError(f"unknown provider: {segs[1]}")
        key_env = str(raw_providers[segs[1]].get("key_env") or "").strip()
        if not key_env:
            return 400, {"error": "provider has no key_env configured"}
        value = str(body.get("value") or "").strip()
        if not value:
            return 400, {"error": "value is required"}
        settings.set_dotenv_value(home, key_env, value)
        return 200, {"provider": segs[1], "key_env": key_env, "set": True}
    if len(segs) == 3 and segs[2] == "test" and method == "POST":
        result = models.test_provider(home, segs[1], cfg)
        return 200, result
    if len(segs) == 2 and method == "DELETE":
        try:
            removed = models.remove_provider(home, segs[1], force=_bool(_first(query, "force"), False))
        except ValueError as exc:
            return 409, {"error": str(exc)}
        if not removed:
            raise KeyError(f"unknown provider: {segs[1]}")
        return 200, {"removed": segs[1]}
    return None


def _catalog(console, home, query, method, segs, body):
    if method != "GET":
        return None
    from . import hermes_catalog

    limit_raw = _first(query, "limit")
    try:
        limit = int(limit_raw) if limit_raw else 50
    except ValueError:
        limit = 50
    result = hermes_catalog.search_catalog(_first(query, "query") or _first(query, "q") or "",
                                           provider=_first(query, "provider"), limit=limit)
    return 200, result


def _import(console, home, query, method, segs, body):
    if method != "POST" or len(segs) != 2 or segs[1] != "hermes":
        return None
    from .hermes_import import import_hermes

    source = body.get("source") or None
    summary = import_hermes(source, home, copy_keys=_bool(body.get("copy_keys"), True))
    return 200, summary


def _profiles(console, home, query, method, segs, body):
    manager = profiles.ProfileManager(console.home)
    if method == "GET" and len(segs) == 1:
        names = manager.list()
        details = []
        for name in names:
            try:
                details.append(manager.show(name))
            except ValueError:
                continue
        return 200, {"profiles": names, "current": manager.current(), "details": details}
    if method == "POST" and len(segs) == 1:
        name = body.get("name")
        if not name:
            return 400, {"error": "name is required"}
        path = manager.create(str(name), clone=_bool(body.get("clone"), False),
                              clone_skills=_bool(body.get("clone_skills"), False))
        return 201, {"name": name, "home": str(path)}
    if len(segs) == 3 and segs[2] == "use" and method == "POST":
        manager.use(segs[1])
        return 200, {"current": manager.current()}
    if len(segs) == 2 and method == "DELETE":
        try:
            from . import runtime_cache
            runtime_cache.evict_runtimes_under(console.home / "profiles" / segs[1])
        except Exception:
            pass
        try:
            removed = manager.delete(segs[1], force=_bool(_first(query, "force"), False))
        except ValueError as exc:
            return 409, {"error": str(exc)}
        if not removed:
            raise KeyError(f"unknown profile: {segs[1]}")
        return 200, {"removed": segs[1]}
    return None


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


_SECRET_KEYS = ("api_key", "apikey", "token", "secret", "password", "authorization",
                "auth", "headers", "env", "client_secret")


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


def _config(console, home, query, method, segs, body):
    if method == "GET" and len(segs) == 1:
        return 200, _redact_config(settings.load_home_config(home))
    if method == "GET" and len(segs) == 2 and segs[1] == "schema":
        from .configschema import build_config_schema

        raw = settings.load_home_config(home)
        effective = load_config(console.cwd, home=str(home), env=dict(os.environ))
        return 200, build_config_schema(_redact_config(raw), effective)
    if method == "POST" and segs[1] == "set":
        key = body.get("key")
        if not key:
            return 400, {"error": "key is required"}
        current = settings.load_home_config(home)
        value = _merge_masked(body.get("value"), _nested_current(current, str(key)))
        settings.set_config_value(home, str(key), value)
        return 200, {"ok": True}
    if method == "POST" and segs[1] == "unset":
        key = body.get("key")
        if not key:
            return 400, {"error": "key is required"}
        return 200, {"removed": settings.unset_config_value(home, str(key))}
    return None


def _connections(console, home, query, method, segs, body):
    if len(segs) >= 2 and segs[1] == "apps":
        store = ConnectionStore(home)
        if len(segs) == 2 and method == "GET":
            return 200, store.apps_payload()
        if len(segs) >= 4 and segs[3] == "connect" and method == "POST":
            slug = segs[2]
            account = store.connect_app(slug, alias=body.get("alias"),
                                        credentials=body.get("credentials"))
            return 201, account
        if len(segs) >= 4 and segs[3] == "disconnect" and method == "POST":
            account_id = body.get("account_id")
            if not account_id:
                return 400, {"error": "account_id is required"}
            removed = store.disconnect_app(str(account_id), slug=segs[2])
            return 200, {"ok": True, "removed": removed}
        if (len(segs) == 6 and segs[3] == "accounts" and segs[5] == "rename"
                and method == "POST"):
            return 200, store.rename_account(segs[4], str(body.get("alias") or ""))
        return None
    if len(segs) >= 2 and segs[1] == "messaging":
        store = MessagingStore(home)
        if len(segs) == 2 and method == "GET":
            return 200, {"platforms": store.platforms()}
        if len(segs) == 3 and method == "GET":
            return 200, store.platform(segs[2])
        if len(segs) == 3 and method == "PUT":
            return 200, store.update_platform(
                segs[2], enabled=body.get("enabled") if "enabled" in body else None,
                env=body.get("env") if isinstance(body.get("env"), dict) else None,
                clear_env=body.get("clear_env") if isinstance(body.get("clear_env"), list) else None)
        if len(segs) == 5 and segs[3] == "qr" and method == "POST":
            if segs[2] != "weixin":
                return None
            if segs[4] == "start":
                return 200, store.start_weixin_qr(bot_type=str(body.get("bot_type") or "3"),
                                                  base_url=body.get("base_url"))
            if segs[4] == "status":
                qrcode = str(body.get("qrcode") or "")
                if not qrcode:
                    return 400, {"error": "qrcode is required"}
                return 200, store.poll_weixin_qr(qrcode, base_url=body.get("base_url"))
        if len(segs) == 5 and segs[3] == "pairing" and method == "POST":
            user_id = str(body.get("user_id") or "")
            if segs[4] == "approve":
                return 200, store.approve_pairing(segs[2], user_id)
            if segs[4] == "revoke":
                return 200, store.revoke_pairing(segs[2], user_id)
        return None
    return None


def _gateway(console, home, query, method, segs, body):
    cfg = effective_config(console, home)
    if method == "GET" and len(segs) == 1:
        gateway = Gateway(home, config=cfg, cwd=str(console.cwd))
        return 200, gateway.status()
    if method == "GET" and len(segs) == 2 and segs[1] == "routes":
        return 200, Gateway(home, config=cfg, cwd=str(console.cwd)).routes()
    if method == "GET" and len(segs) == 2 and segs[1] == "pairs":
        store = PairingStore(home)
        platform = _first(query, "platform") or "default"
        return 200, {platform: store.list_pending(platform)}
    if method == "POST" and len(segs) == 2 and segs[1] == "pair-approve":
        platform, code = body.get("platform"), body.get("code")
        if not platform or not code:
            return 400, {"error": "platform and code are required"}
        if not PairingStore(home).verify(str(platform), str(code), body.get("user_id")):
            return 400, {"error": "pairing code rejected"}
        return 200, {"approved": True}
    return None


_SESSION_COLORS = {"red", "orange", "yellow", "green", "blue", "purple", "pink", "gray"}

_IMAGE_EXTS = {"png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "heic", "heif", "tif", "tiff"}
_LIBRARY_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".hermes",
                      ".idea", ".vscode", "dist", "build", "resources", "release", "coverage",
                      "target", "__MACOSX", ".next", ".nuxt", ".cache", ".turbo",
                      ".mypy_cache", ".pytest_cache"}


def _iso_mtime(path: pathlib.Path) -> str:
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
    except OSError:
        return ""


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


def run_event_stream(job_id: str, since: int = 0, home=None):
    """Server-Sent Events generator for a streaming turn job.

    Yields concrete SSE frames (``event: update`` with a JSON snapshot,
    ``: keepalive`` comments while idle, and a final ``event: done`` frame).
    """
    from .stream_jobs import run_signature

    snapshot = _TURN_JOBS.get(job_id, since, home=home)
    if snapshot is None:
        raise KeyError(f"unknown run: {job_id}")
    yield "retry: 1000\n\n"
    last_seq = max(0, int(since or 0))
    last_signature = None
    while True:
        snapshot = _TURN_JOBS.get(job_id, last_seq, home=home)
        if snapshot is None:
            break
        signature = run_signature(snapshot)
        if signature != last_signature:
            payload = {
                "job_id": job_id,
                "session_id": snapshot.get("session_id"),
                "trace_id": snapshot.get("trace_id") or "",
                "status": snapshot.get("status"),
                "reply": snapshot.get("reply") or "",
                "error": snapshot.get("error") or "",
                "events": snapshot.get("events") or [],
                "pending_approvals": snapshot.get("pending_approvals") or [],
            }
            update_seq = max([last_seq] + [int(item.get("seq") or 0) for item in payload["events"]
                                           if str(item.get("seq") or "").isdigit()] or [0])
            yield ("event: update\ndata: " + json.dumps(payload, ensure_ascii=False)
                   + f"\nid: {update_seq}\n\n")
            for item in payload["events"]:
                try:
                    last_seq = max(last_seq, int(item.get("seq") or 0))
                except (TypeError, ValueError):
                    continue
            # Recompute from the post-advance cursor so the next loop iteration
            # does not emit an empty duplicate update.
            advanced = _TURN_JOBS.get(job_id, last_seq, home=home)
            last_signature = run_signature(advanced) if advanced is not None else signature
        if snapshot.get("status") != "running":
            done_payload = {
                "job_id": job_id,
                "status": snapshot.get("status"),
                "reply": snapshot.get("reply") or "",
                "error": snapshot.get("error") or "",
                "trace_id": snapshot.get("trace_id") or "",
            }
            yield ("event: done\ndata: " + json.dumps(done_payload, ensure_ascii=False)
                   + f"\nid: {last_seq}\n\n")
            break
        if _TURN_JOBS.wait(job_id, last_seq, last_signature, timeout=1.0, home=home) is not None:
            continue
        yield ": keepalive\n\n"


def _terminals(console, home, query, method, segs, body):
    """Persistent workspace terminal sessions (PTY)."""
    if len(segs) == 1:
        if method == "GET":
            return 200, {"terminals": _TERMINALS.list()}
        if method == "POST":
            try:
                cols = int(body.get("cols") or 100)
                rows = int(body.get("rows") or 30)
            except (TypeError, ValueError):
                return 400, {"error": "cols/rows must be integers"}
            snapshot = _TERMINALS.create(console.cwd, cwd=body.get("cwd"),
                                         shell=body.get("shell"), cols=cols, rows=rows)
            return 201, snapshot
        return None
    session_id = segs[1]
    if len(segs) == 2:
        if method == "GET":
            since_raw = _first(query, "since")
            try:
                since = None if since_raw is None else int(since_raw)
            except (TypeError, ValueError):
                since = None
            styled_raw = _first(query, "styled_since")
            try:
                styled_since = None if styled_raw is None else int(styled_raw)
            except (TypeError, ValueError):
                styled_since = None
            snapshot = _TERMINALS.snapshot(session_id, since, styled_since)
            if snapshot is None:
                raise KeyError(f"unknown terminal: {session_id}")
            return 200, snapshot
        if method == "DELETE":
            if not _TERMINALS.close(session_id):
                raise KeyError(f"unknown terminal: {session_id}")
            return 200, {"ok": True, "closed": session_id}
        return None
    action = segs[2]
    if method == "POST" and action == "input":
        if _TERMINALS.snapshot(session_id, since=None) is None:
            raise KeyError(f"unknown terminal: {session_id}")
        text = body.get("text")
        if text is None:
            return 400, {"error": "text is required"}
        result = _TERMINALS.write(session_id, str(text))
        if result is None:
            raise KeyError(f"unknown terminal: {session_id}")
        if not result:
            return 400, {"error": "terminal is not running"}
        return 200, {"ok": True}
    if method == "POST" and action == "resize":
        try:
            cols = int(body.get("cols"))
            rows = int(body.get("rows"))
        except (TypeError, ValueError):
            return 400, {"error": "cols/rows must be integers"}
        result = _TERMINALS.resize(session_id, cols, rows)
        if result is None:
            raise KeyError(f"unknown terminal: {session_id}")
        return 200, {"ok": bool(result)}
    if method == "POST" and action == "close":
        if not _TERMINALS.close(session_id):
            raise KeyError(f"unknown terminal: {session_id}")
        return 200, {"ok": True, "closed": session_id}
    return None


def _runs(console, home, query, method, segs, body):
    """Polling and control surface for streaming turn jobs."""
    if len(segs) < 2:
        return 404, {"error": "not found"}
    job_id = segs[1]
    if len(segs) == 2 and method == "GET":
        try:
            since = int(_first(query, "since", 0) or 0)
        except (TypeError, ValueError):
            since = 0
        result = _TURN_JOBS.get(job_id, since, home=home)
        if result is None:
            raise KeyError(f"unknown run: {job_id}")
        return 200, result
    if len(segs) == 3 and segs[2] == "interrupt" and method == "POST":
        if not _TURN_JOBS.interrupt(job_id):
            raise KeyError(f"unknown run: {job_id}")
        return 200, {"ok": True, "job_id": job_id}
    if len(segs) == 3 and segs[2] == "steer" and method == "POST":
        text = str(body.get("text") or "").strip()
        if not text:
            return 400, {"error": "text is required"}
        if not _TURN_JOBS.steer(job_id, text):
            raise KeyError(f"unknown run: {job_id}")
        return 200, {"ok": True, "job_id": job_id}
    if len(segs) == 4 and segs[2] == "approvals" and method == "POST":
        allow = _bool(body.get("allow"), False)
        if not _TURN_JOBS.decide(job_id, segs[3], allow):
            raise KeyError(f"unknown or resolved approval: {segs[3]}")
        return 200, {"ok": True, "job_id": job_id, "request_id": segs[3], "allow": allow}
    return 404, {"error": "not found"}


def _users(console, home, query, method, segs, body):
    """Multi-user token management (admin only; RBAC enforced by dispatch)."""
    from .auth import UserStore

    store = UserStore(home)
    if method == "GET":
        return 200, {"users": store.list_users()}
    if method == "POST" and len(segs) == 1:
        name = str(body.get("name") or "").strip()
        role = str(body.get("role") or "operator").strip().lower()
        token = body.get("token")
        user, raw_token = store.create(name, role, token=str(token) if token else None)
        return 201, {"user": user, "token": raw_token,
                     "note": "store this token now; it is not shown again"}
    if method == "POST" and len(segs) == 2:
        target = segs[1]
        if "role" in body:
            user = store.set_role(target, str(body.get("role") or ""))
            if user is None:
                raise KeyError(f"unknown user: {target}")
            return 200, {"user": user}
        if "enabled" in body:
            user = store.set_enabled(target, bool(body.get("enabled")))
            if user is None:
                raise KeyError(f"unknown user: {target}")
            return 200, {"user": user}
        raise ValueError("expected role or enabled")
    if method == "DELETE" and len(segs) == 2:
        if not store.remove(segs[1]):
            raise KeyError(f"unknown user: {segs[1]}")
        return 200, {"deleted": segs[1]}
    return 405, {"error": "method not allowed"}


def _audit(console, home, query, method, segs, body):
    from .auth import AuditLog

    if method != "GET":
        return 405, {"error": "method not allowed"}
    try:
        limit = int(_first(query, "limit", 100) or 100)
    except (TypeError, ValueError):
        limit = 100
    return 200, {"entries": AuditLog(home).entries(limit=max(1, min(limit, 1000)))}


def _metrics(console, home, query, method, segs, body):
    """Aggregated operational metrics from local session logs and cost ledgers."""
    if method != "GET":
        return 405, {"error": "method not allowed"}
    from .metrics import collect_metrics

    try:
        limit = int(_first(query, "limit", 500) or 500)
    except (TypeError, ValueError):
        limit = 500
    return 200, collect_metrics(home, limit_sessions=max(1, min(limit, 5000)))


def _costs(console, home, query, method, segs, body):
    """Cost ledger and budget status (per-session + daily totals)."""
    if method != "GET":
        return 405, {"error": "method not allowed"}
    from .costs import CostLedger

    ledger = CostLedger(home)
    sid = str(_first(query, "session_id", "") or "").strip()
    cfg = effective_config(console, home)
    if sid:
        return 200, {"session_id": sid, "session": ledger.get(sid),
                     "daily_usd": ledger.daily_total(),
                     "budget": ledger.budget_status(sid, cfg)}
    return 200, {"daily_usd": ledger.daily_total(),
                 "sessions": ledger.list_sessions(limit=100),
                 "pricing_configured": bool(cfg.get("model_pricing"))}


def _trusted_projects(console, home, query, method, segs, body):
    from . import trust
    if method == "GET":
        return 200, {"projects": trust.load_trusted(home)}
    if method == "POST":
        path_value = str(body.get("path") or console.cwd).strip()
        if not path_value:
            return 400, {"error": "path is required"}
        projects = trust.trust_project(home, path_value)
        return 200, {"projects": projects, "trusted": str(pathlib.Path(path_value).expanduser().resolve())}
    if method == "DELETE":
        path_value = str(_first(query, "path", "") or body.get("path") or "").strip()
        if not path_value:
            return 400, {"error": "path is required"}
        return 200, {"projects": trust.revoke_project(home, path_value)}
    return 405, {"error": "method not allowed"}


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


def _workspace_panel(console, home, query, method, segs, body):
    """Right panel: workspace files, file preview, git changes and diff."""
    if method != "GET":
        return 405, {"error": "method not allowed"}
    action = segs[1] if len(segs) > 1 else ""
    root = _workspace_root(console, home)
    if action == "files":
        rel = str(_first(query, "path", "") or "")
        target = _workspace_relative(root, rel)
        if not target.is_dir():
            raise ValueError("not a directory")
        entries: list[dict] = []
        try:
            children = sorted(target.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower()))
        except OSError as exc:
            raise ValueError(f"cannot read directory: {exc}")
        for child in children:
            name = child.name
            if name.startswith(".") or name in _LIBRARY_SKIP_DIRS or name.startswith(".git"):
                continue
            try:
                is_dir = child.is_dir()
                size = 0 if is_dir else child.stat().st_size
            except OSError:
                continue
            try:
                rel_path = str(child.relative_to(root))
            except ValueError:
                rel_path = name
            entries.append({
                "name": name, "path": rel_path, "is_dir": is_dir, "size": size,
                "ext": "" if is_dir else child.suffix.lower().lstrip("."),
            })
            if len(entries) >= _WORKSPACE_MAX_ENTRIES:
                break
        parent = ""
        if target != root:
            parent = str(target.parent.relative_to(root))
            if parent == ".":
                parent = ""
        return 200, {"root": str(root), "path": "" if target == root else rel,
                     "parent": parent, "entries": entries, "truncated": len(entries) >= _WORKSPACE_MAX_ENTRIES}
    if action == "file":
        rel = str(_first(query, "path", "") or "")
        if not rel:
            raise ValueError("path is required")
        target = _workspace_relative(root, rel)
        if not target.is_file():
            raise KeyError(f"unknown file: {rel}")
        stat = target.stat()
        ext = target.suffix.lower().lstrip(".")
        base = {"path": str(target.relative_to(root)), "name": target.name, "size": stat.st_size,
                "ext": ext, "modified": _iso_mtime(target),
                "truncated": False, "content": ""}
        if ext in _IMAGE_EXTS:
            if stat.st_size > _WORKSPACE_MAX_IMAGE:
                return 200, {**base, "kind": "image", "too_large": True}
            try:
                raw = target.read_bytes()
            except OSError as exc:
                raise ValueError(f"cannot read file: {exc}")
            fmt = "png" if ext == "png" else ("jpg" if ext in ("jpg", "jpeg") else ext)
            return 200, {**base, "kind": "image", "mime": f"image/{fmt if fmt != 'jpg' else 'jpeg'}",
                         "base64": base64.b64encode(raw).decode("ascii")}
        try:
            raw = target.read_bytes()
        except OSError as exc:
            raise ValueError(f"cannot read file: {exc}")
        truncated = len(raw) > _WORKSPACE_MAX_PREVIEW
        sample = raw[:_WORKSPACE_MAX_PREVIEW]
        try:
            text = sample.decode("utf-8")
            kind = "text"
        except UnicodeDecodeError:
            kind = "binary"
            text = ""
        if ext in ("md", "markdown"):
            kind = "markdown"
        elif ext in _WORKSPACE_TEXT_EXTS and kind == "binary":
            text = sample.decode("utf-8", errors="replace")
            kind = "text"
        return 200, {**base, "kind": kind, "content": text, "truncated": truncated}
    if action == "changes":
        def git(*args: str) -> tuple[int, str]:
            try:
                proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                                      text=True, timeout=8, errors="replace")
                return proc.returncode, proc.stdout
            except (OSError, subprocess.SubprocessError):
                return 1, ""
        rc, _ = git("rev-parse", "--is-inside-work-tree")
        if rc != 0:
            return 200, {"git": False, "root": str(root), "files": []}
        rc_root, top = git("rev-parse", "--show-toplevel")
        files: list[dict] = []
        rc, out = git("status", "--porcelain=v1", "-uall")
        stats: dict[str, dict] = {}
        for args in (("diff", "--numstat"), ("diff", "--cached", "--numstat")):
            _, num = git(*args)
            for line in num.splitlines():
                parts = line.split("\t")
                if len(parts) < 3:
                    continue
                raw_path = parts[2]
                entry = stats.setdefault(raw_path, {"additions": 0, "deletions": 0})
                if parts[0].isdigit():
                    entry["additions"] += int(parts[0])
                if parts[1].isdigit():
                    entry["deletions"] += int(parts[1])
        if rc == 0:
            for line in out.splitlines():
                if len(line) < 4:
                    continue
                index_status = line[0]
                work_status = line[1]
                raw_path = line[3:]
                if " -> " in raw_path:
                    raw_path = raw_path.split(" -> ", 1)[1]
                if raw_path.startswith('"') and raw_path.endswith('"'):
                    raw_path = raw_path[1:-1]
                code = (index_status + work_status).replace(" ", "")
                stat = stats.get(raw_path, {"additions": 0, "deletions": 0})
                files.append({
                    "path": raw_path, "status": code or "?",
                    "index_status": index_status.strip() or " ",
                    "worktree_status": work_status.strip() or " ",
                    "staged": index_status not in (" ", "?"),
                    "unstaged": work_status not in (" ", "?"),
                    "untracked": index_status == "?" and work_status == "?",
                    "additions": stat["additions"], "deletions": stat["deletions"],
                })
        return 200, {"git": True, "root": top.strip() or str(root), "files": files}
    if action == "diff":
        rel = str(_first(query, "path", "") or "")
        if not rel:
            raise ValueError("path is required")
        target = _workspace_relative(root, rel)
        if not target.exists():
            raise KeyError(f"unknown file: {rel}")
        rel_git = str(target.relative_to(root))
        def git_diff(*args: str) -> str:
            try:
                proc = subprocess.run(["git", *args], cwd=str(root), capture_output=True,
                                      text=True, timeout=8, errors="replace")
                return proc.stdout
            except (OSError, subprocess.SubprocessError):
                return ""
        chunks = []
        work = git_diff("diff", "--no-color", "--", rel_git)
        if work:
            chunks.append(work)
        staged = git_diff("diff", "--cached", "--no-color", "--", rel_git)
        if staged:
            chunks.append(staged)
        if not chunks and target.is_file():
            # Untracked file: show its content with a synthetic new-file header.
            try:
                text = target.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = ""
            header = f"diff --git a/{rel_git} b/{rel_git}\nnew file\n--- /dev/null\n+++ b/{rel_git}\n"
            body = "\n".join("+" + line for line in text.splitlines())
            chunks.append(header + body)
        diff = "\n".join(chunks)
        truncated = len(diff) > _WORKSPACE_MAX_PREVIEW
        return 200, {"path": rel_git, "diff": diff[:_WORKSPACE_MAX_PREVIEW], "truncated": truncated}
    return 404, {"error": "not found"}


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


def _library(console, home, query, method, segs, body):
    """Workspace artifact library (images/files) plus links found in session logs."""
    if method != "GET":
        return 405, {"error": "method not allowed"}
    base_path = pathlib.Path(console.cwd)
    base = base_path.resolve()
    action = segs[1] if len(segs) > 1 else ""
    if action == "preview":
        rel = str(_first(query, "path", "") or "")
        if not rel:
            return 400, {"error": "path is required"}
        try:
            target = _workspace_relative(base, rel)
        except ValueError as exc:
            return 400, {"error": str(exc)}
        if not target.is_file():
            raise KeyError(f"unknown file: {rel}")
        stat = target.stat()
        ext = target.suffix.lower().lstrip(".")
        payload = {"path": str(target.relative_to(base)), "name": target.name,
                   "size": stat.st_size, "ext": ext, "modified": _iso_mtime(target),
                   "truncated": False, "content": "", "kind": "text"}
        if ext in _IMAGE_EXTS:
            if stat.st_size > _WORKSPACE_MAX_IMAGE:
                return 200, {**payload, "kind": "image", "too_large": True}
            try:
                raw = target.read_bytes()
            except OSError as exc:
                raise ValueError(f"cannot read file: {exc}")
            fmt = "png" if ext == "png" else ("jpeg" if ext in ("jpg", "jpeg") else ext)
            return 200, {**payload, "kind": "image", "mime": f"image/{fmt}",
                         "base64": base64.b64encode(raw).decode("ascii")}
        try:
            raw = target.read_bytes()
        except OSError as exc:
            raise ValueError(f"cannot read file: {exc}")
        truncated = len(raw) > _WORKSPACE_MAX_PREVIEW
        sample = raw[:_WORKSPACE_MAX_PREVIEW]
        try:
            text = sample.decode("utf-8")
            kind = "text"
        except UnicodeDecodeError:
            kind = "binary"
            text = ""
        if ext in ("md", "markdown"):
            kind = "markdown"
        elif ext in _WORKSPACE_TEXT_EXTS and kind == "binary":
            text = sample.decode("utf-8", errors="replace")
            kind = "text"
        return 200, {**payload, "kind": kind, "content": text, "truncated": truncated}
    root = base_path
    requested = _first(query, "path")
    if requested:
        try:
            root = _workspace_relative(base, str(requested))
        except ValueError as exc:
            return 400, {"error": str(exc)}
        if not root.is_dir():
            return 400, {"error": "not a directory"}
    images: list[dict] = []
    files: list[dict] = []
    budget = 2000
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _LIBRARY_SKIP_DIRS and not d.startswith(".git"))
        rel_dir = os.path.relpath(dirpath, root)
        depth = 0 if rel_dir == "." else rel_dir.count(os.sep) + 1
        if depth > 4:
            dirnames[:] = []
            continue
        for name in sorted(filenames):
            if name.startswith("."):
                continue
            full = pathlib.Path(dirpath) / name
            try:
                size = full.stat().st_size
            except OSError:
                continue
            try:
                rel = str(full.relative_to(root))
            except ValueError:
                rel = name
            ext = full.suffix.lower().lstrip(".")
            kind = "image" if ext in _IMAGE_EXTS else "file"
            item = {
                "id": rel, "kind": kind, "label": name, "value": rel, "path": str(full),
                "dir": "" if rel_dir == "." else rel_dir, "size": size,
                "modified": _iso_mtime(full), "ext": ext,
            }
            files.append(item)
            if kind == "image":
                images.append(item)
            budget -= 1
            if budget <= 0:
                break
        if budget <= 0:
            break
    images.sort(key=lambda item: item.get("modified") or "", reverse=True)
    files.sort(key=lambda item: item.get("modified") or "", reverse=True)

    links: list[dict] = []
    seen: set[str] = set()
    titles: dict[str, str] = {}
    try:
        for row in ConversationIndex(home).list(include_archived=True):
            titles[str(row.get("id") or "")] = str(row.get("title") or "")
    except Exception:
        titles = {}
    sessions_dir = home / "sessions"
    url_re = re.compile(r"https?://[^\s\"'<>)\]}]+")
    if sessions_dir.is_dir():
        logs = sorted(sessions_dir.glob("*.jsonl"), key=lambda item: item.stat().st_mtime, reverse=True)[:30]
        for log in logs:
            try:
                raw = log.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for match in url_re.findall(raw):
                url = match.rstrip(".,;:)")
                if not url or url in seen:
                    continue
                seen.add(url)
                links.append({
                    "id": url, "kind": "link", "label": url, "value": url,
                    "path": None, "dir": "", "size": 0,
                    "modified": _iso_mtime(log), "ext": "",
                    "sessionTitle": titles.get(log.stem, ""),
                })
                if len(links) >= 120:
                    break
            if len(links) >= 120:
                break
    q = str(_first(query, "q", "") or "").strip()

    def meta_text(item: dict) -> str:
        return " ".join([
            str(item.get("label") or ""), str(item.get("value") or ""),
            str(item.get("dir") or ""), str(item.get("sessionTitle") or ""),
            str(item.get("path") or ""),
        ])

    def read_snippet_text(item: dict) -> str:
        if item.get("kind") == "link":
            return ""
        path_raw = item.get("path")
        if not path_raw:
            return ""
        path_obj = pathlib.Path(str(path_raw))
        try:
            if path_obj.is_symlink() or not path_obj.is_file():
                return ""
            if path_obj.stat().st_size > 512 * 1024:
                return ""
            raw = path_obj.read_bytes()
        except OSError:
            return ""
        if b"\x00" in raw[:4096]:
            return ""
        return raw.decode("utf-8", errors="ignore")

    if q:
        def match(item: dict) -> bool:
            score, _match_term, _snippet = _semantic_score(q, meta_text(item), read_snippet_text(item))
            return score > 0

        def scored(item: dict) -> tuple[bool, dict]:
            if not match(item):
                return False, item
            score, match_term, snippet = _semantic_score(q, meta_text(item), read_snippet_text(item))
            enriched = dict(item)
            enriched["score"] = score
            enriched["match"] = match_term or q
            if snippet:
                enriched["snippet"] = snippet
            return True, enriched

        def rank(items: list[dict]) -> list[dict]:
            kept = []
            for item in items:
                ok, enriched = scored(item)
                if ok:
                    kept.append(enriched)
            kept.sort(key=lambda item: (-float(item.get("score") or 0), item.get("modified") or ""), reverse=False)
            return kept

        images = rank(images)
        files = rank(files)
        links = rank(links)
    return 200, {"root": str(root), "images": images[:400], "files": files[:800], "links": links,
                 "query": q, "semantic": bool(q),
                 "total": len(images) + len(files) + len(links)}


def _inbox(console, home, query, method, segs, body):
    """Cron run results delivered to the inbox (Fish equivalent of Hermes Inbox)."""
    if method != "GET":
        return 405, {"error": "method not allowed"}
    items: list[dict] = []
    for job in CronStore(home).jobs():
        last_run = job.get("last_run_at") or ""
        status = job.get("last_status") or ""
        if not last_run and not status:
            continue
        normalized = status or job.get("state") or "scheduled"
        items.append({
            "id": str(job.get("id") or ""),
            "title": job.get("name") or job.get("id") or "",
            "status": normalized,
            "state": job.get("state") or "",
            "schedule": job.get("schedule_display") or "",
            "last_run_at": last_run,
            "last_error": job.get("last_error") or "",
            "unread": normalized == "error",
        })
    items.sort(key=lambda item: item.get("last_run_at") or "", reverse=True)
    return 200, {"items": items, "unread": sum(1 for item in items if item.get("unread"))}


def _doctor(console, home, query):
    cfg = effective_config(console, home)
    return {
        "fish_harness": __version__, "python": sys.version.split()[0], "platform": sys.platform,
        "sandbox": sandbox_available(), "home": str(home), "cwd": str(console.cwd),
        "model": cfg.get("model"), "provider": cfg.get("provider"),
        "permission_mode": cfg.get("permission_mode"), "approval_policy": cfg.get("approval_policy"),
    }


def _first(query: dict, key: str, default=None):
    if not query:
        return default
    values = query.get(key)
    if isinstance(values, list):
        return values[0] if values else default
    return values if values is not None else default


def dispatch(console, method: str, path: str, query: dict | None, body: dict | None,
             user: dict | None = None):
    """Route ``/api/v1`` requests; returns (status_code, json_payload)."""
    query = query or {}
    body = body if isinstance(body, dict) else {}
    parts = [unquote(segment) for segment in path.strip("/").split("/") if segment]
    if not parts:
        return 404, {"error": "not found"}
    if user is not None:
        from .auth import authorize
        # Authorize the decoded path the router actually dispatches on, so
        # percent-encoded segments (%75sers) cannot slip past the role check.
        allowed, reason = authorize(user, method, "/".join(parts))
        if not allowed:
            return 403, {"error": reason}
    home, _profile = effective_home(console)
    head = parts[0]
    segs = parts
    try:
        if head in ("overview",):
            if method != "GET":
                return 405, {"error": "method not allowed"}
            cfg = effective_config(console, home)
            routes = 0
            routes_path = home / "gateway" / "sessions.json"
            if routes_path.is_file():
                try:
                    routes = len(json.loads(routes_path.read_text()).get("routes") or {})
                except (OSError, ValueError):
                    routes = 0
            overview = {
                "version": __version__, "home": str(home), "profile": _profile,
                "cwd": str(console.cwd), "model": cfg.get("model"), "provider": cfg.get("provider"),
                "sessions": len(ConversationIndex(home).list(include_archived=True)),
                "agents": len(AgentStore(home).list()),
                "workspaces": len(WorkspaceStore(home).list()),
                "skills": len(SkillHub(home, console.cwd).library().list()),
                "plugins": len(PluginManager(home, cwd=str(console.cwd), config=cfg).discover()),
                "cron_jobs": len(CronStore(home).jobs()),
                "mcp_servers": len(cfg.get("mcp_servers") or {}),
                "gateway_routes": routes,
            }
            return 200, overview
        if head == "doctor" and method == "GET":
            return 200, _doctor(console, home, query)
        if head == "commands":
            if method != "GET":
                return 405, {"error": "method not allowed"}
            from . import commands as slash_commands
            surface = _first(query, "surface")
            if surface not in (None, "", "cli", "desktop"):
                return 400, {"error": f"unknown surface: {surface}"}
            return 200, slash_commands.payload(surface or None)
        if head == "chat" and method == "POST":
            text = str(body.get("text", ""))
            if not text:
                return 400, {"error": "text is required"}
            cfg = effective_config(console, home)
            overrides = _overrides_from_body(body, cfg)
            cfg.update(overrides)
            if "mode" in body and body.get("mode") is not None:
                cfg = _apply_composer_mode(cfg, body.get("mode"))
            workspace = body.get("workspace")
            workdir = pathlib.Path(console.cwd)
            workspace_slug = None
            if workspace:
                ws = WorkspaceStore(home).get(str(workspace))
                if ws is None:
                    raise KeyError(f"unknown workspace: {workspace}")
                workdir = pathlib.Path(ws["primary_path"])
                workspace_slug = ws["slug"]
            agent = body.get("agent") or None
            index = ConversationIndex(home)
            row = index.create(source="desktop", agent=agent, workspace_id=workspace_slug,
                               title=text[:40], cwd=str(workdir),
                               model=str(cfg.get("model", "echo")),
                               provider=str(cfg.get("provider", "echo")),
                               reasoning_effort=overrides.get("reasoning_effort"))
            reply = _run_turn(console, home, cfg, text, row["id"], agent=agent)
            index.sync()
            return 200, {"reply": reply, "session_id": row["id"]}
        handler = {"sessions": _sessions, "context": _context, "agents": _agents, "workspaces": _workspaces,
                   "cron": _cron, "skills": _skills, "plugins": _plugins, "mcp": _mcp,
                   "models": _models, "providers": _providers, "profiles": _profiles,
                   "config": _config, "gateway": _gateway, "catalog": _catalog,
                   "connections": _connections, "import": _import, "library": _library,
                   "costs": _costs, "metrics": _metrics, "trusted": _trusted_projects,
                   "users": _users, "audit": _audit,
                   "inbox": _inbox, "workspace": _workspace_panel, "runs": _runs,
                   "terminals": _terminals, "worktrees": wave3._worktrees,
                   "reviews": wave3._reviews, "connectors": wave3._connectors,
                   "creator": wave3._creator, "cua": wave4.cua, "voice": wave4.voice,
                   "remote": wave4.remote, "trusted-projects": _trusted_projects}.get(head)
        if handler is None:
            return 404, {"error": "not found"}
        result = handler(console, home, query, method, segs, body)
        if result is None:
            return 404, {"error": "not found"}
        return result
    except KeyError as exc:
        return 404, {"error": str(exc).strip("'\"")}
    except SessionBusyError as exc:
        return 409, {"error": str(exc)}
    except FileExistsError as exc:
        return 409, {"error": str(exc)}
    except ValueError as exc:
        return 400, {"error": str(exc)}
    except Exception as exc:  # pragma: no cover - defensive
        return 500, {"error": f"{type(exc).__name__}: {exc}"}
