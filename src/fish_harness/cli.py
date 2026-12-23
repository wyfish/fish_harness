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

from .cli_helpers import ( _resolve, make_approval_handler, _apply_model, _apply_reasoning_effort,
    _repl_session_id, _run_repl_command, _repl_approval_handler, _repl_turn, runtime_agents,
    runtime_workspaces, runtime_cron_jobs, _base_home, _csv)

from .cli_commands import ( cmd_sessions, cmd_mcp, cmd_plugins, cmd_skills, cmd_import_hermes, cmd_catalog,
    cmd_compact, cmd_map, cmd_learn, cmd_learning, cmd_context, cmd_desktop, cmd_doctor, cmd_init,
    cmd_users, cmd_audit, cmd_cron, cmd_gateway, cmd_workspace, cmd_agent, cmd_profile, cmd_config,
    cmd_model, cmd_provider)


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
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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


def cmd_desktop_backend(args) -> int:
    from . import desktop_backend
    return desktop_backend.serve(args)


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
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass


def main(argv=None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
