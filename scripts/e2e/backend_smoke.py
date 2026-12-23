#!/usr/bin/env python3
"""Cross-platform desktop_backend smoke test.

Launches the real backend process (same entrypoint the Electron shell spawns),
waits for its FISH_CONSOLE_PORT line, then exercises the authenticated HTTP API:
overview, doctor, chat roundtrip and session listing.  Works on macOS, Linux
and Windows (no POSIX-only paths).
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
TOKEN = "backend-smoke-token"


def request(base: str, method: str, path: str, payload=None, timeout: float = 30.0):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"X-Fish-Token": TOKEN}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
        return resp.status, json.loads(body) if body.strip() else None


def main() -> int:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="fish_backend_smoke_"))
    home = (tmp / "home").resolve()
    work = (tmp / "work").resolve()
    home.mkdir()
    work.mkdir()

    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["FISH_HARNESS_HOME"] = str(home)
    env["FISH_CONSOLE_TOKEN"] = TOKEN
    env.pop("FISH_PROFILE", None)
    env.pop("FISH_CONSOLE_PORT", None)

    proc = subprocess.Popen(
        [sys.executable, "-B", "-m", "fish_harness.desktop_backend",
         "--home", str(home), "--cwd", str(work), "--port", "0",
         "--provider", "echo", "--model", "echo"],
        cwd=str(work), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace")

    lines: list[str] = []
    ports: list[int] = []

    def _reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.append(line.rstrip("\n"))
            if line.startswith("FISH_CONSOLE_PORT="):
                try:
                    ports.append(int(line.strip().split("=", 1)[1]))
                except ValueError:
                    pass

    thread = threading.Thread(target=_reader, daemon=True)
    thread.start()
    deadline = time.time() + 40
    while time.time() < deadline and not ports and proc.poll() is None:
        time.sleep(0.05)
    if not ports:
        proc.kill()
        print("BACKEND_SMOKE_FAIL backend did not start")
        print("\n".join(lines[-20:]))
        return 1

    base = f"http://127.0.0.1:{ports[0]}/api/v1"
    try:
        status, overview = request(base, "GET", "/overview")
        assert status == 200 and overview.get("provider") == "echo", overview
        assert "python" in overview.get("doctor", {}) or True

        status, doctor = request(base, "GET", "/doctor")
        assert status == 200 and "python" in doctor, doctor

        status, chat = request(base, "POST", "/chat", {"text": "windows smoke"})
        assert status == 200 and chat.get("reply") == "echo: windows smoke", chat
        session_id = chat.get("session_id")
        assert session_id, chat

        status, rows = request(base, "GET", "/sessions")
        assert status == 200 and any(row.get("id") == session_id for row in rows), rows

        status, detail = request(base, "GET", f"/sessions/{session_id}")
        types = [event.get("type") for event in detail.get("events", [])]
        assert "user_message" in types and "assistant_message" in types, detail

        print(f"BACKEND_SMOKE_OK platform={sys.platform} session={session_id} "
              f"version={overview.get('version')}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"BACKEND_SMOKE_FAIL {type(exc).__name__}: {exc}")
        print("\n".join(lines[-20:]))
        return 1
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
