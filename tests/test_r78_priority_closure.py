"""r78: priority-gap closure tests (provider transport/cache/thinking, MCP lazy/pool/
logs/oauth/resources, hooks policy, web console auth, structured subagents, bench/eval).
"""
from __future__ import annotations

import importlib.util
import json
import os
import pathlib
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness import mcp  # noqa: E402
from fish_harness.hooks import HookRunner  # noqa: E402
from fish_harness.provider_transport import HttpTransport  # noqa: E402
from fish_harness.providers import OpenAICompatProvider  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


def _http(url: str, method: str = "GET", payload=None, headers: dict | None = None,
          timeout: float = 8):
    data = None
    req_headers = dict(headers or {})
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    request = urllib.request.Request(url, data=data, method=method, headers=req_headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", "replace")


class _RecordingServer(ThreadingHTTPServer):
    daemon_threads = True


class ProviderTransportTests(unittest.TestCase):
    def _serve(self, handler_cls):
        server = _RecordingServer(("127.0.0.1", 0), handler_cls)
        server.connections = 0
        server.bodies = []
        server.paths = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server, f"http://127.0.0.1:{server.server_address[1]}"

    def test_keepalive_reuses_single_connection_for_sequential_calls(self):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def setup(self):
                super().setup()
                self.server.connections += 1

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                self.server.bodies.append(self.rfile.read(length))
                body = json.dumps({"choices": [{"message": {"content": "ok"},
                                                "finish_reason": "stop"}],
                                   "usage": {"prompt_tokens": 1, "completion_tokens": 1}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server, base = self._serve(Handler)
        provider = OpenAICompatProvider(base + "/v1", "sk-test", "m", api_mode="chat_completions")
        try:
            self.assertEqual(provider.complete([{"role": "user", "content": "a"}], []).text, "ok")
            self.assertEqual(provider.complete([{"role": "user", "content": "b"}], []).text, "ok")
        finally:
            provider.close()
        self.assertEqual(len(server.bodies), 2)
        self.assertEqual(server.connections, 1, "keep-alive connection was not reused")

    def test_explicit_proxy_is_used_for_provider_requests(self):
        class ProxyHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                self.server.bodies.append(self.rfile.read(length))
                self.server.paths.append(self.path)
                body = json.dumps({"choices": [{"message": {"content": "proxied"},
                                                "finish_reason": "stop"}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        proxy, proxy_base = self._serve(ProxyHandler)
        provider = OpenAICompatProvider("http://upstream.invalid/v1", "sk", "m",
                                        api_mode="chat_completions", proxy=proxy_base)
        try:
            response = provider.complete([{"role": "user", "content": "hi"}], [])
        finally:
            provider.close()
        self.assertEqual(response.text, "proxied")
        self.assertEqual(proxy.paths, ["http://upstream.invalid/v1/chat/completions"])
        self.assertGreaterEqual(len(proxy.bodies), 1)

    def test_anthropic_prompt_cache_breakpoints_and_thinking_budget(self):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                self.server.bodies.append(json.loads(self.rfile.read(length).decode("utf-8")))
                body = json.dumps({"content": [{"type": "text", "text": "hi"}],
                                   "usage": {"input_tokens": 5, "output_tokens": 1},
                                   "stop_reason": "end_turn"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server, base = self._serve(Handler)
        provider = OpenAICompatProvider(base, "sk-ant", "claude-test", api_mode="anthropic_messages",
                                        prompt_cache=True, thinking_budget_tokens=2048,
                                        max_tokens=1024)
        messages = [{"role": "system", "content": "system rules"},
                    {"role": "user", "content": "hello"}]
        tools = [{"name": "read_file", "description": "read", "parameters": {"type": "object"}}]
        try:
            provider.complete(messages, tools)
        finally:
            provider.close()
        body = server.bodies[0]
        self.assertEqual(body["system"][0]["cache_control"], {"type": "ephemeral"})
        self.assertEqual(body["tools"][-1]["cache_control"], {"type": "ephemeral"})
        last_block = body["messages"][-1]["content"][-1]
        self.assertEqual(last_block["cache_control"], {"type": "ephemeral"})
        self.assertEqual(body["thinking"], {"type": "enabled", "budget_tokens": 2048})
        self.assertGreaterEqual(body["max_tokens"], 2048 + 1024)
        self.assertNotIn("temperature", body)

    def test_anthropic_reasoning_effort_maps_to_thinking_budget(self):
        provider = OpenAICompatProvider("http://127.0.0.1:9", "sk", "claude-test",
                                        api_mode="anthropic_messages", reasoning_effort="high",
                                        max_tokens=1000)
        body = provider._anthropic_body([{"role": "user", "content": "x"}], [], "claude-test", False)
        self.assertEqual(body["thinking"]["budget_tokens"], 4096)
        self.assertGreater(body["max_tokens"], 4096)
        self.assertNotIn("temperature", body)

    def test_responses_prompt_cache_key_is_sent(self):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                self.server.bodies.append(json.loads(self.rfile.read(length).decode("utf-8")))
                body = json.dumps({"output": [{"type": "message", "content": [
                    {"type": "output_text", "text": "ok"}]}],
                    "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server, base = self._serve(Handler)
        provider = OpenAICompatProvider(base, "sk", "m", api_mode="responses",
                                        prompt_cache=True, prompt_cache_key="conv-123")
        try:
            provider.complete([{"role": "user", "content": "hi"}], [])
        finally:
            provider.close()
        self.assertEqual(server.bodies[0]["prompt_cache_key"], "conv-123")

    def test_config_defaults_include_transport_flags(self):
        from fish_harness.config import DEFAULTS
        for key in ("prompt_cache", "prompt_cache_key", "provider_proxy", "thinking_budget_tokens"):
            self.assertIn(key, DEFAULTS)


class McpLazyPoolTests(unittest.TestCase):
    def setUp(self):
        mcp.close_pool()
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        mcp.close_pool()
        self._tmp.cleanup()

    def test_runtime_mcp_is_lazy_and_refcounted_across_runtimes(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider

        cfg = load_config(self.project, home=self.home, env={})
        cfg["mcp_servers"] = {"fake": {"command": sys.executable, "args": [str(FIXTURE)]}}
        runtime = FishRuntime(self.project, dict(cfg), self.home, provider=MockProvider([]))
        runtime2 = FishRuntime(self.project, dict(cfg), self.home, provider=MockProvider([]))
        try:
            self.assertNotIn("mcp__fake__echo", runtime.registry.names())
            self.assertEqual(mcp.pool_stats(), {"entries": 0, "refs": 0})
            runtime.ensure_mcp_ready()
            self.assertIn("mcp__fake__echo", runtime.registry.names())
            self.assertEqual(mcp.pool_stats(), {"entries": 1, "refs": 1})
            runtime2.ensure_mcp_ready()
            self.assertEqual(mcp.pool_stats(), {"entries": 1, "refs": 2})
            runtime.mcp.close_all()
            self.assertEqual(mcp.pool_stats(), {"entries": 1, "refs": 1})
            runtime2.mcp.close_all()
            self.assertEqual(mcp.pool_stats(), {"entries": 0, "refs": 0})
        finally:
            runtime.mcp.close_all()
            runtime2.mcp.close_all()

    def test_mcp_stderr_is_logged_and_redacted(self):
        from fish_harness.mcp_logs import McpLogStore
        from fish_harness.tools import ToolRegistry

        log_store = McpLogStore(self.home)
        manager = mcp.McpManager({"mcp_servers": {"fake": {
            "command": sys.executable, "args": [str(FIXTURE), "--stderr"], "timeout": 10}}},
            cwd=str(self.project), log_store=log_store, home=self.home)
        try:
            manager.register_tools(ToolRegistry())
            deadline = time.time() + 5
            found = []
            while time.time() < deadline and not found:
                found = [row for row in log_store.recent(limit=100, server="fake")
                         if row.get("kind") == "stderr"]
                if not found:
                    time.sleep(0.05)
            self.assertTrue(found, "mcp stderr was not logged")
            detail = str(found[0].get("detail") or "")
            self.assertNotIn("secret-stderr-token", detail)
            self.assertIn("[redacted]", detail)
        finally:
            manager.close_all()

    def test_mcp_resources_and_prompts_via_desktop_api(self):
        from fish_harness import settings, webui
        servers = {"fake": {"command": sys.executable, "args": [str(FIXTURE)],
                            "enabled": True, "trust": "full"}}
        settings.save_home_config(self.home, {"mcp_servers": servers})
        console = webui.ConsoleServer(self.home, self.project,
                                      config={"provider": "echo", "model": "echo",
                                              "mcp_servers": servers},
                                      token="tok-mcp", require_auth=True)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}/api/v1/mcp/fake"
        headers = {"X-Fish-Token": "tok-mcp"}
        try:
            code, _, raw = _http(base + "/resources", headers=headers)
            self.assertEqual(code, 200, raw)
            self.assertTrue(json.loads(raw)["ok"], raw)
            code, _, raw = _http(base + "/resources/read", "POST",
                                 {"uri": "file:///demo.txt"}, headers=headers)
            self.assertEqual(code, 200, raw)
            self.assertIn("demo.txt", raw)
            code, _, raw = _http(base + "/prompts", headers=headers)
            self.assertEqual(code, 200, raw)
            self.assertTrue(json.loads(raw)["ok"], raw)
            code, _, raw = _http(base + "/prompts/get", "POST",
                                 {"name": "greet", "arguments": {"who": "api"}}, headers=headers)
            self.assertEqual(code, 200, raw)
            self.assertIn("hello api", raw)
        finally:
            console.stop()

    def test_mcp_resources_and_prompts(self):
        manager = mcp.McpManager({"mcp_servers": {"fake": {
            "command": sys.executable, "args": [str(FIXTURE)]}}},
            cwd=str(self.project), home=self.home)
        resources = manager.server_resources("fake")
        self.assertTrue(resources["ok"], resources)
        self.assertEqual(resources["resources"][0]["uri"], "file:///demo.txt")
        read = manager.read_resource("fake", "file:///demo.txt")
        self.assertTrue(read["ok"], read)
        self.assertIn("resource:file:///demo.txt", json.dumps(read["result"]))
        prompts = manager.server_prompts("fake")
        self.assertTrue(prompts["ok"], prompts)
        self.assertEqual(prompts["prompts"][0]["name"], "greet")
        got = manager.get_prompt("fake", "greet", {"who": "fish"})
        self.assertTrue(got["ok"], got)
        self.assertIn("hello fish", json.dumps(got["result"]))
        self.assertEqual(mcp.MCP_PROTOCOL_VERSION, "2025-06-18")


class McpOAuthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _token_server(self):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                fields = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
                flat = {key: values[0] for key, values in fields.items()}
                self.server.forms.append(flat)
                if flat.get("grant_type") == "authorization_code" and flat.get("code") != "good-code":
                    body = json.dumps({"error": "invalid_grant"}).encode()
                    self.send_response(400)
                else:
                    body = json.dumps({"access_token": "access-1" if flat.get("grant_type") == "authorization_code"
                                       else "access-refreshed",
                                       "refresh_token": "refresh-1",
                                       "expires_in": 3600, "token_type": "Bearer"}).encode()
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = _RecordingServer(("127.0.0.1", 0), Handler)
        server.forms = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        return server, f"http://127.0.0.1:{server.server_address[1]}"

    def test_pkce_authorization_and_refresh_flow(self):
        from fish_harness.mcp_oauth import OAuthTokenManager

        server, base = self._token_server()
        manager = OAuthTokenManager("srv", {
            "authorization_endpoint": base + "/authorize",
            "token_endpoint": base + "/token",
            "client_id": "client-1", "client_secret": "secret-1",
            "scopes": ["mcp:tools"], "redirect_uri": "http://127.0.0.1/callback"},
            self.home)
        started = manager.authorization_url()
        auth_url = urllib.parse.urlsplit(started["authorization_url"])
        params = urllib.parse.parse_qs(auth_url.query)
        self.assertEqual(params["response_type"], ["code"])
        self.assertEqual(params["code_challenge_method"], ["S256"])
        self.assertEqual(params["client_id"], ["client-1"])
        self.assertEqual(params["state"], [started["state"]])
        token = manager.complete_authorization("good-code", started["state"])
        self.assertEqual(token["access_token"], "access-1")
        form = server.forms[-1]
        self.assertEqual(form["grant_type"], "authorization_code")
        self.assertEqual(form["code"], "good-code")
        self.assertTrue(form.get("code_verifier"))
        self.assertEqual(manager.token(), "access-1")
        token_file = self.home / "mcp_oauth.json"
        self.assertTrue(token_file.is_file())
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(token_file.stat().st_mode), 0o600)
        # Expire access token -> refresh_token grant.
        stored = manager.store.get("srv")
        stored["expires_at"] = 0
        manager.store.set("srv", stored)
        self.assertEqual(manager.token(), "access-refreshed")
        self.assertEqual(server.forms[-1]["grant_type"], "refresh_token")
        with self.assertRaises(Exception):
            manager.complete_authorization("good-code", "wrong-state")

    def test_http_mcp_client_refreshes_on_401(self):
        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                self.server.auths.append(self.headers.get("Authorization"))
                if self.headers.get("Authorization") != "Bearer good-token":
                    body = json.dumps({"error": "unauthorized"}).encode()
                    self.send_response(401)
                else:
                    body = json.dumps({"jsonrpc": "2.0", "id": payload.get("id"),
                                       "result": {"tools": [{"name": "echo"}]}}).encode()
                    self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = _RecordingServer(("127.0.0.1", 0), Handler)
        server.auths = []
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.shutdown)
        self.addCleanup(server.server_close)
        url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
        calls = []

        def provider(force_refresh=False):
            calls.append(bool(force_refresh))
            return "good-token" if force_refresh else "stale-token"

        client = mcp.HttpMcpClient("srv", url, token_provider=provider)
        tools = client.request("tools/list", {})
        self.assertEqual(tools.get("tools", [{}])[0].get("name"), "echo")
        self.assertEqual(calls, [False, True])
        self.assertEqual(server.auths, ["Bearer stale-token", "Bearer good-token"])


class HooksPolicyTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.marker = self.base / "hook-ran.txt"
        self.script = self.base / "hook.py"
        self.script.write_text(
            "import pathlib, sys\npathlib.Path(sys.argv[1]).write_text('ran', encoding='utf-8')\n",
            encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def _cmd(self):
        return f'{sys.executable} "{self.script}" "{self.marker}"'

    def test_matcher_filters_command_hooks(self):
        runner = HookRunner({"hooks": [
            {"event": "pre_tool_use", "command": self._cmd(), "matcher": "shell"}]},
            cwd=self.project)
        runner.run("pre_tool_use", {"tool": "read_file", "args": {"path": "x"}})
        self.assertFalse(self.marker.exists())
        runner.run("pre_tool_use", {"tool": "shell", "args": {"command": "ls"}})
        self.assertTrue(self.marker.exists())
        self.marker.unlink()
        runner2 = HookRunner({"hooks": [
            {"event": "pre_tool_use", "command": self._cmd(),
             "matcher": {"tool": "^shell$", "command": "echo"}}]}, cwd=self.project)
        runner2.run("pre_tool_use", {"tool": "shell", "args": {"command": "rm -rf /"}})
        self.assertFalse(self.marker.exists())
        runner2.run("pre_tool_use", {"tool": "shell", "args": {"command": "echo hi"}})
        self.assertTrue(self.marker.exists())

    def test_failure_policy_warn_block_ignore_and_override(self):
        failing = f'{sys.executable} -c "import sys; sys.exit(3)"'
        warn = HookRunner({"hooks": [{"event": "stop", "command": failing}]}, cwd=self.project)
        result = warn.run("stop", {"text": "x"})
        self.assertFalse(result.blocked)
        self.assertIn("hook error", result.reason)
        blocked = HookRunner({"hooks": [{"event": "stop", "command": failing,
                                         "on_error": "block"}]}, cwd=self.project)
        result = blocked.run("stop", {"text": "x"})
        self.assertTrue(result.blocked)
        self.assertIn("hook error", result.reason)
        global_block = HookRunner({"hook_failure_policy": "block",
                                   "hooks": [{"event": "stop", "command": failing}]},
                                  cwd=self.project)
        self.assertTrue(global_block.run("stop", {"text": "x"}).blocked)
        ignored = HookRunner({"hooks": [{"event": "stop", "command": failing,
                                         "on_error": "ignore"}]}, cwd=self.project)
        result = ignored.run("stop", {"text": "x"})
        self.assertFalse(result.blocked)
        self.assertEqual(result.reason, "")


class ConsoleAuthTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_query_token_rejected_and_cookie_login_works(self):
        from fish_harness import webui
        console = webui.ConsoleServer(self.home, self.project,
                                      config={"provider": "echo", "model": "echo"},
                                      token="tok-secure", require_auth=True)
        port = console.start("127.0.0.1", 0)
        base = f"http://127.0.0.1:{port}"
        try:
            code, _, body = _http(base + "/")
            self.assertEqual(code, 200)
            self.assertIn("Sign in", body)
            self.assertNotIn("/api/overview", body)
            code, _, _ = _http(base + "/api/overview?token=tok-secure")
            self.assertEqual(code, 401)
            code, _, _ = _http(base + "/login", "POST", {"token": "wrong"})
            self.assertEqual(code, 401)
            code, headers, _ = _http(base + "/login", "POST", {"token": "tok-secure"})
            self.assertEqual(code, 200)
            set_cookie = headers.get("Set-Cookie") or ""
            self.assertIn("HttpOnly", set_cookie)
            self.assertIn("SameSite=Strict", set_cookie)
            self.assertNotIn("tok-secure", set_cookie)
            cookie = set_cookie.split(";", 1)[0]
            code, _, raw = _http(base + "/api/overview", headers={"Cookie": cookie})
            self.assertEqual(code, 200, raw)
            self.assertEqual(json.loads(raw)["model"], "echo")
            code, _, html = _http(base + "/", headers={"Cookie": cookie})
            self.assertEqual(code, 200)
            self.assertIn("/api/chat", html)
            self.assertNotIn("Sign in", html)
            code, _, _ = _http(base + "/api/overview",
                               headers={"Cookie": "fish_console_session=forged"})
            self.assertEqual(code, 401)
        finally:
            console.stop()


class StructuredSubagentTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_parse_structured_result(self):
        from fish_harness.subagents import parse_structured_result, strip_structured_blocks
        text = ('Did the work.\n```json\n{"summary":"done","files":["a.py"],"decisions":["d"],'
                '"todos":["t"],"verification":["v"]}\n```')
        parsed = parse_structured_result(text)
        self.assertEqual(parsed["summary"], "done")
        self.assertEqual(parsed["files"], ["a.py"])
        self.assertEqual(strip_structured_blocks(text), "Did the work.")
        self.assertEqual(parse_structured_result("plain text"), {})

    def test_delegate_returns_structured_fields_and_legacy_text_still_works(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        from fish_harness.providers import MockProvider
        from fish_harness.subagents import SubagentManager

        runtime = FishRuntime(self.project, load_config(self.project, home=self.home, env={}),
                              self.home, provider=MockProvider([]))
        reply = ('Implemented.\n```json\n{"summary":"structured done","files":["x.py"],'
                 '"decisions":["use pool"],"todos":["benchmark"],"verification":["655 tests ok"]}\n```')
        runtime.provider_factory = lambda: MockProvider([{"text": reply}])
        manager = SubagentManager(runtime)
        try:
            result = manager.run_sync({"goal": "structured task", "timeout": 15})
            self.assertEqual(result.status, "completed")
            self.assertEqual(result.summary, "structured done")
            self.assertEqual(result.files, ["x.py"])
            self.assertEqual(result.decisions, ["use pool"])
            self.assertEqual(result.todos, ["benchmark"])
            self.assertEqual(result.verification, ["655 tests ok"])
            tool = runtime.registry.get("delegate_task")
            runtime.provider_factory = lambda: MockProvider([{"text": "legacy plain summary"}])
            out = json.loads(tool.handler(runtime.tool_ctx, {"tasks": [{"goal": "legacy", "timeout": 15}]}))
            self.assertEqual(out[0]["summary"], "legacy plain summary")
            self.assertEqual(out[0]["files"], [])
        finally:
            runtime.mcp.close_all()


class BenchAndTokenEvalTests(unittest.TestCase):
    def test_token_meter_compare_math(self):
        path = ROOT / "scripts" / "token_meter_eval.py"
        spec = importlib.util.spec_from_file_location("fish_token_meter_eval", path)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        row = module.compare(150, 100)
        self.assertEqual(row["error"], 0.5)
        self.assertFalse(row["within"])
        self.assertTrue(module.compare(105, 100)["within"])
        self.assertFalse(module.compare(0, 0)["within"])

        class Fake:
            model = "fake"

            def complete(self, messages, tools):
                class Response:
                    usage = {"prompt_tokens": 100}
                return Response()

        result = module.evaluate(Fake(), type("Meter", (), {
            "measure": lambda self, *args, **kwargs: {"surface_tokens": 104}})(),
            cases=[("c", [])], max_error=0.15)
        self.assertTrue(result["passed"], result)

    def test_bench_quick_run(self):
        path = ROOT / "scripts" / "bench.py"
        spec = importlib.util.spec_from_file_location("fish_bench", path)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        latency = module.bench_turn_latency(turns=1)
        self.assertEqual(latency["turns"], 1)
        growth = module.bench_jsonl_growth(chars=600)
        self.assertTrue(growth["passed"], growth)
        self.assertEqual(growth["delta_events_persisted"], 0)
        compaction, ok = module.bench_compaction_quality(rounds=2)
        self.assertTrue(ok, compaction)


if __name__ == "__main__":
    unittest.main()
