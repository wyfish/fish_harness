"""Desktop backend API v1: routing entrypoint for the console/Electron backend.

Helpers live in ``desktop_api_helpers``; resource handlers live in ``desktop_api_routes``;
this module keeps dispatch, workspaces/cron handlers and the SSE run stream.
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

from .desktop_api_helpers import ( effective_home, effective_config, _bool, _apply_composer_mode,
    _expand_references, _run_turn, _validate_provider_choice, _validate_reasoning, _apply_session_overrides,
    _overrides_from_body, _event_to_dict, _build_trajectory, _enrich_provider, _is_secret_key,
    _redact_config, _merge_masked, _nested_current, _iso_mtime, _workspace_root, _workspace_relative,
    _semantic_terms, _term_in_text, _semantic_score, _first, _TURN_JOBS, _TERMINALS, _PUT_AGENT_FIELDS,
    COMPOSER_MODES, REASONING_EFFORTS, _SECRET_KEYS, _SESSION_COLORS, _IMAGE_EXTS, _LIBRARY_SKIP_DIRS,
    _WORKSPACE_TEXT_EXTS, _WORKSPACE_MAX_ENTRIES, _WORKSPACE_MAX_PREVIEW, _WORKSPACE_MAX_IMAGE,
    _SEMANTIC_SYNONYMS)

from .desktop_api_routes import ( _sessions, _context, _agents, _skills, _plugins, _mcp, _models,
    _providers, _catalog, _import, _profiles, _config, _connections, _gateway, _terminals, _runs, _users,
    _audit, _metrics, _costs, _trusted_projects, _workspace_panel, _library, _inbox, _doctor)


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
