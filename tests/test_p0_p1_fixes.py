"""Regression tests for the P0/P1 review fixes.

Covers: compaction skip semantics, Windows import compatibility, provider
protocol dispatch (chat_completions / responses / anthropic_messages), retry,
streaming delta persistence, sandbox fixes, runtime reuse, token accounting,
multimodal image references, session turn serialization and subagent
concurrency/cancel/fork.
"""
from __future__ import annotations

import base64
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk"
    "YPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


def _make_server(handler_cls):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_port}"


class _BaseHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        return

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else "{}"
        return json.loads(raw or "{}")

    def _json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _sse(self, lines):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for line in lines:
            self.wfile.write((line + "\n").encode("utf-8"))
        self.wfile.flush()


class CompactionSkipTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()

    def test_auto_compaction_without_older_range_is_skipped_not_blocked(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider

        cfg = {"context_engine": "staged", "context_window": 300, "auto_compact_threshold": 0.5,
               "context_tail_ratio": 0.25, "min_tail_messages": 2, "provider": "mock",
               "model": "mock", "home": str(self.home), "repo_map_tokens": 0,
               "context_meter_v2": True}
        agent = FishAgent.create(cwd=str(self.work), config=cfg, home=str(self.home),
                                 provider=MockProvider([{"text": "answer"}]))
        try:
            agent.run("only a single long first message " + ("word " * 120))
        finally:
            agent.close()
        types_seen = [e.type for e in agent.events]
        self.assertNotIn("compaction_blocked", types_seen)
        self.assertNotIn("compaction", types_seen)

    def test_two_turn_history_compacts_with_staged_engine(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider

        cfg = {"context_engine": "staged", "context_window": 400, "auto_compact_threshold": 0.5,
               "min_tail_messages": 1, "context_tail_ratio": 0.05, "max_compactions_per_turn": 1,
               "provider": "mock", "model": "mock", "home": str(self.home),
               "repo_map_tokens": 0}
        provider = MockProvider([{"text": "first answer " * 30}, {"text": "E2E-SUMMARY"},
                                 {"text": "final"}])
        agent = FishAgent.create(cwd=str(self.work), config=cfg, home=str(self.home), provider=provider)
        try:
            agent.run("seed context " * 30)
            agent.run("long context " + ("word " * 200))
        finally:
            agent.close()
        compactions = [e for e in agent.events if e.type == "compaction"]
        self.assertTrue(compactions, [e.type for e in agent.events])
        self.assertEqual(compactions[0].data.get("engine"), "staged")


class WindowsCompatTests(unittest.TestCase):
    def test_modules_import_without_posix_only_modules(self):
        code = (
            "import builtins, importlib\n"
            "real = builtins.__import__\n"
            "def fake(name, *a, **k):\n"
            "    if name in ('fcntl', 'pty', 'termios'):\n"
            "        raise ImportError('simulated missing ' + name)\n"
            "    return real(name, *a, **k)\n"
            "builtins.__import__ = fake\n"
            "for mod in ('fish_harness.webui', 'fish_harness.desktop_api', "
            "'fish_harness.scheduler', 'fish_harness.terminals'):\n"
            "    importlib.import_module(mod)\n"
            "import fish_harness.terminals as terminals\n"
            "assert terminals.PTY_SUPPORTED is False\n"
            "try:\n"
            "    terminals.TerminalManager().create('.')\n"
            "except ValueError as exc:\n"
            "    assert 'not supported' in str(exc)\n"
            "else:\n"
            "    raise AssertionError('terminal create must fail on Windows')\n"
            "print('IMPORT_OK')\n"
        )
        env = dict(os.environ, PYTHONPATH=str(SRC))
        proc = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True,
                              text=True, timeout=60, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
        self.assertIn("IMPORT_OK", proc.stdout)

    def test_shell_argv_platform_branch(self):
        from fish_harness.platform_utils import shell_argv
        posix = shell_argv("echo hi", platform_name="posix")
        self.assertEqual(posix, ["/bin/sh", "-c", "echo hi"])
        windows = shell_argv("echo hi", platform_name="nt")
        self.assertEqual(windows[1:], ["/d", "/s", "/c", "echo hi"])
        self.assertTrue(windows[0].lower().endswith(("cmd.exe", "cmd")))

    def test_hooks_and_scheduler_use_platform_shell(self):
        hooks = (SRC / "fish_harness" / "hooks.py").read_text(encoding="utf-8")
        scheduler = (SRC / "fish_harness" / "scheduler.py").read_text(encoding="utf-8")
        builtin = (SRC / "fish_harness" / "builtin_tools.py").read_text(encoding="utf-8")
        self.assertIn("run_shell", hooks)
        self.assertIn("run_shell", scheduler)
        self.assertIn("run_shell", builtin)
        self.assertNotIn('"/bin/sh", "-c"', hooks)
        self.assertNotIn('["/bin/sh", "-c"', scheduler)


class ProviderProtocolTests(unittest.TestCase):
    def test_normalize_api_mode(self):
        from fish_harness.providers import normalize_api_mode
        self.assertEqual(normalize_api_mode("codex_responses"), "responses")
        self.assertEqual(normalize_api_mode("openai_chat"), "chat_completions")
        self.assertEqual(normalize_api_mode("anthropic"), "anthropic_messages")
        self.assertEqual(normalize_api_mode(""), "chat_completions")
        with self.assertRaises(ValueError):
            normalize_api_mode("carrier_pigeon")

    def test_chat_completions_stream_requests_usage_and_images(self):
        from fish_harness.providers import OpenAICompatProvider

        captured = {}
        png = pathlib.Path(tempfile.mkdtemp()) / "dot.png"
        png.write_bytes(PNG_BYTES)

        class Handler(_BaseHandler):
            def do_POST(self):
                captured["path"] = self.path
                captured["body"] = self._read_json()
                chunks = [
                    {"choices": [{"delta": {"content": "Hi"}}]},
                    {"choices": [{"delta": {"content": "!"}}]},
                    {"choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 2}},
                ]
                self._sse(["data: " + json.dumps(c) for c in chunks] + ["data: [DONE]"])

        server, url = _make_server(Handler)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(url, "k", "m", timeout=5)
        deltas = []
        response = provider.complete_stream(
            [{"role": "user", "content": [{"type": "text", "text": "look"},
                                          {"type": "image", "path": str(png)}]}],
            [], model="m", on_delta=deltas.append)
        self.assertEqual(captured["path"], "/chat/completions")
        body = captured["body"]
        self.assertEqual(body["stream_options"], {"include_usage": True})
        content = body["messages"][0]["content"]
        self.assertEqual(content[0]["type"], "text")
        self.assertEqual(content[1]["type"], "image_url")
        self.assertTrue(content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
        self.assertEqual(deltas, ["Hi", "!"])
        self.assertEqual(response.text, "Hi!")
        self.assertEqual(response.usage.get("prompt_tokens"), 9)

    def test_responses_api_non_stream_and_stream(self):
        from fish_harness.providers import OpenAICompatProvider

        captured = {}
        final_payload = {
            "id": "resp_1", "status": "completed",
            "output": [
                {"type": "message", "content": [{"type": "output_text", "text": "hello resp"}]},
                {"type": "function_call", "call_id": "call_9", "name": "read_file",
                 "arguments": "{\"path\": \"a.py\"}"},
            ],
            "usage": {"input_tokens": 10, "output_tokens": 5,
                      "input_tokens_details": {"cached_tokens": 3}},
        }

        class Handler(_BaseHandler):
            def do_POST(self):
                captured["path"] = self.path
                body = self._read_json()
                captured["body"] = body
                if body.get("stream"):
                    lines = [
                        "event: response.output_text.delta",
                        "data: " + json.dumps({"type": "response.output_text.delta", "delta": "Hel"}),
                        "",
                        "data: " + json.dumps({"type": "response.output_text.delta", "delta": "lo"}),
                        "",
                        "data: " + json.dumps({"type": "response.output_item.added",
                                               "item": {"type": "function_call", "id": "fc_1",
                                                        "call_id": "call_1", "name": "read_file"}}),
                        "",
                        "data: " + json.dumps({"type": "response.function_call_arguments.delta",
                                               "item_id": "fc_1", "delta": "{\"path\": \"b\"}"}),
                        "",
                        "data: " + json.dumps({"type": "response.completed",
                                               "response": {"usage": {"input_tokens": 4,
                                                                      "output_tokens": 2}}}),
                        "",
                    ]
                    self._sse(lines)
                else:
                    self._json(final_payload)

        server, url = _make_server(Handler)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(url, "k", "m", api_mode="codex_responses",
                                        reasoning_effort="high", timeout=5)
        response = provider.complete(
            [{"role": "system", "content": "sys"},
             {"role": "user", "content": "hi"},
             {"role": "assistant", "content": "",
              "tool_calls": [{"id": "c1", "name": "read_file", "arguments": {"path": "x"}}]},
             {"role": "tool", "tool_call_id": "c1", "content": "ok"}],
            [{"name": "read_file", "description": "read", "parameters": {"type": "object"}}],
            model="m")
        self.assertEqual(captured["path"], "/responses")
        body = captured["body"]
        self.assertEqual(body["instructions"], "sys")
        self.assertEqual(body["reasoning"], {"effort": "high"})
        self.assertEqual(body["tools"][0]["type"], "function")
        self.assertEqual(body["tools"][0]["name"], "read_file")
        self.assertEqual(body["input"][0]["role"], "user")
        self.assertTrue(any(i.get("type") == "function_call_output" for i in body["input"]))
        self.assertEqual(response.text, "hello resp")
        self.assertEqual(response.tool_calls[0].name, "read_file")
        self.assertEqual(response.tool_calls[0].arguments, {"path": "a.py"})
        self.assertEqual(response.finish_reason, "tool_calls")
        self.assertEqual(response.usage.get("prompt_tokens"), 10)
        self.assertEqual(response.usage["prompt_tokens_details"]["cached_tokens"], 3)

        deltas = []
        streamed = provider.complete_stream([{"role": "user", "content": "hi"}], [],
                                            model="m", on_delta=deltas.append)
        self.assertEqual(deltas, ["Hel", "lo"])
        self.assertEqual(streamed.text, "Hello")
        self.assertEqual(streamed.tool_calls[0].name, "read_file")
        self.assertEqual(streamed.tool_calls[0].arguments, {"path": "b"})
        self.assertEqual(streamed.usage.get("completion_tokens"), 2)

    def test_anthropic_messages_non_stream_and_stream(self):
        from fish_harness.providers import OpenAICompatProvider

        captured = {}

        class Handler(_BaseHandler):
            def do_POST(self):
                captured["path"] = self.path
                captured["headers"] = {key.lower(): value for key, value in self.headers.items()}
                body = self._read_json()
                captured["body"] = body
                if body.get("stream"):
                    lines = [
                        "event: message_start",
                        "data: " + json.dumps({"type": "message_start", "message": {
                            "usage": {"input_tokens": 7, "cache_read_input_tokens": 2}}}),
                        "",
                        "event: content_block_start",
                        "data: " + json.dumps({"type": "content_block_start", "index": 0,
                                               "content_block": {"type": "text", "text": ""}}),
                        "",
                        "data: " + json.dumps({"type": "content_block_delta", "index": 0,
                                               "delta": {"type": "text_delta", "text": "hi"}}),
                        "",
                        "event: content_block_start",
                        "data: " + json.dumps({"type": "content_block_start", "index": 1,
                                               "content_block": {"type": "tool_use", "id": "tu_1",
                                                                 "name": "read_file", "input": {}}}),
                        "",
                        "data: " + json.dumps({"type": "content_block_delta", "index": 1,
                                               "delta": {"type": "input_json_delta",
                                                         "partial_json": "{\"path\": \"z\"}"}}),
                        "",
                        "data: " + json.dumps({"type": "message_delta",
                                               "delta": {"stop_reason": "tool_use"},
                                               "usage": {"output_tokens": 3}}),
                        "",
                        "data: " + json.dumps({"type": "message_stop"}),
                        "",
                    ]
                    self._sse(lines)
                else:
                    self._json({
                        "content": [{"type": "text", "text": "hi anth"},
                                    {"type": "tool_use", "id": "tu_1", "name": "read_file",
                                     "input": {"path": "x"}}],
                        "stop_reason": "tool_use",
                        "usage": {"input_tokens": 7, "output_tokens": 3,
                                  "cache_read_input_tokens": 2},
                    })

        server, url = _make_server(Handler)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(url, "sk-ant-test", "claude-x",
                                        api_mode="anthropic_messages", timeout=5)
        response = provider.complete(
            [{"role": "system", "content": "sys"},
             {"role": "user", "content": "hello"},
             {"role": "assistant", "content": "",
              "tool_calls": [{"id": "t1", "name": "read_file", "arguments": {"path": "a"}}]},
             {"role": "tool", "tool_call_id": "t1", "content": "file body"}],
            [{"name": "read_file", "description": "read", "parameters": {"type": "object"}}],
            model="claude-x")
        self.assertEqual(captured["path"], "/v1/messages")
        self.assertEqual(captured["headers"].get("x-api-key"), "sk-ant-test")
        self.assertEqual(captured["headers"].get("anthropic-version"), "2023-06-01")
        body = captured["body"]
        self.assertEqual(body["system"], "sys")
        self.assertEqual(body["max_tokens"], 4096)
        self.assertEqual(body["tools"][0]["input_schema"], {"type": "object"})
        roles = [m["role"] for m in body["messages"]]
        self.assertEqual(roles, ["user", "assistant", "user"])
        self.assertEqual(body["messages"][1]["content"][0]["type"], "tool_use")
        self.assertEqual(body["messages"][2]["content"][0]["type"], "tool_result")
        self.assertEqual(response.text, "hi anth")
        self.assertEqual(response.tool_calls[0].arguments, {"path": "x"})
        self.assertEqual(response.finish_reason, "tool_calls")
        self.assertEqual(response.usage.get("prompt_tokens"), 7)
        self.assertEqual(response.usage["prompt_tokens_details"]["cached_tokens"], 2)

        deltas = []
        streamed = provider.complete_stream([{"role": "user", "content": "hi"}], [],
                                            model="claude-x", on_delta=deltas.append)
        self.assertEqual(deltas, ["hi"])
        self.assertEqual(streamed.tool_calls[0].name, "read_file")
        self.assertEqual(streamed.tool_calls[0].arguments, {"path": "z"})
        self.assertEqual(streamed.usage.get("prompt_tokens"), 7)
        self.assertEqual(streamed.usage.get("completion_tokens"), 3)

    def test_retry_on_429_honours_retry_after(self):
        from fish_harness.providers import OpenAICompatProvider

        calls = {"n": 0}

        class Handler(_BaseHandler):
            def do_POST(self):
                calls["n"] += 1
                self._read_json()
                if calls["n"] == 1:
                    body = b'{"error":"rate limited"}'
                    self.send_response(429)
                    self.send_header("Retry-After", "0")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self._json({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})

        server, url = _make_server(Handler)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        provider = OpenAICompatProvider(url, "k", "m", timeout=5, max_retries=2,
                                        retry_backoff=0.0)
        response = provider.complete([{"role": "user", "content": "hi"}], [], model="m")
        self.assertEqual(response.text, "ok")
        self.assertEqual(calls["n"], 2)

    def test_models_rejects_unsupported_api_mode(self):
        from fish_harness import models
        home = pathlib.Path(tempfile.mkdtemp())
        with self.assertRaises(ValueError):
            models.add_provider(home, "bad", base_url="https://example.com/v1",
                                api_mode="carrier_pigeon")
        entry = models.add_provider(home, "ok", base_url="https://example.com/v1",
                                    api_mode="anthropic_messages")
        self.assertEqual(entry["api_mode"], "anthropic_messages")
        spec = models.resolve_provider({"provider": "ok", "model": "m",
                                        "providers": {"ok": {"base_url": "https://example.com/v1",
                                                             "api_mode": "codex_responses"}}}, env={})
        self.assertEqual(spec.api_mode, "responses")


class StreamingPersistenceTests(unittest.TestCase):
    def test_delta_events_are_transient_not_persisted(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import MockProvider

        tmp = pathlib.Path(tempfile.mkdtemp())
        home = tmp / "home"
        work = tmp / "work"
        home.mkdir()
        work.mkdir()
        agent = FishAgent.create(
            cwd=str(work),
            config={"provider": "mock", "model": "mock", "stream_responses": True,
                    "home": str(home)},
            home=str(home), provider=MockProvider([{"text": "x" * 2000}]))
        try:
            agent.run("hi")
            persisted = [event.type for event in agent.thread.log.events]
            streamed = [event.type for event in agent.events]
        finally:
            agent.close()
        self.assertIn("assistant_delta", streamed)
        self.assertNotIn("assistant_delta", persisted)
        self.assertIn("assistant_message", persisted)


class SandboxFixTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.work = base / "work"
        self.outside = base / "outside"
        self.work.mkdir()
        self.outside.mkdir()

    def test_seatbelt_profile_allows_dev_null(self):
        from fish_harness.sandbox import SandboxPolicy, seatbelt_profile
        profile = seatbelt_profile(SandboxPolicy(writable=[str(self.work)]))
        self.assertIn('(literal "/dev/null")', profile)

    @unittest.skipIf(os.name == "nt", "POSIX shell redirection semantics")
    def test_shell_dev_null_under_sandbox_and_full_access_write(self):
        from fish_harness.builtin_tools import shell
        from fish_harness.permissions import PermissionEngine
        from fish_harness.tools import ToolContext

        tc = ToolContext(cwd=self.work, permissions=PermissionEngine("workspace-write", root=self.work))
        out, err = shell(tc, {"command": "echo ok >/dev/null && echo done"})
        self.assertFalse(err, out)
        self.assertIn("done", out)

        tc_full = ToolContext(cwd=self.work,
                              permissions=PermissionEngine("danger-full-access", root=self.work))
        target = self.outside / "probe.txt"
        out, err = shell(tc_full, {"command": f"echo written > {target}"})
        self.assertFalse(err, out)
        self.assertTrue(target.is_file())
        self.assertIn("written", target.read_text())

    def test_bwrap_argv_builder(self):
        from fish_harness import sandbox
        policy = sandbox.SandboxPolicy(writable=[str(self.work), "/tmp"], allow_network=False,
                                       denied_reads=[str(self.outside)])
        with mock.patch.object(sandbox, "platform_name", lambda: "linux"), \
                mock.patch.object(sandbox, "_bwrap_path", lambda: "/usr/bin/bwrap"):
            argv, enforced = sandbox.build_sandbox_command(["/bin/sh", "-c", "id"], policy,
                                                           str(self.work))
            self.assertTrue(enforced)
            self.assertTrue(sandbox.sandbox_available())
        self.assertEqual(argv[0], "/usr/bin/bwrap")
        self.assertIn("--unshare-net", argv)
        self.assertIn("--bind", argv)
        self.assertIn(str(self.work.resolve()), argv)
        self.assertIn("--tmpfs", argv)
        self.assertEqual(argv[-3:], ["/bin/sh", "-c", "id"])


class RuntimeReuseAndBusyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})

    def _call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api, runtime_cache
        runtime_cache.clear_runtime_cache()
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    def _wait(self, job_id, timeout=8.0):
        from fish_harness import desktop_api
        deadline = time.time() + timeout
        while time.time() < deadline:
            code, payload = desktop_api.dispatch(self.console, "GET", f"/runs/{job_id}", {}, {})
            if payload.get("status") != "running":
                return payload
            time.sleep(0.02)
        self.fail("job did not finish")

    def test_plugin_loads_once_across_turns_same_session(self):
        from fish_harness import desktop_api
        plugin = self.home / "plugins" / "counter"
        plugin.mkdir(parents=True)
        (plugin / "plugin.json").write_text(json.dumps({"name": "counter", "version": "0.1"}))
        (plugin / "__init__.py").write_text(
            "def register(ctx):\n"
            "    path = ctx.data_dir / 'loads.txt'\n"
            "    with path.open('a', encoding='utf-8') as fh:\n"
            "        fh.write('x\\n')\n")
        code, row = desktop_api.dispatch(self.console, "POST", "/sessions", {}, {"title": "reuse"})
        self.assertEqual(code, 201)
        sid = row["id"]
        for text in ("one", "two"):
            code, handle = desktop_api.dispatch(
                self.console, "POST", f"/sessions/{sid}/chat/stream", {}, {"text": text})
            self.assertEqual(code, 200)
            final = self._wait(handle["job_id"])
            self.assertEqual(final.get("status"), "completed", final)
        loads = (self.home / "plugin-data" / "counter" / "loads.txt").read_text().splitlines()
        self.assertEqual(len(loads), 1, loads)

    def test_second_turn_on_busy_session_gets_409(self):
        from fish_harness import desktop_api
        from fish_harness.session import SessionStore

        class BlockingProvider:
            def __init__(self):
                self.started = threading.Event()
                self.release = threading.Event()
                self.calls = 0

            def complete(self, messages, tools, model=None):
                from fish_harness.providers import ProviderResponse
                return ProviderResponse(text="done")

            def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None):
                from fish_harness.providers import ProviderResponse
                self.calls += 1
                if self.calls == 1:
                    self.started.set()
                    self.release.wait(3)
                return ProviderResponse(text="done")

        provider = BlockingProvider()
        sid = SessionStore(self.home / "sessions").create(cwd=str(self.work), model="mock").session_id
        code, row = desktop_api.dispatch(self.console, "POST", "/sessions", {}, {"title": "busy"})
        self.assertEqual(code, 201)
        sid = row["id"] if code == 201 else sid
        cfg = {"provider": "mock", "model": "mock", "home": str(self.home)}
        job_id = desktop_api._TURN_JOBS.start(self.console, self.home, cfg, "slow", sid,
                                              provider=provider)
        self.assertTrue(provider.started.wait(3))
        code, payload = desktop_api.dispatch(self.console, "POST", f"/sessions/{sid}/chat/stream",
                                             {}, {"text": "again"})
        self.assertEqual(code, 409, payload)
        code, payload = desktop_api.dispatch(self.console, "POST", f"/sessions/{sid}/chat",
                                             {}, {"text": "sync again"})
        self.assertEqual(code, 409, payload)
        provider.release.set()
        final = self._wait(job_id, timeout=6)
        self.assertIn(final.get("status"), ("completed", "aborted"))


class TokenAccountingTests(unittest.TestCase):
    def test_cjk_estimate_and_defaults(self):
        from fish_harness.compaction import estimate_tokens
        from fish_harness.config import DEFAULTS
        from fish_harness.loop import DEFAULT_CONFIG
        from fish_harness.types import Message
        text = "你好世界" * 50
        self.assertGreater(estimate_tokens([Message(role="user", content=text)]), len(text) // 2)
        self.assertTrue(DEFAULTS["context_meter_v2"])
        self.assertTrue(DEFAULT_CONFIG["context_meter_v2"])
        # loop-only keys were merged into the layered config defaults
        for key in ("max_steps", "context_index_enabled", "micro_compaction_enabled",
                    "ledger_reground_every", "native_compaction_margin"):
            self.assertIn(key, DEFAULTS)

    def test_fallback_estimate_includes_tool_schemas(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.loop import AgentLoop
        from fish_harness.thread import Thread
        from fish_harness.types import Message

        tmp = pathlib.Path(tempfile.mkdtemp())
        home = tmp / "home"
        work = tmp / "work"
        home.mkdir()
        work.mkdir()
        runtime = FishRuntime(work, config={"provider": "mock", "model": "mock",
                                            "home": str(home)}, home=home)
        log = runtime.sessions.create(cwd=str(work), model="mock")
        log.append("user_message", text="hi")
        builder = types.SimpleNamespace(render=lambda variables: "system prompt")
        loop = AgentLoop(runtime.kernel, runtime.provider_factory(), runtime.pipeline,
                         runtime.tool_ctx, builder,
                         config={"model": "mock", "context_meter_v2": False, "home": str(home)},
                         variables={})
        thread = Thread(runtime.kernel, log=log, engine=None, cwd=str(work))
        estimate = loop._estimate_prompt_tokens(thread)
        from fish_harness.context_meter import estimate_text_tokens
        without_schemas = 4 + 4 + estimate_text_tokens("system prompt")
        self.assertGreater(estimate, without_schemas)


class MultimodalReferenceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.work = base / "work"
        self.work.mkdir()
        self.png = self.work / "dot.png"
        self.png.write_bytes(PNG_BYTES)

    def test_attach_image_blocks_and_offload(self):
        from fish_harness.context_images import (attach_image_references,
                                                 prepare_messages_for_provider)

        messages = [{"role": "system", "content": "sys"},
                    {"role": "user", "content": "@image:dot.png\nwhat is this?"}]
        attached = attach_image_references(messages, self.work, {})
        content = attached[1]["content"]
        self.assertIsInstance(content, list)
        self.assertEqual(content[0], {"type": "text", "text": "what is this?"})
        self.assertEqual(content[1]["type"], "image")
        self.assertTrue(content[1]["path"].endswith("dot.png"))

        class TextOnly:
            supports_images = False
            max_images = 0

        class Vision:
            supports_images = True
            max_images = 2

        offloaded, report = prepare_messages_for_provider(attached, TextOnly(), {})
        self.assertEqual(report["offloaded"], 1)
        offloaded_blocks = offloaded[1]["content"]
        self.assertTrue(all(block.get("type") != "image" for block in offloaded_blocks))
        kept, report2 = prepare_messages_for_provider(attached, Vision(), {})
        self.assertEqual(report2["offloaded"], 0)
        self.assertEqual(kept[1]["content"][1]["type"], "image")

    def test_provider_serializes_image_blocks_for_three_modes(self):
        from fish_harness.providers import _anthropic_messages, _chat_messages, _responses_input

        messages = [{"role": "user", "content": [
            {"type": "text", "text": "look"},
            {"type": "image", "path": str(self.png)}]}]
        chat = _chat_messages(messages)
        self.assertEqual(chat[0]["content"][1]["type"], "image_url")
        self.assertTrue(chat[0]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,"))
        system, anthropic = _anthropic_messages(messages)
        self.assertEqual(anthropic[0]["content"][1]["type"], "image")
        self.assertEqual(anthropic[0]["content"][1]["source"]["type"], "base64")
        self.assertEqual(anthropic[0]["content"][1]["source"]["media_type"], "image/png")
        _sys, responses = _responses_input(messages)
        self.assertEqual(responses[0]["content"][1]["type"], "input_image")
        self.assertTrue(responses[0]["content"][1]["image_url"].startswith("data:image/png;base64,"))


    def test_loop_delivers_image_blocks_to_vision_provider(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import ProviderResponse

        class VisionProvider:
            supports_images = True
            max_images = 2
            name = "vision"

            def __init__(self):
                self.calls = []

            def complete(self, messages, tools, model=None):
                self.calls.append(messages)
                return ProviderResponse(text="seen")

        provider = VisionProvider()
        home = self.work / "home"
        home.mkdir()
        agent = FishAgent.create(cwd=str(self.work),
                                 config={"provider": "mock", "model": "mock",
                                         "provider_supports_images": True,
                                         "home": str(home)},
                                 home=str(home), provider=provider)
        try:
            agent.run("@image:dot.png\nwhat is this?")
        finally:
            agent.close()
        self.assertEqual(len(provider.calls), 1)
        user = [m for m in provider.calls[0] if m.get("role") == "user"][-1]
        self.assertIsInstance(user["content"], list)
        kinds = [block.get("type") for block in user["content"]]
        self.assertIn("image", kinds)
        image_block = [b for b in user["content"] if b.get("type") == "image"][0]
        self.assertTrue(image_block["path"].endswith("dot.png"))

    def test_loop_offloads_images_for_text_only_provider(self):
        from fish_harness.agent import FishAgent
        from fish_harness.providers import ProviderResponse

        class TextProvider:
            supports_images = False
            max_images = 0
            name = "text"

            def __init__(self):
                self.calls = []

            def complete(self, messages, tools, model=None):
                self.calls.append(messages)
                return ProviderResponse(text="ok")

        provider = TextProvider()
        home = self.work / "home"
        home.mkdir()
        agent = FishAgent.create(cwd=str(self.work),
                                 config={"provider": "mock", "model": "mock",
                                         "home": str(home)},
                                 home=str(home), provider=provider)
        try:
            agent.run("@image:dot.png\nlook")
        finally:
            agent.close()
        user = [m for m in provider.calls[0] if m.get("role") == "user"][-1]
        self.assertIsInstance(user["content"], list)
        self.assertTrue(all(b.get("type") == "text" for b in user["content"]))
        self.assertTrue(any("image offloaded" in b.get("text", "") for b in user["content"]))
        persisted = [e.type for e in agent.thread.log.events]
        self.assertIn("image_offload", persisted)


class HermesImportCompatTests(unittest.TestCase):
    def test_unknown_transport_falls_back_to_chat_completions(self):
        from fish_harness import hermes_import

        entry = hermes_import._normalize_provider("bedrock", {
            "base_url": "https://example.com/v1", "transport": "bedrock_converse",
            "models": ["m1"]})
        self.assertEqual(entry["api_mode"], "chat_completions")
        self.assertEqual(entry["transport"], "bedrock_converse")
        anth = hermes_import._normalize_provider("anthropic", {
            "base_url": "https://api.anthropic.com", "transport": "anthropic_messages"})
        self.assertEqual(anth["api_mode"], "anthropic_messages")


class SubagentFixTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()

    def _runtime(self, provider_factory):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import MockProvider

        runtime = FishRuntime(self.work, config={"provider": "mock", "model": "mock",
                                                 "home": str(self.home)}, home=self.home,
                              provider=MockProvider([{"text": "parent"}]))
        runtime.provider_factory = provider_factory
        return runtime

    def test_delegate_runs_tasks_concurrently(self):
        from fish_harness.providers import ProviderResponse
        from fish_harness.subagents import SubagentManager

        class SlowProvider:
            def complete(self, messages, tools, model=None):
                time.sleep(0.15)
                return ProviderResponse(text="child done")

        runtime = self._runtime(lambda: SlowProvider())
        manager = SubagentManager(runtime)
        started = time.time()
        results = manager.delegate([{"goal": f"task {i}"} for i in range(3)],
                                   parent_session_id=None)
        elapsed = time.time() - started
        self.assertEqual([r.status for r in results], ["completed"] * 3)
        self.assertLess(elapsed, 0.40, f"delegate appears sequential: {elapsed:.2f}s")
        runtime.mcp.close_all()

    def test_background_subagent_can_be_cancelled(self):
        from fish_harness.providers import ProviderResponse
        from fish_harness.subagents import SubagentManager

        class BlockingProvider:
            def complete(self, messages, tools, model=None):
                time.sleep(1.5)
                return ProviderResponse(text="late")

        runtime = self._runtime(lambda: BlockingProvider())
        manager = SubagentManager(runtime)
        handle = manager.spawn_async({"goal": "slow task", "timeout": 5})
        time.sleep(0.15)
        self.assertTrue(handle.cancel())
        result = handle.result(timeout=5)
        self.assertEqual(result.status, "cancelled")
        runtime.mcp.close_all()

    def test_fork_subagent_inherits_parent_history(self):
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        runtime = self._runtime(lambda: MockProvider([{"text": "child answer"}]))
        parent = runtime.sessions.create(cwd=str(self.work), model="mock")
        parent.append("user_message", text="PARENT-CONTEXT-MARKER")
        parent.append("assistant_message", text="parent reply")
        manager = SubagentManager(runtime)
        result = manager.run_sync({"goal": "inspect", "fork": True},
                                  parent_session_id=parent.session_id)
        self.assertEqual(result.status, "completed")
        child_log = runtime.sessions.open(result.session_id)
        self.assertNotEqual(result.session_id, parent.session_id)
        self.assertTrue(any("PARENT-CONTEXT-MARKER" in json.dumps(event.data, ensure_ascii=False)
                            for event in child_log.events))
        runtime.mcp.close_all()


class ToolHygieneTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.work = base / "work"
        self.outside = base / "outside"
        self.work.mkdir()
        self.outside.mkdir()
        (self.outside / "secret.txt").write_text("outside-only-content\n")

    def test_glob_and_grep_path_hygiene(self):
        from fish_harness.builtin_tools import glob_tool, grep_tool
        from fish_harness.tools import ToolContext

        tc = ToolContext(cwd=self.work)
        with self.assertRaises(ValueError):
            glob_tool(tc, {"pattern": "../*"})
        with self.assertRaises(ValueError):
            glob_tool(tc, {"pattern": "/etc/host*"})
        hits = grep_tool(tc, {"pattern": "outside-only-content",
                              "path": str(self.outside / "secret.txt")})
        self.assertIn("outside-only-content", hits)

    def test_artifact_spill_file_is_private(self):
        import stat
        from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
        from fish_harness.kernel import Context

        registry = ToolRegistry()
        registry.register({"name": "big", "read_only": True,
                           "handler": lambda tc, args: "B" * 5000})
        artifacts = self.work / "artifacts"
        ctx = ToolContext(cwd=self.work, config={"spill_tool_outputs": True,
                                                 "artifact_threshold_chars": 100,
                                                 "artifact_dir": str(artifacts)})
        pipeline = ToolPipeline(Context(), registry, ctx)
        call = types.SimpleNamespace(id="c1", name="big", arguments={})
        outcome = pipeline.run(ctx, call)
        self.assertIn("output saved to", outcome.content)
        files = list(artifacts.glob("*.txt"))
        self.assertEqual(len(files), 1)
        if os.name != "nt":
            mode = stat.S_IMODE(files[0].stat().st_mode)
            self.assertEqual(mode & 0o077, 0, oct(mode))


if __name__ == "__main__":
    unittest.main()
