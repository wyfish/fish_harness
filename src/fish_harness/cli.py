"""fish command line interface: run, exec, repl, app-server, sessions, skills, doctor, init."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import sys

from . import __version__
from . import models, profiles, settings
from .agent import FishAgent, FishRuntime
from .app_server import AppServer
from .config import fish_home, load_config
from .providers import make_provider
from .sandbox import sandbox_available
from .types import Compact, Interrupt, Steer, UserInput


def _resolve(args):
    env = dict(os.environ)
    cwd = str(pathlib.Path(getattr(args, "cwd", None) or os.getcwd()).resolve())
    base_home = pathlib.Path(getattr(args, "home", None) or fish_home(env))
    home, _profile_name = profiles.resolve_home(base_home, getattr(args, "profile", None), env)
    config = load_config(cwd, home=home, env=env)
    if getattr(args, "provider", None):
        config["provider"] = args.provider
    if getattr(args, "model", None):
        config["model"] = args.model
    if getattr(args, "permission_mode", None):
        config["permission_mode"] = args.permission_mode
    return config, cwd, home


def cmd_run(args) -> int:
    config, cwd, home = _resolve(args)
    explicit = getattr(args, "provider", None) or getattr(args, "model", None)
    provider = make_provider(config) if explicit else None
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider,
                             agent=getattr(args, "agent", None))
    try:
        answer = agent.run(args.text)
    finally:
        agent.close()
    print(answer)
    if getattr(args, "json", False):
        for event in agent.events:
            print(json.dumps(event.to_dict(), ensure_ascii=False))
    return 0


def cmd_exec(args) -> int:
    config, cwd, home = _resolve(args)
    explicit = getattr(args, "provider", None) or getattr(args, "model", None)
    provider = make_provider(config) if explicit else None
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider,
                             agent=getattr(args, "agent", None))
    try:
        agent.run(args.text)
    finally:
        agent.close()
    for event in agent.events:
        print(json.dumps(event.to_dict(), ensure_ascii=False))
    return 0


def make_approval_handler(input_fn=None):
    """Ask the interactive user before an ``ask``-level action; default is deny."""
    reader = input_fn or input

    def _handler(request):
        print(f"\n[approval required] {request.tool} {request.args}\n  reason: {request.reason}")
        try:
            answer = reader("Allow? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            return False
        return str(answer).strip().lower() in ("y", "yes")

    return _handler


def _apply_model(agent, model: str) -> None:
    """Push a mid-session model into the live engine copy and prompt variables."""
    engine = getattr(agent.thread, "engine", None)
    if engine is None:
        return
    engine_config = getattr(engine, "config", None)
    if isinstance(engine_config, dict):
        engine_config["model"] = model
    variables = getattr(engine, "variables", None)
    if isinstance(variables, dict):
        variables["model"] = model


def _apply_reasoning_effort(agent, value: str) -> None:
    """Push a mid-session reasoning level into the live provider(s) and engine."""
    engine = getattr(agent.thread, "engine", None)
    engine_config = getattr(engine, "config", None)
    if isinstance(engine_config, dict):
        engine_config["reasoning_effort"] = value
    provider = getattr(engine, "provider", None)
    targets = [provider, *(getattr(provider, "providers", None) or [])]
    for item in targets:
        if item is not None and hasattr(item, "reasoning_effort"):
            item.reasoning_effort = value


def _repl_session_id(agent) -> str:
    return str(getattr(agent.thread, "session_id", "") or agent.runtime.session_id or "")


def _run_repl_command(agent, command, arg: str, home, config):
    """Run one slash command in the REPL; returns ``(agent, should_exit)``."""
    from . import commands as slash
    from .conversations import ConversationIndex

    name = command.name
    if name == "/quit":
        return agent, True
    if name == "/help":
        print(slash.help_text("cli"))
        return agent, False
    if name == "/new":
        agent.thread.stop(timeout=3)
        agent.thread = agent.runtime.create_thread()
        agent.thread.start()
        print(f"new session {agent.thread.session_id}")
        return agent, False
    if name == "/compact":
        agent.thread.submit(Compact(instructions=arg, force=True))
        idle = agent.thread.wait_idle(timeout=30)
        events = agent.thread.drain_events()
        agent.events.extend(events)
        data = next((e.data for e in reversed(events) if e.type == "compaction"), {}) or {}
        if data:
            print(f"compacted {data.get('tokens_before')} -> {data.get('tokens_after')} tokens")
        elif not idle:
            print("compaction still running (waited 30s)")
        else:
            failure = next((e.data for e in reversed(events)
                            if e.type in ("compaction_blocked", "compaction_failed", "compaction_skipped")), {}) or {}
            print(f"compaction not run: {failure.get('reason') or 'no_compaction_event'}")
        return agent, False
    sid = _repl_session_id(agent)
    if name == "/title":
        index = ConversationIndex(home)
        row = index.get(sid) if sid else None
        if not arg:
            print(f"title: {(row or {}).get('title') or ''}")
            return agent, False
        if row is None or not index.rename(sid, arg):
            print("no session to rename")
            return agent, False
        print(f"title -> {arg}")
        return agent, False
    if name == "/fork":
        index = ConversationIndex(home)
        if not sid or index.get(sid) is None:
            print("no session to fork")
            return agent, False
        child = index.fork(sid)
        child_id = str(child["id"])
        session = agent.runtime.sessions.open(child_id)
        agent.thread.stop(timeout=3)
        agent.thread = agent.runtime.create_thread(session=session)
        agent.thread.start()
        print(f"forked session {child_id}")
        return agent, False
    if name == "/skills":
        needle = arg.lower()
        rows = [entry for entry in agent.runtime.skills.list()
                if not needle or needle in f"{entry['name']} {entry.get('description', '')}".lower()]
        if not rows:
            print("no skills")
        for entry in rows:
            print(f"{entry['name']}: {entry.get('description', '')}")
        return agent, False
    if name == "/model":
        if not arg:
            print(f"model: {config.get('model')} (provider: {config.get('provider')})")
            return agent, False
        config["model"] = arg
        _apply_model(agent, arg)
        print(f"model -> {arg}")
        return agent, False
    if name == "/reasoning":
        if not arg:
            print(f"reasoning: {config.get('reasoning_effort') or 'default'}")
            return agent, False
        level = arg.lower()
        if level not in slash.REASONING_LEVELS:
            print(f"invalid reasoning level: {arg} (expected: {', '.join(slash.REASONING_LEVELS)})")
            return agent, False
        value = "" if level == "default" else level
        config["reasoning_effort"] = value
        _apply_reasoning_effort(agent, value)
        print(f"reasoning -> {level}")
        return agent, False
    if name == "/status":
        row = ConversationIndex(home).get(sid) if sid else None
        print(f"session: {sid or '—'}")
        print(f"title: {(row or {}).get('title') or '—'}")
        print(f"model: {config.get('model')}  provider: {config.get('provider')}")
        print(f"reasoning: {config.get('reasoning_effort') or 'default'}")
        print(f"agent: {getattr(agent.runtime, 'agent_name', None) or '—'}  cwd: {agent.runtime.cwd}")
        print(f"messages: {(row or {}).get('message_count', 0)}")
        return agent, False
    if name == "/usage":
        report = agent.runtime.context_report(sid or None)
        print(f"context: {report.get('total_tokens')} / {report.get('context_window')} tokens "
              f"(ratio {report.get('ratio')})")
        print(f"history: {report.get('history_messages')} msgs / {report.get('history_tokens')} tokens")
        usage = report.get("usage") or {}
        if usage.get("total_tokens") is not None:
            print(f"provider usage: {usage.get('total_tokens')} tokens")
        last = report.get("last_compaction")
        if last:
            print(f"last compaction: {last.get('tokens_before')} -> {last.get('tokens_after')}")
        return agent, False
    if name == "/export":
        index = ConversationIndex(home)
        payload = index.export_markdown(sid) if sid else None
        if payload is None:
            print("no session to export")
            return agent, False
        target = pathlib.Path(agent.runtime.cwd) / payload["filename"]
        target.write_text(payload["markdown"], encoding="utf-8")
        print(f"exported {target}")
        return agent, False
    return agent, False


def _repl_approval_handler(state, lock, approval_event):
    """Approval handler wired to the REPL stdin dispatcher."""
    def _handler(request):
        print(f"\n[approval required] {request.tool} {request.args}\n  reason: {request.reason}")
        print("Allow? [y/N] ", end="", flush=True)
        with lock:
            state["approval_pending"] = True
            state["approval_answer"] = None
            approval_event.clear()
        approval_event.wait()
        with lock:
            state["approval_pending"] = False
            answer = state.get("approval_answer")
        if state.get("interrupted") and answer is None:
            return False
        return str(answer).strip().lower() in ("y", "yes")
    return _handler


def _repl_turn(agent, text, state, lock, steer_queue, approval_event):
    """Run one turn with streaming output, live steering and Ctrl-C interrupt."""
    import queue as _queue
    import time as _time

    with lock:
        state["active"] = True
        state["interrupted"] = False
    agent.thread.submit(UserInput(text))
    streamed = False
    printed_final = False
    final_text = ""
    interrupted_at = 0.0

    def handle_event(event):
        nonlocal streamed, printed_final, final_text
        etype = event.type
        data = event.data if isinstance(event.data, dict) else {}
        if etype == "assistant_delta":
            chunk = str(data.get("text") or "")
            if chunk:
                sys.stdout.write(chunk)
                sys.stdout.flush()
                streamed = True
        elif etype == "tool_result":
            if streamed:
                sys.stdout.write("\n")
                streamed = False
            mark = "error" if data.get("is_error") else "ok"
            name = str(data.get("name") or "tool")
            print(f"[tool:{name} {mark}]", flush=True)
        elif etype == "error":
            if streamed:
                sys.stdout.write("\n")
                streamed = False
            print(f"[error] {data.get('message')}", file=sys.stderr, flush=True)
        elif etype == "assistant_message":
            final_text = str(data.get("text") or "")
        elif etype == "turn_aborted":
            reason = str(data.get("reason") or "aborted")
            if streamed:
                sys.stdout.write("\n")
                streamed = False
            print(f"[turn aborted: {reason}]", file=sys.stderr, flush=True)
            return True
        elif etype == "turn_completed":
            was_streamed = streamed
            if streamed:
                sys.stdout.write("\n")
                streamed = False
            if not was_streamed and final_text and not printed_final:
                print(final_text, flush=True)
                printed_final = True
            return True
        return False

    try:
        while True:
            while True:
                try:
                    steer = steer_queue.get_nowait()
                except _queue.Empty:
                    break
                steer = str(steer or "").strip()
                if not steer:
                    continue
                lowered = steer.lower()
                if lowered in ("/cancel", "/interrupt", "/stop"):
                    print("[interrupt requested]", flush=True)
                    agent.thread.submit(Interrupt())
                else:
                    agent.thread.submit(Steer(text=steer))
                    print("[steer queued]", flush=True)
            event = agent.thread.next_event(timeout=0.05)
            if event is not None and handle_event(event):
                break
            if interrupted_at and _time.monotonic() - interrupted_at > 10.0:
                print("[interrupt timeout; turn still stopping]", file=sys.stderr, flush=True)
                break
    except KeyboardInterrupt:
        interrupted_at = _time.monotonic()
        print("\n[interrupting…]", flush=True)
        with lock:
            state["interrupted"] = True
            state["approval_pending"] = False
            if state.get("approval_answer") is None:
                state["approval_answer"] = False
            approval_event.set()
        agent.thread.submit(Interrupt())
        # Drain until the turn emits its terminal event.
        while True:
            event = agent.thread.next_event(timeout=0.1)
            if event is not None and handle_event(event):
                break
            if _time.monotonic() - interrupted_at > 10.0:
                print("[interrupt timeout; turn still stopping]", file=sys.stderr, flush=True)
                break
    finally:
        with lock:
            state["active"] = False
            state["interrupted"] = False
        agent.events.extend(agent.thread.drain_events())


def cmd_repl(args) -> int:
    import queue as _queue
    import threading

    from . import commands as slash

    config, cwd, home = _resolve(args)
    config = dict(config)
    config["stream_responses"] = True
    explicit = getattr(args, "provider", None) or getattr(args, "model", None)
    provider = make_provider(config) if explicit else None
    state: dict[str, object] = {"active": False, "approval_pending": False,
                                "approval_answer": None, "interrupted": False}
    lock = threading.Lock()
    approval_event = threading.Event()
    commands_queue: "_queue.Queue" = _queue.Queue()
    steer_queue: "_queue.Queue" = _queue.Queue()
    approval_handler = _repl_approval_handler(state, lock, approval_event)
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider,
                             approval_handler=approval_handler,
                             agent=getattr(args, "agent", None))

    def _reader():
        while True:
            try:
                line = sys.stdin.readline()
            except Exception:
                line = ""
            if line == "":
                with lock:
                    if state.get("approval_pending"):
                        state["approval_answer"] = False
                        state["approval_pending"] = False
                        approval_event.set()
                commands_queue.put(("eof", ""))
                return
            text = line.strip()
            with lock:
                if state.get("approval_pending"):
                    state["approval_answer"] = text
                    state["approval_pending"] = False
                    approval_event.set()
                    continue
                if state.get("active"):
                    steer_queue.put(text)
                    continue
            commands_queue.put(("line", text))

    reader = threading.Thread(target=_reader, name="fish-repl-input", daemon=True)
    reader.start()
    print(f"fish_harness {__version__} — /help for commands, /quit to exit")
    sys.stdout.write("fish> ")
    sys.stdout.flush()
    try:
        while True:
            try:
                kind, line = commands_queue.get()
            except KeyboardInterrupt:
                print()
                break
            if kind == "eof":
                break
            if not line:
                sys.stdout.write("fish> ")
                sys.stdout.flush()
                continue
            command, arg = slash.parse(line, surface="cli")
            if command is not None:
                agent, should_exit = _run_repl_command(agent, command, arg, home, config)
                if should_exit:
                    break
                sys.stdout.write("fish> ")
                sys.stdout.flush()
                continue
            try:
                _repl_turn(agent, line, state, lock, steer_queue, approval_event)
            except KeyboardInterrupt:
                print()
            sys.stdout.write("fish> ")
            sys.stdout.flush()
    finally:
        agent.close()
    return 0


def cmd_app_server(args) -> int:
    config, cwd, home = _resolve(args)
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    AppServer(runtime, sys.stdin, sys.stdout).serve()
    return 0


def cmd_sessions(args) -> int:
    from .conversations import ConversationIndex
    config, cwd, home = _resolve(args)
    index = ConversationIndex(home)
    action = args.action or "list"
    as_json = bool(getattr(args, "json", False))
    if action == "list":
        rows = index.list(include_archived=bool(getattr(args, "all", False)),
                          agent=getattr(args, "agent_filter", None),
                          workspace_id=getattr(args, "workspace_filter", None))
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(row["id"])
        return 0
    if action == "new":
        row = index.create(source="cli", agent=getattr(args, "agent", None),
                           workspace_id=getattr(args, "workspace", None),
                           title=getattr(args, "title", None), cwd=cwd,
                           model=str(config.get("model", "mock-model")),
                           provider=str(config.get("provider", "mock")))
        print(json.dumps(row, ensure_ascii=False) if as_json else row["id"])
        return 0
    if action == "show":
        log = index.sessions.open(args.session_id)
        for event in log.events:
            print(json.dumps(event.to_dict(), ensure_ascii=False))
        return 0
    if action == "fork":
        row = index.fork(args.session_id)
        print(json.dumps(row, ensure_ascii=False) if as_json else row["id"])
        return 0
    if action == "rename":
        if not getattr(args, "value", None):
            print("new title required", file=sys.stderr)
            return 2
        if not index.rename(args.session_id, args.value):
            print(f"unknown session: {args.session_id}", file=sys.stderr)
            return 1
        return 0
    if action in ("pin", "unpin"):
        if not index.pin(args.session_id, action == "pin"):
            print(f"unknown session: {args.session_id}", file=sys.stderr)
            return 1
        return 0
    if action in ("archive", "unarchive"):
        if not index.archive(args.session_id, action == "archive"):
            print(f"unknown session: {args.session_id}", file=sys.stderr)
            return 1
        return 0
    if action == "delete":
        if not index.delete(args.session_id):
            print(f"unknown session: {args.session_id}", file=sys.stderr)
            return 1
        return 0
    if action == "search":
        query = getattr(args, "value", None) or args.session_id or ""
        hits = index.search(query)
        if as_json:
            print(json.dumps(hits, ensure_ascii=False))
        else:
            for hit in hits:
                print(f"{hit['session_id']} #{hit['seq']} [{hit['role']}] {hit['snippet']}")
        return 0
    if action == "stats":
        print(json.dumps(index.stats(), ensure_ascii=False))
        return 0
    raise SystemExit(f"unknown sessions action: {args.action}")


def cmd_mcp(args) -> int:
    from .mcp import McpManager
    config, cwd, home = _resolve(args)
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    name = getattr(args, "name", None)
    data = settings.load_home_config(home)
    servers = data.setdefault("mcp_servers", {})
    if action == "list":
        manager = McpManager({"mcp_servers": servers}, cwd=cwd)
        payload = {"servers": manager.list_servers(), "configured": sorted(servers)}
        if as_json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for row in payload["servers"]:
                print(f"{row['name']} {'enabled' if row['enabled'] else 'disabled'} {row['transport']}")
        return 0
    if action == "add":
        if not name:
            print("server name required", file=sys.stderr)
            return 2
        entry: dict = {}
        if getattr(args, "command", None):
            entry["command"] = args.command
            entry["args"] = list(getattr(args, "mcp_args", None) or [])
        elif getattr(args, "url", None):
            entry["url"] = args.url
        else:
            print("--command or --url is required", file=sys.stderr)
            return 2
        if getattr(args, "env", None):
            env = {}
            for item in args.env:
                if "=" in item:
                    key, _, value = item.partition("=")
                    env[key] = value
            if env:
                entry["env"] = env
        if getattr(args, "trust", None):
            entry["trust"] = args.trust
        if getattr(args, "timeout", None):
            entry["timeout"] = args.timeout
        entry["enabled"] = True
        servers[name] = entry
        settings.save_home_config(home, data)
        print(name)
        return 0
    if action in ("enable", "disable"):
        if name not in servers:
            print(f"unknown mcp server: {name}", file=sys.stderr)
            return 1
        servers[name]["enabled"] = action == "enable"
        settings.save_home_config(home, data)
        return 0
    if action == "rm":
        if name not in servers:
            print(f"unknown mcp server: {name}", file=sys.stderr)
            return 1
        servers.pop(name)
        settings.save_home_config(home, data)
        return 0
    if action == "test":
        manager = McpManager({"mcp_servers": servers}, cwd=cwd)
        result = manager.test_server(name or "")
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result["ok"] else 1
    return 2


def cmd_plugins(args) -> int:
    from .pluginsys import PluginManager, load_manifest
    config, cwd, home = _resolve(args)
    manager = PluginManager(home, cwd=cwd, config=config)
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    name = getattr(args, "name", None)
    value = getattr(args, "value", None)
    if action == "list":
        rows = []
        for plugin_name, path in manager.discover().items():
            rows.append({"name": plugin_name, "path": str(path), "enabled": manager.enabled(plugin_name)})
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(f"{row['name']} {'enabled' if row['enabled'] else 'disabled'} {row['path']}")
        return 0
    if action == "show":
        directories = manager.discover()
        if name not in directories:
            print(f"unknown plugin: {name}", file=sys.stderr)
            return 1
        try:
            manifest = load_manifest(directories[name])
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps({"manifest": manifest, "path": str(directories[name]),
                          "enabled": manager.enabled(name)}, ensure_ascii=False, indent=2))
        return 0
    if action == "enable":
        if name not in manager.discover():
            print(f"unknown plugin: {name}", file=sys.stderr)
            return 1
        manager.enable(name)
        return 0
    if action == "disable":
        if name not in manager.discover():
            print(f"unknown plugin: {name}", file=sys.stderr)
            return 1
        manager.disable(name)
        return 0
    if action == "install":
        source = value or name
        if not source:
            print("plugin source required", file=sys.stderr)
            return 2
        try:
            record = manager.install(source, name=getattr(args, "install_name", None),
                                     force=bool(getattr(args, "force", False)))
        except (ValueError, FileExistsError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(record["name"])
        return 0
    if action == "remove":
        if not manager.remove(name or ""):
            print(f"plugin not found: {name}", file=sys.stderr)
            return 1
        return 0
    if action == "loaded":
        runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=None)
        try:
            print(json.dumps(runtime.plugins.status(), ensure_ascii=False, indent=2))
        finally:
            try:
                runtime.mcp.close_all()
            except Exception:
                pass
        return 0
    return 2


def cmd_skills(args) -> int:
    from .skillhub import SkillHub
    config, cwd, home = _resolve(args)
    project_mode = bool(getattr(args, "project", False))
    hub = (SkillHub(home, cwd, skills_root=pathlib.Path(cwd) / "skills")
           if project_mode else SkillHub(home, cwd))
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    name = getattr(args, "name", None)
    value = getattr(args, "value", None)
    if action in ("verify", "index"):
        from .skill_manager import ProjectSkillManager
        manager = ProjectSkillManager(cwd, home=home)
        if action == "verify":
            report = manager.verify(hashes=bool(getattr(args, "hashes", False)),
                                    strict=bool(getattr(args, "strict", False)))
            print(json.dumps(report, ensure_ascii=False))
            return 0 if report["ok"] else 1
        print(str(manager.index()))
        return 0
    if project_mode and action == "update":
        from .skill_manager import ProjectSkillManager
        manager = ProjectSkillManager(cwd, home=home)
        if not name:
            print("skill name required", file=sys.stderr)
            return 2
        try:
            record = manager.update(name)
        except (ValueError, FileExistsError, KeyError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(record, ensure_ascii=False) if as_json else record.get("name", name))
        return 0
    if project_mode and action == "remove":
        from .skill_manager import ProjectSkillManager
        manager = ProjectSkillManager(cwd, home=home)
        if not name:
            print("skill name required", file=sys.stderr)
            return 2
        try:
            removed = manager.remove(name, force=bool(getattr(args, "force", False)))
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if removed:
            manager.index()
        print(json.dumps({"removed": removed, "name": name}, ensure_ascii=False))
        return 0 if removed else 1
    if action == "list" and project_mode:
        from .skill_manager import ProjectSkillManager
        manager = ProjectSkillManager(cwd, home=home)
        if as_json:
            print(json.dumps(manager.list(), ensure_ascii=False))
        else:
            for row in manager.list():
                print(f"{row['name']}: {row['description']}")
        return 0
    if action == "list":
        for entry in hub.library().list():
            print(f"{entry['name']}: {entry['description']}")
        return 0
    if action == "view":
        skill = hub.library().get(name)
        if skill is None:
            print(f"unknown skill: {name}", file=sys.stderr)
            return 1
        if value:
            print(hub.library().read_file(name, value))
        else:
            print(skill.body)
        return 0
    if action == "search":
        hits = hub.search(name or "")
        if as_json:
            print(json.dumps(hits, ensure_ascii=False))
        else:
            for hit in hits:
                extra = f" ({hit.get('match')})" if hit.get("match") else ""
                print(f"{hit['name']} [{hit['source']}] {hit['description']}{extra}")
        return 0
    if action == "create":
        content = getattr(args, "body", None)
        if getattr(args, "from_file", None):
            content = pathlib.Path(args.from_file).read_text(encoding="utf-8")
        if not name:
            print("skill name required", file=sys.stderr)
            return 2
        try:
            record = hub.create_skill(name, getattr(args, "description", None) or "", content or "")
        except (ValueError, FileExistsError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(record, ensure_ascii=False) if as_json else record["name"])
        return 0
    if action == "edit":
        content = getattr(args, "body", None)
        if getattr(args, "from_file", None):
            content = pathlib.Path(args.from_file).read_text(encoding="utf-8")
        if content is None:
            content = sys.stdin.read()
        try:
            record = hub.save_skill(name, getattr(args, "description", None), content)
        except (ValueError, KeyError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(record, ensure_ascii=False) if as_json else record["name"])
        return 0
    if action == "install":
        source = value or name
        if not source:
            print("skill source required", file=sys.stderr)
            return 2
        try:
            record = hub.install(source, name=getattr(args, "install_name", None),
                                 force=bool(getattr(args, "force", False)))
        except (ValueError, FileExistsError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(record, ensure_ascii=False) if as_json else record["name"])
        return 0
    if action == "update":
        try:
            records = hub.update(name)
        except (KeyError, ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(records, ensure_ascii=False) if as_json else
              "\n".join(r["name"] for r in records))
        return 0
    if action == "uninstall":
        if not name or not hub.uninstall(name):
            print(f"skill not installed: {name}", file=sys.stderr)
            return 1
        return 0
    if action == "audit":
        report = hub.audit()
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["ok"] else 1
    if action == "taps":
        sub = name or "list"
        if sub == "add":
            try:
                hub.tap_add(value or "", getattr(args, "extra", None) or "")
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            return 0
        if sub == "rm":
            return 0 if hub.tap_remove(value or name or "") else 1
        print(json.dumps(hub.tap_list(), ensure_ascii=False))
        return 0
    if action == "tap-install":
        try:
            record = hub.install_from_tap(name or "", value or "",
                                          force=bool(getattr(args, "force", False)))
        except (KeyError, ValueError, FileExistsError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(record["name"])
        return 0
    if action == "curator":
        from .learning import SkillCurator, SkillLedger
        curator = SkillCurator(home, hub.library(), SkillLedger(home))
        if name == "proposals":
            proposals = curator.proposals()
            payload = {"proposals": proposals}
        elif getattr(args, "force", False):
            result = curator.apply_transitions()
            proposals = curator.proposals()
            if proposals:
                curator.save_proposals(proposals)
            payload = {"stale": result["stale"], "archived": result["archived"],
                       "proposals": proposals}
        else:
            payload = curator.maybe_run()
        if as_json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            print(f"stale={payload.get('stale', [])} archived={payload.get('archived', [])} "
                  f"proposals={len(payload.get('proposals', []))}")
        return 0
    if action == "merge":
        from .learning import SkillLedger, merge_skills
        if not name or not value:
            print("usage: fish skills merge <primary> <secondary>", file=sys.stderr)
            return 2
        try:
            payload = merge_skills(hub.library(), SkillLedger(home), name, value)
        except (KeyError, ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(payload, ensure_ascii=False) if as_json else
              f"merged {value} into {name} (archived: {payload['archived_to']})")
        return 0
    if action in ("pin", "unpin"):
        from .learning import SkillLedger
        if not name:
            print("skill name required", file=sys.stderr)
            return 2
        entry = SkillLedger(home).pin(name, action == "pin")
        print(json.dumps(entry, ensure_ascii=False) if as_json else
              f"{name}: pinned={entry['pinned']}")
        return 0
    if action == "state":
        from .learning import SkillLedger
        data = SkillLedger(home).all()
        if as_json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            for key, entry in sorted(data.items()):
                print(f"{key}: state={entry.get('state')} views={entry.get('views')} "
                      f"created_by={entry.get('created_by')} pinned={entry.get('pinned')}")
        return 0
    return 2


def cmd_import_hermes(args) -> int:
    from .hermes_import import import_hermes

    config, cwd, home = _resolve(args)
    try:
        summary = import_hermes(getattr(args, "source", None) or None, home,
                                copy_keys=not getattr(args, "no_keys", False))
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    if getattr(args, "json", False):
        print(json.dumps(summary, ensure_ascii=False))
    else:
        print(f"imported {summary['providers_count']} providers: "
              + ", ".join(summary["providers_imported"]))
        print(f"active model: {summary['active_model'].get('model')} @ "
              f"{summary['active_model'].get('provider')}; fallbacks: {summary['fallback_count']}")
        print("keys imported: " + (", ".join(summary["keys_imported"]) or "(none)"))
        if summary["keys_existing"]:
            print("keys already present: " + ", ".join(summary["keys_existing"]))
    return 0


def cmd_catalog(args) -> int:
    from . import hermes_catalog

    query = getattr(args, "query", "") or ""
    result = hermes_catalog.search_catalog(query, provider=getattr(args, "provider", None),
                                           limit=int(getattr(args, "limit", 30) or 30))
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False))
    else:
        for provider in result["providers"]:
            print(f"{provider['id']}: {provider['name']} ({provider['models_count']} models, "
                  f"{provider['transport']}) {provider['api']}")
        for model in result["models"][:20]:
            ctx = model.get("context") or 0
            print(f"  {model['provider']}/{model['id']}  ctx={ctx}")
    return 0


def cmd_compact(args) -> int:
    from .conversations import ConversationIndex

    config, cwd, home = _resolve(args)
    explicit = getattr(args, "provider", None) or getattr(args, "model", None)
    provider = make_provider(config) if explicit else None
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=provider)
    try:
        log = runtime.sessions.open(args.session)
    except (KeyError, ValueError) as exc:
        print(f"unknown session: {args.session} ({exc})", file=sys.stderr)
        return 1
    thread = runtime.create_thread(session=log)
    thread.start()
    try:
        thread.submit(Compact(instructions=str(getattr(args, "instructions", "") or ""), force=True))
        thread.wait_idle(timeout=120)
        events = thread.drain_events()
    finally:
        thread.stop(timeout=3)
        try:
            runtime.mcp.close_all()
        except Exception:
            pass
    data = next((e.data for e in reversed(events) if e.type == "compaction"), {}) or {}
    try:
        ConversationIndex(home).sync()
    except Exception:
        pass
    payload = {"session_id": args.session, "engine": data.get("engine", "legacy"),
               "summary": data.get("summary", ""),
               "tokens_before": data.get("tokens_before"),
               "tokens_after": data.get("tokens_after"),
               "summarized_messages": data.get("summarized_messages"),
               "pruned_tool_results": data.get("pruned_tool_results"),
               "forgotten_seqs": data.get("forgotten_seqs", []),
               "instructions": str(getattr(args, "instructions", "") or "")}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"compacted {args.session}: {payload['tokens_before']} -> {payload['tokens_after']} "
              f"tokens ({payload['engine']})")
    return 0


def cmd_map(args) -> int:
    from .repomap import build_repo_map

    config, cwd, home = _resolve(args)
    tokens = int(getattr(args, "tokens", 400) or 400)
    map_text = build_repo_map(cwd, budget_tokens=tokens)
    if getattr(args, "json", False):
        print(json.dumps({"map": map_text, "chars": len(map_text), "tokens": tokens},
                         ensure_ascii=False))
    else:
        print(map_text or "(empty repository map)")
    return 0


def cmd_learn(args) -> int:
    from .learning import build_learn_prompt, learn_with_agent
    from .skills import SkillLibrary

    config, cwd, home = _resolve(args)
    library = SkillLibrary([pathlib.Path(home) / "skills",
                            pathlib.Path(cwd) / ".fish_harness" / "skills"])
    existing = [entry["name"] for entry in library.list()]
    sources = list(getattr(args, "sources", None) or [])
    prompt = build_learn_prompt(args.topic, sources=sources, existing_skills=existing)
    if getattr(args, "dry_run", False):
        print(prompt)
        return 0
    explicit = getattr(args, "provider", None) or getattr(args, "model", None)
    provider = make_provider(config) if explicit else None
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider,
                             agent=getattr(args, "agent", None))
    try:
        reply = learn_with_agent(agent, args.topic, sources=sources, existing_skills=existing)
    finally:
        agent.close()
    print(reply)
    return 0


def cmd_learning(args) -> int:
    from .learning import LearningJournal, SkillLedger
    from .memory import MemoryStore
    from .skills import SkillLibrary

    config, cwd, home = _resolve(args)
    library = SkillLibrary([pathlib.Path(home) / "skills",
                            pathlib.Path(cwd) / ".fish_harness" / "skills"])
    ledger = SkillLedger(home)
    journal = LearningJournal(home)
    action = getattr(args, "action", None) or "list"
    candidate_id = getattr(args, "id", None)
    as_json = bool(getattr(args, "json", False))

    def _emit(payload, lines):
        if as_json:
            print(json.dumps(payload, ensure_ascii=False))
        else:
            for line in lines:
                print(line)

    if action == "list":
        candidates = journal.candidates(min_repeats=int(getattr(args, "min_repeats", 2) or 2))
        _emit(candidates, [f"{c['id']} [{c['status']}] x{c['count']} {c['suggested_name']} "
                           f"({c['signature']})" for c in candidates] or ["no learning candidates"])
        return 0
    if action == "show":
        if not candidate_id:
            return 2
        matches = [c for c in journal.candidates() if c["id"] == candidate_id]
        if not matches:
            print(f"unknown candidate: {candidate_id}", file=sys.stderr)
            return 1
        candidate = matches[0]
        _emit(candidate, [json.dumps(candidate, ensure_ascii=False, indent=2)])
        return 0
    if action == "accept":
        if not candidate_id:
            return 2
        try:
            payload = journal.accept(candidate_id, library, ledger)
        except (KeyError, ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(payload, ensure_ascii=False))
        return 0
    if action == "dismiss":
        if not candidate_id:
            return 2
        ok = journal.dismiss(candidate_id)
        if not ok:
            print(f"unknown candidate: {candidate_id}", file=sys.stderr)
            return 1
        _emit({"dismissed": candidate_id}, [f"dismissed {candidate_id}"])
        return 0
    if action == "graph":
        graph = journal.graph(ledger=ledger, library=library, memory_store=MemoryStore(home))
        _emit(graph, [f"nodes={len(graph['nodes'])} edges={len(graph['edges'])}"] +
              [f"  {n['type']}: {n['label']}" for n in graph["nodes"]])
        return 0
    if action == "journal":
        events = journal.events()
        _emit(events, [f"{e['ts']} {e['session_id']} [{e['outcome']}] tools={e['tools_used']}"
                       for e in events] or ["learning journal is empty"])
        return 0
    return 2


def cmd_context(args) -> int:
    config, cwd, home = _resolve(args)
    if getattr(args, "restore_checkpoint", None):
        from .context_checkpoint import ContextCheckpointStore, restore_checkpoint
        from .session import SessionStore
        session_id = getattr(args, "session", None)
        if not session_id:
            print(json.dumps({"error": "session required for restore"}, ensure_ascii=False))
            return 2
        ckpt_root = pathlib.Path(home) / "context_checkpoints"
        try:
            result = restore_checkpoint(
                ContextCheckpointStore(ckpt_root), SessionStore(pathlib.Path(home) / "sessions"),
                str(session_id), getattr(args, "restore_checkpoint"), mode=getattr(args, "restore_mode", "branch"))
        except Exception as exc:
            print(json.dumps({"error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
            return 1
        print(json.dumps(result, ensure_ascii=False))
        return 0
    if getattr(args, "list_checkpoints", False):
        from .context_checkpoint import ContextCheckpointStore
        session_id = getattr(args, "session", None)
        store = ContextCheckpointStore(pathlib.Path(home) / "context_checkpoints")
        if session_id:
            files = store.list(str(session_id))
        else:
            files = sorted((pathlib.Path(home) / "context_checkpoints").glob("*/*.json"))
        print(json.dumps({"checkpoints": [str(p) for p in files]}, ensure_ascii=False))
        return 0
    if getattr(args, "index_rebuild", False):
        from .context_index import ContextIndex
        with ContextIndex(home) as index:
            result = index.rebuild()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if getattr(args, "index_status", False):
        from .context_index import ContextIndex
        with ContextIndex(home) as index:
            result = index.status()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    if getattr(args, "search", None):
        from .context_index import ContextIndex
        with ContextIndex(home) as index:
            index.sync_all()
            result = index.search(args.search, session_id=getattr(args, "session", None))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    runtime = FishRuntime(cwd=cwd, config=config, home=home)
    report = runtime.context_report(getattr(args, "session", None))
    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False))
        return 0
    print(f"context window: {report['context_window']}  history: {report['history_messages']} msgs / "
          f"{report['history_tokens']} tok  prompt: {report['prompt_chars']} chars  "
          f"total ratio: {report['ratio']}")
    print(f"skills index: {report['skills_index_chars']} chars  memory snapshot: "
          f"{report['memory_snapshot_chars']} chars")
    for section in report["sections"]:
        print(f"  section {section['name']}: {section['chars']} chars")
    if report.get("last_compaction"):
        print("last compaction: " + json.dumps(report["last_compaction"], ensure_ascii=False)[:300])
    return 0


def runtime_agents(home):
    from .agents import AgentStore
    return AgentStore(home).list()


def runtime_workspaces(home):
    from .workspaces import WorkspaceStore
    return WorkspaceStore(home).list()


def runtime_cron_jobs(home):
    from .scheduler import CronStore
    return CronStore(home).jobs()


def cmd_desktop_backend(args) -> int:
    from . import desktop_backend
    return desktop_backend.serve(args)


def cmd_desktop(args) -> int:
    import secrets
    from .webui import ConsoleServer
    config, cwd, home = _resolve(args)
    token = getattr(args, "token", None) or os.environ.get("FISH_CONSOLE_TOKEN")
    generated = False
    if not token:
        token = secrets.token_urlsafe(32)
        generated = True
    console = ConsoleServer(home, cwd, config=config,
                            host=getattr(args, "host", None) or "127.0.0.1",
                            port=int(getattr(args, "port", 8765) or 8765),
                            token=token, require_auth=True)
    if getattr(args, "overview", False):
        print(json.dumps(console.overview(), ensure_ascii=False, indent=2))
        return 0
    port = console.start()
    print(f"fish_harness console listening on http://{console.host}:{port}")
    if generated:
        print(f"console token (sign in on the console page or send X-Fish-Token): {console.token}")
    try:
        if console.thread is not None:
            console.thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        console.stop()
    return 0


def cmd_doctor(args) -> int:
    config, cwd, home = _resolve(args)
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    cwd_display = str(pathlib.Path(cwd).resolve())
    home_display = str(pathlib.Path(home).resolve())
    lines = [
        f"fish_harness {__version__}",
        f"python {platform.python_version()}",
        f"platform {sys.platform}",
        f"cwd {cwd_display}",
        f"home {home_display}",
        f"model {config.get('model')}",
        f"provider {config.get('provider')}",
        f"permission_mode {config.get('permission_mode')}",
        f"approval_policy {config.get('approval_policy')}",
        f"sandbox {'available' if sandbox_available() else 'unavailable'}",
        f"mcp_servers {len(config.get('mcp_servers') or {})}",
        f"skills {len(runtime.skills.list())}",
        f"sessions {len(runtime.sessions.list())}",
        f"agents {len(runtime_agents(runtime.home))}",
        f"workspaces {len(runtime_workspaces(runtime.home))}",
        f"plugins {len(runtime.plugins.discover())}",
        f"cron_jobs {len(runtime_cron_jobs(runtime.home))}",
    ]
    print("\n".join(lines))
    return 0


def cmd_init(args) -> int:
    env = dict(os.environ)
    cwd = pathlib.Path(getattr(args, "cwd", None) or os.getcwd()).resolve()
    target = cwd / ".fish_harness"
    target.mkdir(parents=True, exist_ok=True)
    config_path = target / "config.json"
    if not config_path.exists():
        config_path.write_text(json.dumps({"model": "mock-model", "provider": "mock",
                                           "permission_mode": "workspace-write"}, indent=2) + "\n")
    print(f"initialized {target}")
    return 0


def _base_home(args):
    base = pathlib.Path(getattr(args, "home", None) or fish_home(dict(os.environ)))
    env = dict(os.environ)
    home, _name = profiles.resolve_home(base, getattr(args, "profile", None), env)
    return home


def cmd_users(args) -> int:
    from .auth import UserStore

    _config, _cwd, home = _resolve(args)
    store = UserStore(home)
    action = getattr(args, "action", None) or "list"
    name = getattr(args, "name", None)
    value = getattr(args, "value", None)
    try:
        if action == "list":
            rows = store.list_users()
            print(json.dumps(rows, ensure_ascii=False) if getattr(args, "json", False)
                  else "\n".join(f"{row['name']} {row['role']} "
                                 f"{'enabled' if row['enabled'] else 'disabled'}" for row in rows))
            return 0
        if action == "add":
            if not name:
                print("name required", file=sys.stderr)
                return 2
            role = str(getattr(args, "role", None) or (
                value if value in ("admin", "operator", "viewer") else "operator"))
            user, token = store.create(name, role, token=getattr(args, "token", None))
            payload = {"user": user, "token": token}
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False))
            else:
                print(f"user {user['name']} ({user['role']}) created; token: {token}")
            return 0
        if action == "remove":
            if not name or not store.remove(name):
                print("user not found", file=sys.stderr)
                return 1
            print("removed")
            return 0
        if action == "role":
            user = store.set_role(name or "", value or "")
            if user is None:
                print("user not found", file=sys.stderr)
                return 1
            print(json.dumps(user, ensure_ascii=False))
            return 0
        if action in ("enable", "disable"):
            user = store.set_enabled(name or "", action == "enable")
            if user is None:
                print("user not found", file=sys.stderr)
                return 1
            print(json.dumps(user, ensure_ascii=False))
            return 0
    except (ValueError, FileExistsError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 2


def cmd_audit(args) -> int:
    from .auth import AuditLog

    _config, _cwd, home = _resolve(args)
    rows = AuditLog(home).entries(limit=int(getattr(args, "limit", 100) or 100))
    if getattr(args, "json", False):
        print(json.dumps(rows, ensure_ascii=False))
    else:
        for row in rows:
            print(f"{row.get('ts')} {row.get('user')} {row.get('role')} "
                  f"{row.get('method')} {row.get('path')} -> {row.get('status')}")
    return 0


def cmd_cron(args) -> int:
    from .scheduler import Scheduler, parse_schedule
    config, cwd, home = _resolve(args)
    store = Scheduler(home, config=config).store
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    if action == "add":
        spec = None
        if getattr(args, "every", None):
            spec = args.every
        elif getattr(args, "cron", None):
            spec = args.cron
        elif getattr(args, "at", None):
            spec = args.at
        if not spec:
            print("--every, --cron or --at is required", file=sys.stderr)
            return 2
        try:
            parsed = parse_schedule(spec)
            job = store.create(name=getattr(args, "name", None) or "",
                               prompt=getattr(args, "prompt", None) or "", schedule=parsed,
                               script=getattr(args, "script", None),
                               workdir=getattr(args, "workdir", None) or cwd,
                               agent=getattr(args, "agent", None), model=getattr(args, "model", None),
                               provider=getattr(args, "provider", None),
                               deliver=getattr(args, "deliver", None) or "local",
                               repeat_times=getattr(args, "repeat", None),
                               max_retries=int(getattr(args, "max_retries", 0) or 0),
                               retry_backoff_seconds=float(getattr(args, "retry_backoff", 30.0) or 30.0),
                               notify_url=getattr(args, "notify_url", "") or "")
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(job, ensure_ascii=False) if as_json else job["id"])
        return 0
    if action == "list":
        rows = store.jobs()
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for job in rows:
                print(f"{job['id']} {job['state']} {job['name']} "
                      f"{job.get('schedule_display', '')} {job.get('next_run_at')}")
        return 0
    if action == "show":
        job = store.get(getattr(args, "job_id", None))
        if job is None:
            print("job not found", file=sys.stderr)
            return 1
        print(json.dumps(job, ensure_ascii=False, indent=2))
        return 0
    if action in ("pause", "resume"):
        sched = Scheduler(home, config=config)
        job = sched.pause(args.job_id) if action == "pause" else sched.resume(args.job_id)
        if job is None:
            print("job not found", file=sys.stderr)
            return 1
        print(job["state"])
        return 0
    if action == "rm":
        if not store.delete(args.job_id):
            print("job not found", file=sys.stderr)
            return 1
        return 0
    if action == "run":
        sched = Scheduler(home, config=config)
        try:
            result = sched.run_now(args.job_id, now=getattr(args, "now", None))
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result.get("status") == "ok" else 1
    if action == "tick":
        sched = Scheduler(home, config=config)
        results = sched.tick(now=getattr(args, "now", None))
        print(json.dumps(results, ensure_ascii=False))
        return 0
    if action == "logs":
        sched = Scheduler(home, config=config)
        rows = sched.logs(args.job_id, limit=int(getattr(args, "limit", 20) or 20))
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(f"{row['id']} {row['status']} {row['started_at']}")
        return 0
    return 2


def cmd_gateway(args) -> int:
    from .im import (BUILTIN_ADAPTERS, FileQueueAdapter, Gateway, MemoryAdapter, PairingStore,
                     TelegramAdapter, WebhookAdapter)
    config, cwd, home = _resolve(args)
    action = getattr(args, "action", None) or "status"
    as_json = bool(getattr(args, "json", False))
    if action == "status":
        gateway = Gateway(home, config=config, cwd=cwd)
        status = gateway.status()
        gateway_cfg = config.get("gateway") or {}
        status["configured"] = sorted((gateway_cfg.get("adapters") or {}).keys())
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    if action == "routes":
        gateway = Gateway(home, config=config, cwd=cwd)
        print(json.dumps(gateway.routes(), ensure_ascii=False, indent=2))
        return 0
    if action == "adapters":
        print(json.dumps({"builtin": list(BUILTIN_ADAPTERS)}, ensure_ascii=False))
        return 0
    if action == "pairs":
        store = PairingStore(home)
        platforms = getattr(args, "platform", None)
        names = [platforms] if platforms else sorted({
            p.name[:-len("-pending.json")] for p in (home / "pairing").glob("*-pending.json")})
        print(json.dumps({name: store.list_pending(name) for name in names}, ensure_ascii=False))
        return 0
    if action == "pair-approve":
        platform = getattr(args, "platform", None)
        code = getattr(args, "code", None)
        if not platform or not code:
            print("platform and code required", file=sys.stderr)
            return 2
        if not PairingStore(home).verify(platform, code, getattr(args, "user", None)):
            print("pairing code rejected", file=sys.stderr)
            return 1
        print("approved")
        return 0
    if action == "run":
        gateway = Gateway(home, config=config, cwd=cwd)
        configured = (config.get("gateway") or {}).get("adapters") or {}
        for name, spec in configured.items():
            kind = (spec or {}).get("type") if isinstance(spec, dict) else spec
            if kind in ("filequeue", "file"):
                gateway.register_adapter(FileQueueAdapter(home, name))
            elif kind == "webhook":
                spec_dict = spec if isinstance(spec, dict) else {}
                auth_key = str(spec_dict.get("auth_key") or os.environ.get("FISH_WEBHOOK_AUTH_KEY") or "")
                adapter = WebhookAdapter(name, auth_key=auth_key)
                adapter.start(str(spec_dict.get("host", "127.0.0.1")), int(spec_dict.get("port", 0)))
                gateway.register_adapter(adapter)
            elif kind == "memory":
                gateway.register_adapter(MemoryAdapter(name))
            elif kind == "telegram":
                spec_dict = spec if isinstance(spec, dict) else {}
                token_env = str(spec_dict.get("token_env") or "TELEGRAM_BOT_TOKEN")
                token = str(spec_dict.get("token") or os.environ.get(token_env, "") or "")
                if token:
                    base_url = str(spec_dict.get("base_url") or "https://api.telegram.org")
                    gateway.register_adapter(TelegramAdapter(name, token=token, base_url=base_url))
            elif kind in ("feishu", "qq"):
                from .im import FeishuAdapter, QQAdapter
                spec_dict = spec if isinstance(spec, dict) else {}
                if kind == "feishu":
                    gateway.register_adapter(FeishuAdapter(
                        name, webhook_url=str(spec_dict.get("webhook_url") or "")))
                else:
                    gateway.register_adapter(QQAdapter(
                        name, base_url=str(spec_dict.get("base_url") or "http://127.0.0.1:5700")))
        if not gateway.adapters:
            print("no adapters configured; set gateway.adapters in config", file=sys.stderr)
            return 1
        if getattr(args, "once", False):
            count = gateway.run_once()
            print(json.dumps({"processed": count}, ensure_ascii=False))
            return 0
        gateway.run(interval=float(getattr(args, "interval", 0.5) or 0.5),
                    iterations=getattr(args, "iterations", None))
        return 0
    return 2


def _csv(value):
    if not value:
        return None
    if isinstance(value, list):
        return value
    items = [item.strip() for item in str(value).split(",") if item.strip()]
    return items


def cmd_workspace(args) -> int:
    from .workspaces import WorkspaceStore
    store = WorkspaceStore(_base_home(args))
    action = getattr(args, "action", None) or "list"
    as_json = bool(getattr(args, "json", False))
    name = getattr(args, "name", None)
    arg = getattr(args, "arg", None)
    if action == "add":
        if not name:
            print("workspace name required", file=sys.stderr)
            return 2
        try:
            ws = store.create(name, path=getattr(args, "path", None) or ".",
                              description=getattr(args, "description", "") or "")
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(ws, ensure_ascii=False) if as_json else ws["id"])
        return 0
    if action == "list":
        rows = store.list(include_archived=bool(getattr(args, "all", False)))
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(f"{row['id']} {row['slug']} {row['name']} {row['primary_path']}")
        return 0
    if action == "show":
        try:
            ws = store.require(name)
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(ws, ensure_ascii=False, indent=2))
        return 0
    if action == "use":
        try:
            ws = store.set_active(name)
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(ws["slug"])
        return 0
    if action == "current":
        ws = store.get_active()
        if ws is None:
            print("none")
            return 1
        print(json.dumps(ws, ensure_ascii=False, indent=2) if as_json else ws["slug"])
        return 0
    if action == "remove":
        ok = store.delete(name)
        if not ok:
            print(f"workspace not found: {name}", file=sys.stderr)
            return 1
        return 0
    if action == "folder-add":
        try:
            store.add_folder(name, arg or "")
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0
    if action == "folder-rm":
        try:
            ok = store.remove_folder(name, arg or "")
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0 if ok else 1
    if action == "resolve":
        ws = store.resolve_path(arg or name or ".")
        print(json.dumps(ws, ensure_ascii=False) if ws else "none")
        return 0 if ws else 1
    return 2


def cmd_agent(args) -> int:
    from .agents import AgentStore
    store = AgentStore(_base_home(args))
    action = getattr(args, "action", None) or "list"
    name = getattr(args, "name", None)
    as_json = bool(getattr(args, "json", False))
    if action == "create":
        if not name:
            print("agent name required", file=sys.stderr)
            return 2
        persona = getattr(args, "persona", None)
        if getattr(args, "persona_file", None):
            persona = pathlib.Path(args.persona_file).read_text(encoding="utf-8")
        try:
            spec = store.create(name, description=getattr(args, "description", "") or "",
                                persona=persona or "", model=getattr(args, "model", None),
                                provider=getattr(args, "provider", None),
                                skills=_csv(getattr(args, "skills", None)),
                                toolsets=_csv(getattr(args, "toolsets", None)),
                                disabled_tools=_csv(getattr(args, "disable_tools", None)),
                                permission_mode=getattr(args, "permission_mode", None),
                                workspace=getattr(args, "workspace", None))
        except (ValueError, FileExistsError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(spec, ensure_ascii=False, indent=2) if as_json else spec["name"])
        return 0
    if action == "list":
        rows = store.list()
        if as_json:
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(f"{row['name']}: {row.get('description', '')}")
        return 0
    if action == "show":
        spec = store.get(name) if name else store.current()
        if spec is None:
            print(f"unknown agent: {name}", file=sys.stderr)
            return 1
        print(json.dumps({**spec, "persona": store.persona(spec["name"])}, ensure_ascii=False, indent=2))
        return 0
    if action == "use":
        try:
            store.use(name)
        except (KeyError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(name)
        return 0
    if action == "current":
        current = store.active()
        if not current:
            print("none")
            return 1
        print(current)
        return 0
    if action == "update":
        try:
            spec = store.require(name)
        except KeyError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        updates = {}
        for field in ("description", "model", "provider", "permission_mode", "workspace"):
            value = getattr(args, field, None)
            if value is not None:
                updates[field] = value
        for field in ("skills", "toolsets", "disable_tools"):
            values = _csv(getattr(args, field, None))
            if values is not None:
                updates["disabled_tools" if field == "disable_tools" else field] = values
        if getattr(args, "persona_file", None):
            store.set_persona(name, pathlib.Path(args.persona_file).read_text(encoding="utf-8"))
        elif getattr(args, "persona", None) is not None:
            store.set_persona(name, args.persona)
        spec = store.update(name, **updates)
        print(json.dumps(spec, ensure_ascii=False, indent=2) if as_json else spec["name"])
        return 0
    if action == "rm":
        try:
            removed = store.delete(name)
        except (ValueError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if not removed:
            print(f"agent not found: {name}", file=sys.stderr)
            return 1
        return 0
    if action == "clear-active":
        store.clear_active()
        return 0
    return 2


def cmd_profile(args) -> int:
    base = pathlib.Path(getattr(args, "home", None) or fish_home(dict(os.environ)))
    manager = profiles.ProfileManager(base)
    action = getattr(args, "action", None) or "list"
    name = getattr(args, "name", None)
    if action == "list":
        for entry in manager.list():
            marker = "*" if entry == manager.current() else " "
            print(f"{marker} {entry}")
        return 0
    if action == "create":
        if not name:
            print("profile name required", file=sys.stderr)
            return 2
        try:
            path = manager.create(name, clone=bool(getattr(args, "clone", False)),
                                  clone_skills=bool(getattr(args, "clone_skills", False)))
        except (ValueError, FileExistsError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(str(path))
        return 0
    if action == "use":
        if not name:
            print("profile name required", file=sys.stderr)
            return 2
        try:
            manager.use(name)
        except (ValueError, KeyError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"active profile: {name}")
        return 0
    if action == "current":
        print(manager.current())
        return 0
    if action == "show":
        try:
            info = manager.show(name)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(json.dumps(info, ensure_ascii=False, indent=2))
        return 0
    if action == "delete":
        if not name:
            print("profile name required", file=sys.stderr)
            return 2
        try:
            removed = manager.delete(name, force=bool(getattr(args, "force", False)))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if not removed:
            print(f"profile not found: {name}", file=sys.stderr)
            return 1
        return 0
    return 2


def cmd_config(args) -> int:
    home = _base_home(args)
    action = getattr(args, "action", None) or "show"
    if action == "show":
        print(json.dumps(settings.load_home_config(home), ensure_ascii=False, indent=2))
        return 0
    if action == "path":
        print(str(settings.config_path(home)))
        return 0
    if action == "init":
        path = settings.config_path(home)
        if not path.exists():
            settings.save_home_config(home, {})
        print(str(path))
        return 0
    key = getattr(args, "key", None)
    if not key:
        print("config key required", file=sys.stderr)
        return 2
    if action == "get":
        value = settings.config_get(home, key)
        if value is None:
            print(f"config key not found: {key}", file=sys.stderr)
            return 1
        print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
        return 0
    if action == "set":
        raw = getattr(args, "value", None)
        if raw is None:
            print("config value required", file=sys.stderr)
            return 2
        settings.set_config_value(home, key, settings.parse_value(raw))
        return 0
    if action == "unset":
        if not settings.unset_config_value(home, key):
            print(f"config key not found: {key}", file=sys.stderr)
            return 1
        return 0
    return 2


def cmd_model(args) -> int:
    home = _base_home(args)
    action = getattr(args, "action", None) or "show"
    env = dict(os.environ)
    if action == "set":
        name = getattr(args, "name", None)
        if not name:
            print("model name required", file=sys.stderr)
            return 2
        models.set_default_model(home, name, getattr(args, "provider", None))
        print(f"model set to {name}")
        return 0
    cfg = load_config(getattr(args, "cwd", None) or ".", home=home, env=env)
    if action == "list":
        for entry in models.list_models(cfg, env):
            print(entry)
        return 0
    print(json.dumps({"model": cfg.get("model"), "provider": cfg.get("provider"),
                      "providers": sorted((cfg.get("providers") or {}).keys())},
                     ensure_ascii=False))
    return 0


def cmd_provider(args) -> int:
    home = _base_home(args)
    action = getattr(args, "action", None) or "list"
    if action == "list":
        data = settings.load_home_config(home)
        print(json.dumps({"providers": data.get("providers") or {}}, ensure_ascii=False, indent=2))
        return 0
    if action == "add":
        name = getattr(args, "name", None)
        if not name:
            print("provider name required", file=sys.stderr)
            return 2
        if not (getattr(args, "base_url", None) or ""):
            print("--base-url is required", file=sys.stderr)
            return 2
        models_list = None
        if getattr(args, "models", None):
            models_list = [item.strip() for item in args.models.split(",") if item.strip()]
        models.add_provider(home, name, base_url=args.base_url, key_env=getattr(args, "key_env", "") or "",
                            model=getattr(args, "model", "") or "",
                            default_model=getattr(args, "default_model", "") or "",
                            models=models_list, api_mode=getattr(args, "api_mode", "") or "")
        print(f"provider added: {name}")
        return 0
    if action == "remove":
        name = getattr(args, "name", None)
        try:
            removed = models.remove_provider(home, name, force=bool(getattr(args, "force", False)))
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            raise SystemExit(1)
        if not removed:
            print(f"provider not found: {name}", file=sys.stderr)
            raise SystemExit(1)
        print(f"provider removed: {name}")
        return 0
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fish", description="fish_harness agent platform")
    parser.add_argument("--home", help="fish home directory (default ~/.fish_harness)")
    parser.add_argument("--profile", default=argparse.SUPPRESS,
                        help="profile name (equivalent to --profile after the subcommand)")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--cwd", default=None)
        p.add_argument("--profile", default=argparse.SUPPRESS)
        p.add_argument("--provider", default=None)
        p.add_argument("--model", default=None)
        p.add_argument("--home", default=argparse.SUPPRESS)
        p.add_argument("--permission-mode", dest="permission_mode", default=None)
        p.add_argument("--agent", default=None)

    run_p = sub.add_parser("run", help="run one task and print the answer")
    run_p.add_argument("text")
    run_p.add_argument("--json", action="store_true")
    common(run_p)
    run_p.set_defaults(func=cmd_run)

    exec_p = sub.add_parser("exec", help="run one task and emit JSONL events")
    exec_p.add_argument("text")
    common(exec_p)
    exec_p.set_defaults(func=cmd_exec)

    repl_p = sub.add_parser("repl", help="interactive session")
    common(repl_p)
    repl_p.set_defaults(func=cmd_repl)

    server_p = sub.add_parser("app-server", help="JSON-RPC app-server over stdio")
    common(server_p)
    server_p.set_defaults(func=cmd_app_server)

    sessions_p = sub.add_parser("sessions", help="manage conversations (new/list/show/fork/pin/archive/search/stats)")
    sessions_p.add_argument("action", nargs="?",
                            choices=["list", "new", "show", "fork", "rename", "pin", "unpin",
                                     "archive", "unarchive", "delete", "search", "stats"],
                            default="list")
    sessions_p.add_argument("session_id", nargs="?")
    sessions_p.add_argument("value", nargs="?")
    sessions_p.add_argument("--title", default=None)
    sessions_p.add_argument("--workspace", default=None)
    sessions_p.add_argument("--agent-filter", dest="agent_filter", default=None)
    sessions_p.add_argument("--workspace-filter", dest="workspace_filter", default=None)
    sessions_p.add_argument("--all", action="store_true")
    sessions_p.add_argument("--json", action="store_true")
    common(sessions_p)
    sessions_p.set_defaults(func=cmd_sessions)

    mcp_p = sub.add_parser("mcp", help="MCP servers: list/add/test/rm/enable/disable")
    mcp_p.add_argument("action", nargs="?",
                       choices=["list", "add", "test", "rm", "enable", "disable"], default="list")
    mcp_p.add_argument("name", nargs="?")
    mcp_p.add_argument("--command", default=None)
    mcp_p.add_argument("--arg", action="append", dest="mcp_args", default=None)
    mcp_p.add_argument("--url", default=None)
    mcp_p.add_argument("--env", action="append", default=None)
    mcp_p.add_argument("--trust", default=None)
    mcp_p.add_argument("--timeout", type=float, default=None)
    mcp_p.add_argument("--json", action="store_true")
    common(mcp_p)
    mcp_p.set_defaults(func=cmd_mcp)

    plugins_p = sub.add_parser("plugins", help="plugin management: list/show/enable/disable/install/remove/loaded")
    plugins_p.add_argument("action", nargs="?",
                           choices=["list", "show", "enable", "disable", "install", "remove", "loaded"],
                           default="list")
    plugins_p.add_argument("name", nargs="?")
    plugins_p.add_argument("value", nargs="?")
    plugins_p.add_argument("--json", action="store_true")
    plugins_p.add_argument("--force", action="store_true")
    plugins_p.add_argument("--name", dest="install_name", default=None)
    common(plugins_p)
    plugins_p.set_defaults(func=cmd_plugins)

    skills_p = sub.add_parser("skills", help="skill library: list/view/search/install/update/uninstall/audit/taps")
    skills_p.add_argument("action", nargs="?",
                          choices=["list", "view", "search", "install", "update", "uninstall",
                                   "audit", "taps", "tap-install", "curator", "merge", "pin",
                                   "unpin", "state", "create", "edit", "verify", "index"],
                          default="list")
    skills_p.add_argument("name", nargs="?")
    skills_p.add_argument("value", nargs="?")
    skills_p.add_argument("extra", nargs="?")
    skills_p.add_argument("--json", action="store_true")
    skills_p.add_argument("--force", action="store_true")
    skills_p.add_argument("--name", dest="install_name", default=None)
    skills_p.add_argument("--description", default=None, help="skill description for create/edit")
    skills_p.add_argument("--body", default=None, help="skill markdown body for create/edit")
    skills_p.add_argument("--from-file", dest="from_file", default=None, help="read markdown body from file")
    skills_p.add_argument("--project", action="store_true",
                          help="target the project-level <cwd>/skills directory (create/install/list/verify/index)")
    skills_p.add_argument("--hashes", action="store_true",
                          help="with `verify`: also compare registry sha256 / pack tree hashes")
    skills_p.add_argument("--strict", action="store_true",
                          help="with `verify`: treat unregistered on-disk skills as failures")
    common(skills_p)
    skills_p.set_defaults(func=cmd_skills)

    db_p = sub.add_parser("desktop-backend", help="headless JSON API backend for the native desktop app")
    db_p.add_argument("--host", default="127.0.0.1")
    db_p.add_argument("--port", type=int, default=0)
    db_p.add_argument("--token", default=None)
    common(db_p)
    db_p.set_defaults(func=cmd_desktop_backend)

    desktop_p = sub.add_parser("desktop", help="local HTTP console (dashboard + chat)")
    desktop_p.add_argument("--host", default="127.0.0.1")
    desktop_p.add_argument("--port", type=int, default=8765)
    desktop_p.add_argument("--overview", action="store_true")
    desktop_p.add_argument("--token", default=None)
    common(desktop_p)
    desktop_p.set_defaults(func=cmd_desktop)

    doctor_p = sub.add_parser("doctor", help="report environment and config")
    common(doctor_p)
    doctor_p.set_defaults(func=cmd_doctor)

    init_p = sub.add_parser("init", help="create .fish_harness/ in the project")
    init_p.add_argument("--cwd", default=None)
    init_p.set_defaults(func=cmd_init)



    def agent_opts(p):
        p.add_argument("--description", default=None)
        p.add_argument("--persona", default=None)
        p.add_argument("--persona-file", dest="persona_file", default=None)
        p.add_argument("--skills", default=None)
        p.add_argument("--toolsets", default=None)
        p.add_argument("--disable-tools", dest="disable_tools", default=None)
        p.add_argument("--workspace", default=None)
        p.add_argument("--json", action="store_true")

    ws_p = sub.add_parser("workspace", help="manage workspaces (projects) and folder partitions")
    ws_p.add_argument("action", nargs="?",
                      choices=["add", "list", "show", "use", "current", "remove",
                               "folder-add", "folder-rm", "resolve"], default="list")
    ws_p.add_argument("name", nargs="?")
    ws_p.add_argument("arg", nargs="?")
    ws_p.add_argument("--path", default=None)
    ws_p.add_argument("--description", default="")
    ws_p.add_argument("--json", action="store_true")
    ws_p.add_argument("--all", action="store_true")
    common(ws_p)
    ws_p.set_defaults(func=cmd_workspace)

    agent_p = sub.add_parser("agent", help="manage agents (persona, model, skills, toolsets, workspace)")
    agent_p.add_argument("action", nargs="?",
                         choices=["create", "list", "show", "use", "current", "update", "rm",
                                  "clear-active"], default="list")
    agent_p.add_argument("name", nargs="?")
    agent_opts(agent_p)
    common(agent_p)
    agent_p.set_defaults(func=cmd_agent)



    cron_p = sub.add_parser("cron", help="scheduled jobs: add/list/show/pause/resume/run/rm/tick/logs")
    cron_p.add_argument("action", nargs="?",
                        choices=["add", "list", "show", "pause", "resume", "rm", "run", "tick", "logs"],
                        default="list")
    cron_p.add_argument("job_id", nargs="?")
    cron_p.add_argument("--name", default=None)
    cron_p.add_argument("--prompt", default=None)
    cron_p.add_argument("--every", default=None)
    cron_p.add_argument("--cron", default=None)
    cron_p.add_argument("--at", default=None)
    cron_p.add_argument("--script", default=None)
    cron_p.add_argument("--workdir", default=None)
    cron_p.add_argument("--deliver", default=None)
    cron_p.add_argument("--repeat", type=int, default=None)
    cron_p.add_argument("--max-retries", dest="max_retries", type=int, default=0)
    cron_p.add_argument("--retry-backoff", dest="retry_backoff", type=float, default=30.0)
    cron_p.add_argument("--notify-url", dest="notify_url", default="")
    cron_p.add_argument("--now", default=None)
    cron_p.add_argument("--limit", type=int, default=20)
    cron_p.add_argument("--json", action="store_true")
    common(cron_p)
    cron_p.set_defaults(func=cmd_cron)

    users_p = sub.add_parser("users", help="manage console API users (list/add/remove/role/enable/disable)")
    users_p.add_argument("action", nargs="?",
                         choices=["list", "add", "remove", "role", "enable", "disable"],
                         default="list")
    users_p.add_argument("name", nargs="?")
    users_p.add_argument("value", nargs="?")
    users_p.add_argument("--role", default=None)
    users_p.add_argument("--token", default=None)
    users_p.add_argument("--json", action="store_true")
    common(users_p)
    users_p.set_defaults(func=cmd_users)

    audit_p = sub.add_parser("audit", help="show recent API audit log entries")
    audit_p.add_argument("--limit", type=int, default=100)
    audit_p.add_argument("--json", action="store_true")
    common(audit_p)
    audit_p.set_defaults(func=cmd_audit)

    gw_p = sub.add_parser("gateway", help="IM gateway: status/routes/pairs/pair-approve/adapters/run")
    gw_p.add_argument("action", nargs="?",
                      choices=["status", "routes", "pairs", "pair-approve", "adapters", "run"],
                      default="status")
    gw_p.add_argument("platform", nargs="?")
    gw_p.add_argument("code", nargs="?")
    gw_p.add_argument("--user", default=None)
    gw_p.add_argument("--once", action="store_true")
    gw_p.add_argument("--interval", type=float, default=0.5)
    gw_p.add_argument("--iterations", type=int, default=None)
    gw_p.add_argument("--json", action="store_true")
    common(gw_p)
    gw_p.set_defaults(func=cmd_gateway)

    profile_p = sub.add_parser("profile", help="manage isolated profile homes")
    profile_p.add_argument("action", nargs="?",
                           choices=["list", "create", "use", "current", "show", "delete"], default="list")
    profile_p.add_argument("name", nargs="?")
    profile_p.add_argument("--clone", action="store_true")
    profile_p.add_argument("--clone-skills", dest="clone_skills", action="store_true")
    profile_p.add_argument("--force", action="store_true")
    common(profile_p)
    profile_p.set_defaults(func=cmd_profile)

    cfg_p = sub.add_parser("config", help="read/write home config (show/get/set/unset/path/init)")
    cfg_p.add_argument("action", nargs="?", choices=["show", "get", "set", "unset", "path", "init"],
                       default="show")
    cfg_p.add_argument("key", nargs="?")
    cfg_p.add_argument("value", nargs="?")
    common(cfg_p)
    cfg_p.set_defaults(func=cmd_config)

    model_p = sub.add_parser("model", help="show/list/set the default model and provider")
    model_p.add_argument("action", nargs="?", choices=["show", "list", "set"], default="show")
    model_p.add_argument("name", nargs="?")
    common(model_p)
    model_p.set_defaults(func=cmd_model)

    provider_p = sub.add_parser("provider", help="manage named model providers")
    provider_p.add_argument("action", nargs="?", choices=["list", "add", "remove"], default="list")
    provider_p.add_argument("name", nargs="?")
    provider_p.add_argument("--base-url", dest="base_url", default="")
    provider_p.add_argument("--key-env", dest="key_env", default="")
    provider_p.add_argument("--default-model", dest="default_model", default="")
    provider_p.add_argument("--models", dest="models", default="")
    provider_p.add_argument("--api-mode", dest="api_mode", default="")
    provider_p.add_argument("--force", action="store_true")
    common(provider_p)
    provider_p.set_defaults(func=cmd_provider)

    import_p = sub.add_parser("import-hermes", help="import Hermes providers/model config and referenced API keys")
    import_p.add_argument("--from", dest="source", default=None, help="Hermes home (default ~/.hermes)")
    import_p.add_argument("--no-keys", action="store_true")
    import_p.add_argument("--json", action="store_true")
    common(import_p)
    import_p.set_defaults(func=cmd_import_hermes)

    catalog_p = sub.add_parser("catalog", help="search the bundled Hermes provider/model catalog")
    catalog_p.add_argument("query", nargs="?", default="")
    catalog_p.add_argument("--limit", type=int, default=30)
    catalog_p.add_argument("--json", action="store_true")
    common(catalog_p)
    catalog_p.set_defaults(func=cmd_catalog)

    compact_p = sub.add_parser("compact", help="manually compact a session context (staged)")
    compact_p.add_argument("--session", required=True)
    compact_p.add_argument("--instructions", default="")
    compact_p.add_argument("--json", action="store_true")
    common(compact_p)
    compact_p.set_defaults(func=cmd_compact)

    map_p = sub.add_parser("map", help="budgeted repository symbol map")
    map_p.add_argument("--tokens", type=int, default=400)
    map_p.add_argument("--json", action="store_true")
    common(map_p)
    map_p.set_defaults(func=cmd_map)

    learn_p = sub.add_parser("learn", help="author a reusable skill from a topic or sources (/learn)")
    learn_p.add_argument("topic")
    learn_p.add_argument("--from", dest="sources", action="append", default=[])
    learn_p.add_argument("--dry-run", action="store_true")
    common(learn_p)
    learn_p.set_defaults(func=cmd_learn)

    learning_p = sub.add_parser("learning", help="learning journal, skill candidates and learning graph")
    learning_p.add_argument("action", nargs="?",
                            choices=["list", "show", "accept", "dismiss", "graph", "journal"],
                            default="list")
    learning_p.add_argument("id", nargs="?")
    learning_p.add_argument("--json", action="store_true")
    learning_p.add_argument("--min-repeats", dest="min_repeats", type=int, default=2)
    common(learning_p)
    learning_p.set_defaults(func=cmd_learning)

    context_p = sub.add_parser("context", help="report context window usage, prompt sections and last compaction")
    context_p.add_argument("--session", default=None)
    context_p.add_argument("--restore-checkpoint", default=None)
    context_p.add_argument("--restore-mode", default="branch", choices=["branch", "inline"])
    context_p.add_argument("--list-checkpoints", action="store_true")
    context_p.add_argument("--index-rebuild", action="store_true",
                           help="rebuild the disposable SQLite context projection from JSONL")
    context_p.add_argument("--index-status", action="store_true",
                           help="show the SQLite context projection status/metrics")
    context_p.add_argument("--search", default=None,
                           help="search indexed context artifacts and ledger facts")
    context_p.add_argument("--json", action="store_true")
    common(context_p)
    context_p.set_defaults(func=cmd_context)

    return parser


def _configure_stdio() -> None:
    """Use UTF-8 on pipes/legacy Windows code pages so Chinese output never crashes."""
    for stream in (sys.stdout, sys.stderr):
        try:
            encoding = (getattr(stream, "encoding", "") or "").lower().replace("-", "")
            reconfigure = getattr(stream, "reconfigure", None)
            if encoding and encoding != "utf8" and callable(reconfigure):
                reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv=None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
