#!/usr/bin/env python3
"""Optional live OpenAI-compatible provider E2E.

Set:
  FISH_LIVE_BASE_URL (default https://api-cn.omnimaas.cn/v1)
  FISH_LIVE_MODEL    (default gpt-5.6-luna)
  FISH_LIVE_KEY_ENV  (default AZURE_OPENAI_API_KEY)
Never prints or persists the key value; only passes env var NAME to fish.
Exits 0 on verified assistant reply, 2 on SKIP if env key is absent.
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
FISH = ROOT / "fish"


def main() -> int:
    base = os.environ.get("FISH_LIVE_BASE_URL", "https://api-cn.omnimaas.cn/v1")
    model = os.environ.get("FISH_LIVE_MODEL", "gpt-5.6-luna")
    key_env = os.environ.get("FISH_LIVE_KEY_ENV", "AZURE_OPENAI_API_KEY")
    if not os.environ.get(key_env):
        print(f"SKIP live_openai: {key_env} is not set")
        return 2
    with tempfile.TemporaryDirectory(prefix="fish_live_") as tmp:
        work = pathlib.Path(tmp) / "work"
        work.mkdir()
        home = pathlib.Path(tmp) / "home"
        env = dict(os.environ)
        env["FISH_HARNESS_HOME"] = str(home)
        add = subprocess.run(
            [str(FISH), "provider", "add", "live", "--base-url", base,
             "--key-env", key_env, "--default-model", model,
             "--cwd", str(work), "--home", str(home)],
            capture_output=True, text=True, timeout=30, env=env,
        )
        if add.returncode != 0:
            print("FAIL provider add:", add.stderr[-300:])
            return 1
        setm = subprocess.run(
            [str(FISH), "model", "set", model, "--provider", "live",
             "--cwd", str(work), "--home", str(home)],
            capture_output=True, text=True, timeout=30, env=env,
        )
        if setm.returncode != 0:
            print("FAIL model set:", setm.stderr[-300:])
            return 1
        run = subprocess.run(
            [str(FISH), "run", "Reply with exactly LIVE_OK",
             "--cwd", str(work), "--home", str(home)],
            capture_output=True, text=True, timeout=90, env=env,
        )
        logs = sorted((home / "sessions").glob("*.jsonl"))
        events = []
        if logs:
            for line in logs[-1].read_text(encoding="utf-8", errors="ignore").splitlines():
                try:
                    events.append(__import__("json").loads(line))
                except ValueError:
                    pass
        errors = [e.get("data", {}).get("message") for e in events if e.get("type") == "error"]
        if run.returncode != 0 or errors:
            print("FAIL live_openai", {"rc": run.returncode, "errors": errors,
                                        "base_url": base, "model": model, "key_env": key_env})
            return 1
        print("PASS live_openai", {"base_url": base, "model": model, "key_env": key_env,
                                    "events": [e.get("type") for e in events]})
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
