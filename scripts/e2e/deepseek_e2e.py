#!/usr/bin/env python3.11
"""Real DeepSeek E2E: live tool-calling turn + authenticated desktop HTTP chat.

Reads DEEPSEEK_API_KEY from the environment or ~/.fish_harness/.env; never
prints or persists the key value. Skips honestly (exit 2) when no key exists.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

MODEL = os.environ.get("FISH_DEEPSEEK_MODEL", "deepseek-flash")
BASE_URL = os.environ.get("FISH_DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")


def _load_key() -> str:
    if os.environ.get("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"]
    for candidate in (pathlib.Path.home() / ".fish_harness" / ".env", pathlib.Path.home() / ".hermes" / ".env"):
        if not candidate.is_file():
            continue
        for line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
            stripped = line.strip()
            if stripped.startswith("DEEPSEEK_API_KEY="):
                value = stripped.split("=", 1)[1].strip().strip("'\"")
                if value:
                    os.environ["DEEPSEEK_API_KEY"] = value
                    return value
    return ""


def _config(home: pathlib.Path) -> dict:
    return {
        "provider": "deepseek",
        "model": MODEL,
        "home": str(home),
        "permission_mode": "workspace-write",
        "approval_policy": "on-request",
        "providers": {
            "deepseek": {
                "name": "DeepSeek",
                "base_url": BASE_URL,
                "key_env": "DEEPSEEK_API_KEY",
                "default_model": MODEL,
                "models": [MODEL, "deepseek-v4-flash", "deepseek-v4-pro"],
                "api_mode": "chat_completions",
                "timeout": 180,
            }
        },
    }


def main() -> int:
    if not _load_key():
        print("SKIP DeepSeek E2E: DEEPSEEK_API_KEY is not set (env or ~/.fish_harness/.env)")
        return 2
    from fish_harness.agent import FishAgent
    from fish_harness import webui

    started = time.time()
    with tempfile.TemporaryDirectory(prefix="fish-deepseek-e2e-") as tmp:
        base = pathlib.Path(tmp)
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        cfg = _config(home)
        # Phase 1: core runtime, real model with filesystem tool call.
        prompt = (
            "请必须调用 write_file 工具在当前工作目录创建文件 deepseek_e2e.txt，"
            "内容严格为 DEEPSEEK_REAL_E2E_OK（不要有多余字符）；"
            "创建成功后再回复且只回复 DEEPSEEK_REAL_E2E_OK。"
        )
        target = work / "deepseek_e2e.txt"
        attempts = []
        reply = ""
        session_events = []
        for attempt in range(1, 3):
            if target.exists():
                target.unlink()
            agent = FishAgent.create(cwd=str(work), config=cfg, home=str(home))
            try:
                reply = agent.run(prompt, timeout=180.0)
                session_events = []
                try:
                    log = agent.thread.log
                    for event in (getattr(log, "events", []) or []):
                        session_events.append(event.to_dict() if hasattr(event, "to_dict") else {})
                except Exception:
                    pass
                file_ok = (target.is_file()
                           and target.read_text(encoding="utf-8").strip() == "DEEPSEEK_REAL_E2E_OK")
                errors = [e.get("data") for e in session_events if e.get("type") == "error"]
                attempts.append({"attempt": attempt, "file_written": file_ok,
                                 "reply": (reply or "")[:120], "errors": errors})
                if file_ok and reply:
                    break
            finally:
                agent.close()
            if attempt < 2:
                time.sleep(1.5)
        tool_calls = [e for e in session_events if str(e.get("type", "")).startswith("tool_")]
        phase1 = {
            "reply": (reply or "")[:300],
            "file_written": file_ok,
            "tool_event_count": len(tool_calls),
            "session_event_count": len(session_events),
            "event_types": [e.get("type") for e in session_events],
            "attempts": attempts,
        }

        # Persist isolated home config so effective_config resolves the provider.
        persisted = {k: v for k, v in cfg.items() if k != "home"}
        (home / "config.json").write_text(json.dumps(persisted, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
        # Phase 2: authenticated desktop HTTP API with real model (no tools).
        console = webui.ConsoleServer(home, work, config=cfg, token="deepseek-e2e-token",
                                      require_auth=True)
        port = console.start("127.0.0.1", 0)
        try:
            base_url = f"http://127.0.0.1:{port}/api/v1"
            payload = json.dumps({"text": "只回复 DEEPSEEK_HTTP_OK", "provider": "deepseek",
                                  "model": MODEL}).encode("utf-8")
            request = urllib.request.Request(
                base_url + "/chat", data=payload, method="POST",
                headers={"Content-Type": "application/json",
                         "X-Fish-Token": "deepseek-e2e-token"})
            try:
                with urllib.request.urlopen(request, timeout=180) as response:
                    status = response.status
                    body = json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                status = exc.code
                body = {"error": exc.read().decode("utf-8", errors="replace")[:500]}
            raw_reply = str(body.get("reply") or "")
            phase2 = {
                "status": status,
                "reply": raw_reply[:200],
                "error": body.get("error"),
                "session_id": body.get("session_id"),
                "contains_marker": "DEEPSEEK_HTTP_OK" in raw_reply,
            }
        finally:
            console.stop()

        ok = bool(phase1["reply"] and phase1["file_written"] and phase1["tool_event_count"] > 0
                  and phase2["contains_marker"])
        result = {
            "ok": ok,
            "model": MODEL,
            "base_url": BASE_URL,
            "elapsed_seconds": round(time.time() - started, 2),
            "phase1_core_tool_call": phase1,
            "phase2_http_chat": phase2,
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
