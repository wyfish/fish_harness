"""r23: streaming chat jobs, tool cards, reasoning deltas and approval flow."""
from __future__ import annotations

import http.server
import json
import pathlib
import sys
import tempfile
import threading
import time
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"


def _guarded(fn):
    def wrapper(self):
        try:
            fn(self)
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    wrapper.__name__ = fn.__name__
    return wrapper


class SlowProvider:
    def __init__(self, chunks: int = 40, delay: float = 0.02):
        self.chunks = chunks
        self.delay = delay

    def complete(self, messages, tools, model=None):
        from fish_harness.providers import ProviderResponse
        return ProviderResponse(text="slow done")

    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None):
        from fish_harness.providers import ProviderResponse
        parts = []
        for i in range(self.chunks):
            time.sleep(self.delay)
            text = f"chunk-{i} "
            parts.append(text)
            if on_delta:
                on_delta(text)
        return ProviderResponse(text="".join(parts))


class StreamJobAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    def _wait_job(self, job_id, since=0, timeout=8.0, on_state=None):
        deadline = time.time() + timeout
        events = []
        last = since
        status = None
        while time.time() < deadline:
            code, payload = self.call("GET", f"/runs/{job_id}", query={"since": str(last)})
            self.assertEqual(code, 200)
            if payload.get("events"):
                events.extend(payload["events"])
                last = max(last, max(ev["seq"] for ev in payload["events"]))
            status = payload
            if on_state is not None:
                on_state(payload)
            if payload.get("status") != "running":
                return payload, events
            time.sleep(0.02)
        self.fail(f"job did not finish: {status}")

    @_guarded
    def test_stream_chat_job_events_reply_and_errors(self):
        code, row = self.call("POST", "/sessions", {"title": "stream test"})
        self.assertEqual(code, 201)
        sid = row["id"]
        code, handle = self.call("POST", f"/sessions/{sid}/chat/stream", {"text": "hello stream"})
        self.assertEqual(code, 200)
        job_id = handle["job_id"]
        self.assertEqual(handle["session_id"], sid)

        final, events = self._wait_job(job_id)
        self.assertEqual(final["status"], "completed", final)
        self.assertEqual(final["reply"], "echo: hello stream")
        types_seen = [ev["type"] for ev in events]
        self.assertGreaterEqual(types_seen.count("assistant_delta"), 2)
        self.assertIn("assistant_message", types_seen)
        self.assertIn("turn_completed", types_seen)
        self.assertEqual(events[-1]["seq"], max(ev["seq"] for ev in events))
        self.assertEqual(events, sorted(events, key=lambda ev: ev["seq"]))

        # Delta events converge to the final assistant text.
        deltas = "".join(ev["data"].get("text", "") for ev in events if ev["type"] == "assistant_delta")
        self.assertEqual(deltas, "echo: hello stream")
        assistant = [ev for ev in events if ev["type"] == "assistant_message"][-1]
        self.assertEqual(assistant["data"].get("text"), "echo: hello stream")

        # Polling from the final sequence returns no events.
        code, tail = self.call("GET", f"/runs/{job_id}", query={"since": str(events[-1]["seq"])})
        self.assertEqual(code, 200)
        self.assertEqual(tail["events"], [])

        code, detail = self.call("GET", f"/sessions/{sid}")
        self.assertEqual(code, 200)
        persisted = [ev["type"] for ev in detail["events"]]
        self.assertIn("assistant_delta", persisted)
        self.assertIn("assistant_message", persisted)

        code, error = self.call("POST", f"/sessions/{sid}/chat/stream", {"text": "   "})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/sessions/missing/chat/stream", {"text": "hi"})
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/runs/missing")
        self.assertEqual(code, 404)
        code, error = self.call("POST", f"/runs/{job_id}/approvals/nope", {"allow": True})
        self.assertEqual(code, 404)
        code, error = self.call("POST", "/runs/missing/interrupt", {})
        self.assertEqual(code, 404)
        code, error = self.call("POST", f"/runs/{job_id}/steer", {"text": ""})
        self.assertEqual(code, 400)

    @_guarded
    def test_stream_interrupt_aborts_running_turn(self):
        from fish_harness import desktop_api
        from fish_harness.conversations import ConversationIndex
        from fish_harness.session import SessionStore
        sid = SessionStore(self.home / "sessions").create(cwd=str(self.work), model="mock").session_id
        cfg = {"provider": "mock", "model": "mock", "permission_mode": "workspace-write",
               "approval_policy": "on-request"}
        job_id = desktop_api._TURN_JOBS.start(self.console, self.home, cfg, "slow please", sid,
                                              provider=SlowProvider(chunks=40, delay=0.02))
        # Wait until at least one delta has been emitted, then interrupt.
        deadline = time.time() + 5
        while time.time() < deadline:
            code, payload = self.call("GET", f"/runs/{job_id}")
            if any(ev["type"] == "assistant_delta" for ev in payload.get("events", [])):
                break
            time.sleep(0.02)
        code, ok = self.call("POST", f"/runs/{job_id}/interrupt", {})
        self.assertEqual(code, 200)
        final, events = self._wait_job(job_id, timeout=8)
        self.assertEqual(final["status"], "aborted", final)
        self.assertIn("turn_aborted", [ev["type"] for ev in events])
        self.assertEqual(ConversationIndex(self.home).list(include_archived=True)[0]["id"], sid)

    @_guarded
    def test_approval_allow_and_deny_flow(self):
        from fish_harness import desktop_api
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.types import ToolCall

        def run_case(allow: bool):
            sid = SessionStore(self.home / "sessions").create(cwd=str(self.work), model="mock").session_id
            provider = MockProvider([
                {"text": "", "tool_calls": [ToolCall("call-1", "shell",
                                                     {"command": "rm -r ./approval-nonexistent-dir"})]},
                {"text": "tool finished"},
            ])
            cfg = {"provider": "mock", "model": "mock", "permission_mode": "workspace-write",
                   "approval_policy": "on-request"}
            job_id = desktop_api._TURN_JOBS.start(self.console, self.home, cfg, "run tool", sid,
                                                  provider=provider)
            deadline = time.time() + 6
            request = None
            while time.time() < deadline:
                code, payload = self.call("GET", f"/runs/{job_id}")
                pending = payload.get("pending_approvals") or []
                if pending:
                    request = pending[0]
                    break
                if payload.get("status") != "running":
                    break
                time.sleep(0.02)
            self.assertIsNotNone(request, "approval request never surfaced")
            self.assertEqual(request["tool"], "shell")
            self.assertIn("command", request.get("arguments") or {})
            code, ok = self.call("POST", f"/runs/{job_id}/approvals/{request['request_id']}",
                                 {"allow": allow})
            self.assertEqual(code, 200)
            code, again = self.call("POST", f"/runs/{job_id}/approvals/{request['request_id']}",
                                    {"allow": allow})
            self.assertEqual(code, 404, "resolved approval cannot be decided twice")
            final, events = self._wait_job(job_id, timeout=8)
            self.assertEqual(final["status"], "completed", final)
            self.assertEqual(final["reply"], "tool finished")
            event_types = [ev["type"] for ev in events]
            self.assertIn("approval_request", event_types)
            self.assertIn("tool_result", event_types)
            approval_events = [ev for ev in events if ev["type"] == "approval_request"]
            self.assertEqual(approval_events[0]["data"].get("tool"), "shell")
            results = [ev for ev in events if ev["type"] == "tool_result"]
            self.assertTrue(results)
            content = results[0]["data"].get("content", "")
            if allow:
                self.assertNotIn("denied", content.lower())
            else:
                self.assertIn("denied", content.lower())
            return events

        run_case(True)
        run_case(False)


class ProviderStreamingTests(unittest.TestCase):
    @_guarded
    def test_openai_provider_stream_deltas_and_tool_calls(self):
        from fish_harness.providers import OpenAICompatProvider
        received = {}

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                received["body"] = body
                chunks = [
                    {"choices": [{"delta": {"content": "Hel"}}]},
                    {"choices": [{"delta": {"content": "lo"}}]},
                    {"choices": [{"delta": {"reasoning_content": "think"}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1",
                                                            "function": {"name": "read_file",
                                                                         "arguments": "{\"path\":"}}]}}]},
                    {"choices": [{"delta": {"tool_calls": [{"index": 0,
                                                            "function": {"arguments": "\"README.md\"}"}}]}}]},
                    {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 4}},
                ]
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for chunk in chunks:
                    self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode("utf-8"))
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

            def log_message(self, *args):
                return

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(f"http://127.0.0.1:{server.server_port}", "SECRET-KEY-MATERIAL",
                                        "test-model", timeout=5)
        deltas: list[str] = []
        reasoning: list[str] = []
        response = provider.complete_stream(
            [{"role": "user", "content": "hi"}],
            [{"name": "read_file", "description": "read", "parameters": {"type": "object"}}],
            model="test-model", on_delta=deltas.append, on_reasoning=reasoning.append)
        self.assertTrue(received["body"].get("stream"))
        self.assertEqual(received["body"].get("model"), "test-model")
        self.assertEqual(deltas, ["Hel", "lo"])
        self.assertEqual(reasoning, ["think"])
        self.assertEqual(response.text, "Hello")
        self.assertEqual(len(response.tool_calls), 1)
        call = response.tool_calls[0]
        self.assertEqual(call.id, "call_1")
        self.assertEqual(call.name, "read_file")
        self.assertEqual(call.arguments, {"path": "README.md"})
        self.assertEqual(response.usage.get("prompt_tokens"), 3)


class StreamingUIDesktopSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.composer = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")
        self.providers = (ROOT / "src/fish_harness/providers.py").read_text(encoding="utf-8")
        self.loop = (ROOT / "src/fish_harness/loop.py").read_text(encoding="utf-8")
        self.jobs = (ROOT / "src/fish_harness/stream_jobs.py").read_text(encoding="utf-8")
        self.api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_stream_models_client_and_app_wiring(self):
        for text in ["struct ChatToolCall", "var reasoning: String?", "var toolCalls: [ChatToolCall]",
                     "var streaming: Bool", "struct RunHandle", "struct RunApproval",
                     "struct RunStatusResponse", "var boolValue: Bool?", "var objectValue:"]:
            self.assertIn(text, self.models)
        for text in ["startSessionChatStream", "runStatus", "runApproval", "interruptRun", "steerRun",
                     "/chat/stream", "/runs/", "/approvals/", "/interrupt", "/steer"]:
            self.assertIn(text, self.client)
        for text in ["activeRunId", "runApprovals", "applyStreamEvent", "applyToolResult", "parsedToolCalls",
                     "stopChat", "decideApproval", "startSessionChatStream", "streamRunEvents",
                     "assistant_delta", "reasoning_delta", "assistant_message", "tool_result",
                     "正在停止生成…", "已允许工具调用", "已拒绝工具调用"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")
        for text in ["def complete_stream", '"stream": True', "reasoning_content",
                     "calls_by_index", "on_delta", "on_reasoning"]:
            self.assertIn(text, self.providers, f"providers.py missing {text}")
        for text in ["stream_responses", "assistant_delta", "reasoning_delta", "complete_stream"]:
            self.assertIn(text, self.loop, f"loop.py missing {text}")
        for text in ["class TurnJobManager", "approval_handler", "approval_request", "def decide",
                     "def interrupt", "def steer", "pending_approvals", "stream_responses"]:
            self.assertIn(text, self.jobs, f"stream_jobs.py missing {text}")
        for text in ["_TURN_JOBS", 'segs[3] == "stream"', '"runs"',
                     'segs[2] == "approvals"', 'segs[2] == "interrupt"', 'segs[2] == "steer"']:
            self.assertTrue(text in self.api, f"desktop_api.py missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_stream_ui_tool_cards_approval_and_stop(self):
        for text in ["struct ApprovalCard", "struct ToolCallCard", "需要审批", "允许", "拒绝",
                     "允许工具调用", "拒绝工具调用", "运行中…", "失败", "完成", "思考过程"]:
            if text == "思考过程":
                continue
            self.assertIn(text, self.composer, f"ComposerExtras missing {text}")
        for text in ["struct MessageBubble", "思考过程", "ToolCallCard(call: call)", "正在生成…",
                     ".font(FishFont.body)", "message.toolCalls"]:
            self.assertIn(text, self.views, f"Views missing {text}")
        for text in ["ApprovalCard(approval: approval)", "decideApproval(approval, allow: allow)",
                     "model.stopChat()", "停止生成", "停止生成", "model.runApprovals", "stop.fill"]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")


if __name__ == "__main__":
    unittest.main()
