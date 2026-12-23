"""Standalone backend process for the native macOS desktop app.

Usage: python3.11 -m fish_harness.desktop_backend --home ~/.fish_harness --cwd ~/fish_harness --port 0

Prints ``FISH_CONSOLE_PORT=<port>`` once listening (the app parses this line), then serves
the legacy /api/* endpoints and the full /api/v1 desktop API until SIGTERM/SIGINT.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import signal
import sys
import time


def build_console(args):
    from . import profiles
    from .config import fish_home, load_config
    from .webui import ConsoleServer

    env = dict(os.environ)
    base = pathlib.Path(args.home or fish_home(env))
    try:
        effective, _profile = profiles.resolve_home(base, None, env)
    except KeyError:
        effective = base
    cfg = load_config(args.cwd, home=str(effective), env=env)
    if getattr(args, "provider", None):
        cfg["provider"] = args.provider
        if getattr(args, "model", None):
            cfg["model"] = args.model
    if cfg.get("provider") in (None, "mock") and not cfg.get("mock_script"):
        cfg["provider"] = "echo"
        if not cfg.get("model") or cfg.get("model") == "mock-model":
            cfg["model"] = "echo"
    import secrets
    token = getattr(args, "token", None) or os.environ.get("FISH_CONSOLE_TOKEN")
    generated = False
    if not token:
        token = secrets.token_urlsafe(32)
        generated = True
    console = ConsoleServer(base, args.cwd, config=cfg, host=getattr(args, "host", "127.0.0.1"),
                            port=int(getattr(args, "port", 0) or 0),
                            token=token, require_auth=True)
    console.token_generated = generated
    return console


def serve(args) -> int:
    console = build_console(args)
    port = console.start()
    print(f"FISH_CONSOLE_PORT={port}", flush=True)
    if getattr(console, "token_generated", False):
        print(f"FISH_CONSOLE_TOKEN={console.token}", flush=True)
    print(f"fish_harness desktop backend on http://{console.host}:{port} "
          f"(home={console.home} cwd={console.cwd})", flush=True)

    tick_stop = None
    try:
        if console.config.get("cron_auto_tick", True) is not False:
            from .scheduler import Scheduler, start_tick_thread
            interval = float(console.config.get("cron_tick_interval", 15) or 15)
            tick_stop, _tick_thread = start_tick_thread(
                Scheduler(console.home, config=console.config), interval=interval)
            print(f"fish cron ticker started (interval={interval:g}s)", flush=True)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:  # never block the backend from serving
        print(f"fish cron ticker disabled: {type(exc).__name__}: {exc}", flush=True)

    def _stop(*_args):
        if tick_stop is not None:
            try:
                tick_stop.set()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            console.stop()
        finally:
            raise SystemExit(0)

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _stop)
        except (ValueError, OSError):
            pass
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        console.stop()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="fish_harness desktop backend")
    parser.add_argument("--home", default=None, help="fish home dir (default ~/.fish_harness)")
    parser.add_argument("--cwd", default=os.environ.get("FISH_DESKTOP_CWD") or os.getcwd())
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--provider", default=None)
    parser.add_argument("--model", default=None)
    parser.add_argument("--token", default=None)
    args = parser.parse_args(argv)
    return serve(args)


if __name__ == "__main__":
    raise SystemExit(main())
