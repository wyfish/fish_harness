"""Shared helpers for the fish CLI."""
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


def runtime_agents(home):
    from .agents import AgentStore
    return AgentStore(home).list()


def runtime_workspaces(home):
    from .workspaces import WorkspaceStore
    return WorkspaceStore(home).list()


def runtime_cron_jobs(home):
    from .scheduler import CronStore
    return CronStore(home).jobs()


def _base_home(args):
    base = pathlib.Path(getattr(args, "home", None) or fish_home(dict(os.environ)))
    env = dict(os.environ)
    home, _name = profiles.resolve_home(base, getattr(args, "profile", None), env)
    return home


def _csv(value):
    if not value:
        return None
    if isinstance(value, list):
        return value
    items = [item.strip() for item in str(value).split(",") if item.strip()]
    return items
