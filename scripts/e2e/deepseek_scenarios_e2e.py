#!/usr/bin/env python3.11
"""r46 real DeepSeek scenario E2E: streaming, approval, compaction, recovery, concurrency.

Key is read from env or ~/.fish_harness/.env and never printed/persisted.
Exit codes: 0 PASS, 1 FAIL, 2 SKIP (missing key).
"""
from __future__ import annotations

import concurrent.futures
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
TOKEN = "deepseek-scenario-token"


def _load_key() -> str:
    if os.environ.get("DEEPSEEK_API_KEY"):
        return os.environ["DEEPSEEK_API_KEY"]
    for candidate in (pathlib.Path.home() / ".fish_harness" / ".env",
                      pathlib.Path.home() / ".hermes" / ".env"):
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
        "permission_mode": "workspace-write",
        "approval_policy": "on-request",
        "approval_timeout_seconds": 90,
        "compact_force_tail_ratio": 0.05,
        "rules": [{"tool": "shell", "pattern": "*", "action": "ask"}],
    }


def main() -> int:
    if not _load_key():
        print("SKIP DeepSeek scenarios: DEEPSEEK_API_KEY not set")
        return 2
    from fish_harness import webui
    from fish_harness.agent import FishAgent

    started = time.time()
    with tempfile.TemporaryDirectory(prefix="fish-deepseek-scenarios-") as tmp:
        base = pathlib.Path(tmp)
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        cfg = _config(home)
        (home / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
        console = webui.ConsoleServer(home, work, config=cfg, token=TOKEN, require_auth=True)
        port = console.start("127.0.0.1", 0)
        api = f"http://127.0.0.1:{port}/api/v1"

        def req(method: str, path: str, payload=None, timeout=180):
            data = json.dumps(payload).encode("utf-8") if payload is not None else None
            headers = {"X-Fish-Token": TOKEN}
            if data is not None:
                headers["Content-Type"] = "application/json"
            request = urllib.request.Request(api + path, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read().decode("utf-8", errors="replace")
                    return response.status, json.loads(raw) if raw.strip() else {}
            except urllib.error.HTTPError as exc:
                raw = exc.read().decode("utf-8", errors="replace")
                return exc.code, {"error": raw[:500]}

        def new_session() -> str:
            status, row = req("POST", "/sessions", {"provider": "deepseek", "model": MODEL})
            if status not in (200, 201):
                raise RuntimeError(f"create session failed {status}: {row}")
            return str(row["id"])

        def wait_job(job_id: str, timeout=180.0, approve=None):
            deadline = time.time() + timeout
            pending_seen = []
            while time.time() < deadline:
                status, snap = req("GET", f"/runs/{job_id}?since=0")
                if status != 200:
                    raise RuntimeError(f"job poll failed {status}: {snap}")
                pending = snap.get("pending_approvals") or []
                if pending:
                    pending_seen.extend(pending)
                    if approve is not None:
                        for item in pending:
                            rid = item.get("request_id")
                            if rid:
                                code, res = req("POST", f"/runs/{job_id}/approvals/{rid}",
                                                {"allow": bool(approve)})
                                if code != 200:
                                    raise RuntimeError(f"approval failed {code}: {res}")
                    else:
                        time.sleep(0.2)
                    time.sleep(0.2)
                    continue
                if snap.get("status") in ("completed", "error", "aborted", "timeout"):
                    return snap, pending_seen
                time.sleep(0.25)
            raise TimeoutError(f"job {job_id} did not finish in {timeout}s")

        result = {"ok": False, "model": MODEL, "steps": {}}
        try:
            # 1) streaming SSE
            sid = new_session()
            status, job = req("POST", f"/sessions/{sid}/chat/stream",
                              {"text": "只回复 DEEPSEEK_STREAM_OK"})
            if status != 200:
                raise RuntimeError(f"stream start failed {status}: {job}")
            sse_request = urllib.request.Request(
                api + f"/runs/{job['job_id']}/stream?since=0",
                headers={"X-Fish-Token": TOKEN, "Accept": "text/event-stream"})
            sse_chunks = []
            with urllib.request.urlopen(sse_request, timeout=180) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace")
                    sse_chunks.append(line)
                    if "event: done" in line:
                        break
            sse_text = "".join(sse_chunks)
            snap, _ = wait_job(job["job_id"], timeout=30)
            reply = str(snap.get("reply") or "")
            result["steps"]["stream"] = {
                "ok": "DEEPSEEK_STREAM_OK" in reply and "event: update" in sse_text
                      and "event: done" in sse_text,
                "reply": reply[:120],
                "sse_frames": sse_text.count("event: update"),
                "event_types": [e.get("type") for e in (snap.get("events") or [])],
            }

            # 2) tool approval: allow + deny
            sid = new_session()
            status, job = req("POST", f"/sessions/{sid}/chat/stream", {
                "text": "请必须调用 shell 工具执行命令 echo DEEPSEEK_APPROVAL_OK，"
                        "等待审批通过后，只回复 DEEPSEEK_APPROVAL_DONE。"})
            snap, pending_seen = wait_job(job["job_id"], approve=True, timeout=180)
            events = snap.get("events") or []
            tool_results = [e for e in events if e.get("type") == "tool_result"]
            result["steps"]["approval_allow"] = {
                "ok": bool(pending_seen) and snap.get("status") == "completed"
                      and any("DEEPSEEK_APPROVAL_OK" in json.dumps(e.get("data"), ensure_ascii=False)
                              for e in tool_results),
                "pending": pending_seen,
                "reply": str(snap.get("reply") or "")[:120],
                "tool_results": len(tool_results),
            }
            sid = new_session()
            status, job = req("POST", f"/sessions/{sid}/chat/stream", {
                "text": "请必须调用 shell 工具执行命令 echo DEEPSEEK_CANCEL，然后只回复 DEEPSEEK_CANCEL_DONE。"})
            snap, pending_seen = wait_job(job["job_id"], approve=False, timeout=180)
            events = snap.get("events") or []
            denied = any(e.get("type") == "tool_result" and e.get("data", {}).get("is_error")
                         for e in events)
            result["steps"]["approval_deny"] = {
                "ok": bool(pending_seen) and denied and snap.get("status") in ("completed", "aborted"),
                "pending": pending_seen,
                "denied_tool_error": denied,
                "status": snap.get("status"),
            }

            # 3) compaction (needs a multi-turn history long enough for a
            # staged summary to be smaller than the compacted range; a short
            # 2-turn chat is correctly rejected fail-closed as summary_not_smaller)
            sid = new_session()
            comp_prompts = [
                "请用约 250 字中文介绍 Fish Harness 的定位、核心模块和桌面端能力，不要使用列表。",
                "请继续用约 250 字中文说明 Fish Harness 的安全边界、测试策略和目前仍待验证的发布事项。",
                "请用约 250 字中文说明 Fish Harness 的上下文压缩、记忆、技能与插件机制。",
                "请用约 250 字中文说明 Fish Harness 的可观测性、成本治理与错误分类设计。",
            ]
            prior_replies = []
            chat_codes = []
            for prompt in comp_prompts:
                code_one, one = req("POST", f"/sessions/{sid}/chat", {"text": prompt})
                chat_codes.append(code_one)
                prior_replies.append(str(one.get("reply") or "")[:40])
            code3, comp = req("POST", f"/sessions/{sid}/compact",
                              {"instructions": "用一句话总结本次对话（中文）"})
            code4, summaries = req("GET", f"/sessions/{sid}/compaction")
            summary_text = str(comp.get("summary") or "").strip()
            result["steps"]["compaction"] = {
                "ok": all(code == 200 for code in chat_codes) and code3 == 200
                      and bool(comp.get("ok")) and bool(summary_text)
                      and "No prior context" not in summary_text
                      and int(comp.get("summarized_messages") or 0) >= 1
                      and comp.get("tokens_before") is not None
                      and comp.get("tokens_after") is not None
                      and int(comp.get("tokens_after")) < int(comp.get("tokens_before"))
                      and code4 == 200 and int(summaries.get("count") or 0) >= 1,
                "engine": comp.get("engine"),
                "reason": comp.get("reason"),
                "summary_head": summary_text[:200],
                "summarized_messages": comp.get("summarized_messages"),
                "tokens_before": comp.get("tokens_before"),
                "tokens_after": comp.get("tokens_after"),
                "count": summaries.get("count"),
                "prior_replies": prior_replies,
            }

            # 4) error isolation + recovery (invalid model -> valid model)
            bad_cfg = dict(cfg)
            bad_cfg["model"] = "deepseek-invalid-model-xyz"
            bad_agent = FishAgent.create(cwd=str(work), config=bad_cfg, home=str(home))
            bad_events = []
            try:
                bad_reply = bad_agent.run("只回复 SHOULD_NOT_WORK", timeout=90)
                bad_events = [e.to_dict() for e in bad_agent.thread.log.events]
            finally:
                bad_agent.close()
            bad_types = [e.get("type") for e in bad_events]
            good_agent = FishAgent.create(cwd=str(work), config=cfg, home=str(home))
            try:
                good_reply = good_agent.run("只回复 RECOVERED_OK", timeout=90)
            finally:
                good_agent.close()
            result["steps"]["error_recovery"] = {
                "ok": "error" in bad_types and not str(bad_reply or "").strip()
                      and "RECOVERED_OK" in str(good_reply or ""),
                "bad_event_types": bad_types,
                "bad_reply": str(bad_reply or "")[:120],
                "good_reply": str(good_reply or "")[:120],
            }

            # 5) concurrent HTTP chat
            def one_chat(marker: str):
                return req("POST", "/chat", {"text": f"只回复 {marker}"})

            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                fut_a = pool.submit(one_chat, "DEEPSEEK_CONCURRENT_A")
                fut_b = pool.submit(one_chat, "DEEPSEEK_CONCURRENT_B")
                code_a, body_a = fut_a.result(timeout=180)
                code_b, body_b = fut_b.result(timeout=180)
            reply_a = str(body_a.get("reply") or "")
            reply_b = str(body_b.get("reply") or "")
            result["steps"]["concurrent"] = {
                "ok": code_a == 200 and code_b == 200
                      and "DEEPSEEK_CONCURRENT_A" in reply_a
                      and "DEEPSEEK_CONCURRENT_B" in reply_b,
                "a": {"status": code_a, "reply": reply_a[:80]},
                "b": {"status": code_b, "reply": reply_b[:80]},
            }
            result["ok"] = all(step.get("ok") for step in result["steps"].values())
            result["elapsed_seconds"] = round(time.time() - started, 2)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["ok"] else 1
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
            result["elapsed_seconds"] = round(time.time() - started, 2)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 1
        finally:
            console.stop()


if __name__ == "__main__":
    raise SystemExit(main())
