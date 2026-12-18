"""fish command line interface: run, exec, repl, app-server, sessions, skills, doctor, init."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import platform
import sys

from . import __version__
from .agent import FishAgent, FishRuntime
from .app_server import AppServer
from .config import fish_home, load_config
from .providers import make_provider
from .sandbox import sandbox_available
from .types import Compact


def _resolve(args):
    env = dict(os.environ)
    cwd = str(pathlib.Path(getattr(args, "cwd", None) or os.getcwd()).resolve())
    home = getattr(args, "home", None) or fish_home(env)
    config = load_config(cwd, profile=getattr(args, "profile", None), home=home, env=env)
    if getattr(args, "provider", None):
        config["provider"] = args.provider
    if getattr(args, "model", None):
        config["model"] = args.model
    if getattr(args, "permission_mode", None):
        config["permission_mode"] = args.permission_mode
    return config, cwd, home


def cmd_run(args) -> int:
    config, cwd, home = _resolve(args)
    provider = make_provider(config)
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider)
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
    provider = make_provider(config)
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider)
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


def cmd_repl(args) -> int:
    config, cwd, home = _resolve(args)
    provider = make_provider(config)
    agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider,
                             approval_handler=make_approval_handler())
    print(f"fish_harness {__version__} — /help for commands, /quit to exit")
    try:
        while True:
            try:
                line = input("fish> ")
            except EOFError:
                break
            line = line.strip()
            if not line:
                continue
            if line in ("/quit", "/exit"):
                break
            if line == "/help":
                print("/compact  compact context   /skills  list skills   /quit  exit")
                continue
            if line == "/compact":
                agent.thread.submit(Compact())
                agent.thread.wait_idle(timeout=30)
                agent.events.extend(agent.thread.drain_events())
                print("compacted")
                continue
            if line == "/skills":
                for entry in agent.runtime.skills.list():
                    print(f"{entry['name']}: {entry['description']}")
                continue
            print(agent.run(line))
    finally:
        agent.close()
    return 0


def cmd_app_server(args) -> int:
    config, cwd, home = _resolve(args)
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    AppServer(runtime, sys.stdin, sys.stdout).serve()
    return 0


def cmd_sessions(args) -> int:
    config, cwd, home = _resolve(args)
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    if args.action == "list" or not args.action:
        for session_id in runtime.sessions.list():
            print(session_id)
        return 0
    if args.action == "show":
        log = runtime.sessions.open(args.session_id)
        for event in log.events:
            print(json.dumps(event.to_dict(), ensure_ascii=False))
        return 0
    if args.action == "fork":
        fork = runtime.sessions.fork(args.session_id)
        print(fork.session_id)
        return 0
    raise SystemExit(f"unknown sessions action: {args.action}")


def cmd_skills(args) -> int:
    config, cwd, home = _resolve(args)
    if args.action == "view":
        from .skills import SkillLibrary
        library = SkillLibrary([pathlib.Path(home) / "skills",
                                pathlib.Path(cwd) / ".fish_harness" / "skills"])
        skill = library.get(args.name)
        if skill is None:
            print(f"unknown skill: {args.name}", file=sys.stderr)
            return 1
        print(skill.body)
        return 0
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    for entry in runtime.skills.list():
        print(f"{entry['name']}: {entry['description']}")
    return 0


def cmd_doctor(args) -> int:
    config, cwd, home = _resolve(args)
    runtime = FishRuntime(cwd=cwd, config=config, home=home, provider=make_provider(config))
    lines = [
        f"fish_harness {__version__}",
        f"python {platform.python_version()}",
        f"platform {sys.platform}",
        f"cwd {cwd}",
        f"home {home}",
        f"model {config.get('model')}",
        f"provider {config.get('provider')}",
        f"permission_mode {config.get('permission_mode')}",
        f"approval_policy {config.get('approval_policy')}",
        f"sandbox {'available' if sandbox_available() else 'unavailable'}",
        f"mcp_servers {len(config.get('mcp_servers') or {})}",
        f"skills {len(runtime.skills.list())}",
        f"sessions {len(runtime.sessions.list())}",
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fish", description="fish_harness agent platform")
    parser.add_argument("--home", help="fish home directory (default ~/.fish_harness)")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--cwd", default=None)
        p.add_argument("--profile", default=None)
        p.add_argument("--provider", default=None)
        p.add_argument("--model", default=None)
        p.add_argument("--home", default=argparse.SUPPRESS)
        p.add_argument("--permission-mode", dest="permission_mode", default=None)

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

    sessions_p = sub.add_parser("sessions", help="list/show/fork sessions")
    sessions_p.add_argument("action", nargs="?", choices=["list", "show", "fork"], default="list")
    sessions_p.add_argument("session_id", nargs="?")
    common(sessions_p)
    sessions_p.set_defaults(func=cmd_sessions)

    skills_p = sub.add_parser("skills", help="list/view skills")
    skills_p.add_argument("action", nargs="?", choices=["list", "view"], default="list")
    skills_p.add_argument("name", nargs="?")
    common(skills_p)
    skills_p.set_defaults(func=cmd_skills)

    doctor_p = sub.add_parser("doctor", help="report environment and config")
    common(doctor_p)
    doctor_p.set_defaults(func=cmd_doctor)

    init_p = sub.add_parser("init", help="create .fish_harness/ in the project")
    init_p.add_argument("--cwd", default=None)
    init_p.set_defaults(func=cmd_init)

    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
