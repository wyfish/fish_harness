#!/usr/bin/env python3
"""Real external MCP server E2E (npx @modelcontextprotocol/server-everything).

Requires node/npx and network (or a warm npm cache). Isolated temporary home.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
FISH = ROOT / "fish"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="fish_mcp_ext_") as tmp:
        base = pathlib.Path(tmp)
        work = base / "work"
        work.mkdir()
        home = base / "home"
        env = {"PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:" + str(pathlib.Path.home() / ".nvm/versions/node"),
               "HOME": str(pathlib.Path.home()), "FISH_HARNESS_HOME": str(home)}
        import os
        env["PATH"] = os.environ.get("PATH", env["PATH"])
        add = subprocess.run(
            [str(FISH), "mcp", "add", "ext", "--command", "npx",
             "--arg=-y", "--arg=@modelcontextprotocol/server-everything",
             "--cwd", str(work), "--home", str(home)],
            capture_output=True, text=True, timeout=60, env=env,
        )
        if add.returncode != 0:
            print("FAIL mcp add:", add.stdout[-400:], add.stderr[-400:])
            return 1
        test = subprocess.run(
            [str(FISH), "mcp", "test", "ext", "--cwd", str(work), "--home", str(home)],
            capture_output=True, text=True, timeout=120, env=env,
        )
        if test.returncode != 0:
            print("FAIL mcp test:", test.stdout[-600:], test.stderr[-400:])
            return 1
        payload = json.loads(test.stdout.strip().splitlines()[-1])
        tools = payload.get("tools") or []
        if not payload.get("ok") or "echo" not in tools or "get-sum" not in tools:
            print("FAIL unexpected:", payload)
            return 1
        print("PASS external_mcp", json.dumps({"name": payload.get("name"), "tools": len(tools),
                                                "sample": tools[:5]}, ensure_ascii=False))
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
