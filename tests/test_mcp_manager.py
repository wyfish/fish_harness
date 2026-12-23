"""T15: MCP manager (config-driven, filters, HTTP+stdio, failure isolation, CLI) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness import mcp  # noqa: E402

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


class McpManagerTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_sanitize_tool_name(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "sanitize_tool_name missing")
        self.assertEqual(mcp.sanitize_tool_name("my server", "tool.name"),
                         "mcp__my_server__tool_name")
        long_name = mcp.sanitize_tool_name("server", "x" * 80)
        self.assertLessEqual(len(long_name), 64)
        self.assertTrue(long_name.startswith("mcp__server__"))
        self.assertEqual(long_name, mcp.sanitize_tool_name("server", "x" * 80))

    def test_config_driven_enabled_and_filters(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "manager extensions missing")
        from fish_harness.tools import ToolRegistry
        config = {"mcp_servers": {
            "fake": {"command": sys.executable, "args": [str(FIXTURE)], "enabled": True,
                     "tools": {"include": ["echo"]}, "trust": "full"},
            "off": {"command": sys.executable, "args": [str(FIXTURE)], "enabled": False},
        }}
        manager = mcp.McpManager(config, cwd=str(self.project))
        registry = ToolRegistry()
        try:
            manager.register_tools(registry)
            self.assertIn("mcp__fake__echo", registry.names())
            self.assertFalse(any(name.startswith("mcp__off__") for name in registry.names()))
            self.assertEqual(registry.get("mcp__fake__echo").toolset, "mcp-fake")
            self.assertEqual(manager.errors, {})
        finally:
            manager.close_all()
        config2 = {"mcp_servers": {
            "fake": {"command": sys.executable, "args": [str(FIXTURE)],
                     "tools": {"exclude": ["echo"]}}}}
        manager2 = mcp.McpManager(config2, cwd=str(self.project))
        registry2 = ToolRegistry()
        try:
            manager2.register_tools(registry2)
            self.assertEqual(registry2.names(), [])
        finally:
            manager2.close_all()

    def test_failure_isolation_and_test_server(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "manager extensions missing")
        from fish_harness.tools import ToolRegistry
        config = {"mcp_servers": {
            "bad": {"command": "/nonexistent/fish-binary"},
            "fake": {"command": sys.executable, "args": [str(FIXTURE)]},
        }}
        manager = mcp.McpManager(config, cwd=str(self.project))
        registry = ToolRegistry()
        try:
            manager.register_tools(registry)
            self.assertIn("mcp__fake__echo", registry.names())
            self.assertIn("bad", manager.errors)
            result = manager.test_server("fake")
            self.assertTrue(result["ok"])
            self.assertEqual(result["tools"], ["echo"])
            bad = manager.test_server("bad")
            self.assertFalse(bad["ok"])
            self.assertTrue(bad["error"])
        finally:
            manager.close_all()

    def test_http_mcp_client_and_registration(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "manager extensions missing")
        seen_headers = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                return

            def do_POST(self):  # noqa: N802
                seen_headers.update({k.lower(): v for k, v in self.headers.items()})
                length = int(self.headers.get("Content-Length") or 0)
                request = json.loads(self.rfile.read(length) or b"{}")
                method = request.get("method")
                request_id = request.get("id")
                if request_id is None:
                    self.send_response(202)
                    self.end_headers()
                    return
                if method == "initialize":
                    result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                              "serverInfo": {"name": "fake-http"}}
                elif method == "tools/list":
                    result = {"tools": [{"name": "echo", "description": "http echo",
                                         "inputSchema": {"type": "object", "properties": {}}}]}
                elif method == "tools/call":
                    text = (request.get("params") or {}).get("arguments", {}).get("text", "")
                    result = {"content": [{"type": "text", "text": f"mcp-http:{text}"}],
                              "isError": False}
                else:
                    result = {}
                body = json.dumps({"jsonrpc": "2.0", "id": request_id, "result": result}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        from fish_harness.tools import ToolRegistry
        config = {"mcp_servers": {"remote": {"url": f"http://127.0.0.1:{port}/mcp",
                                             "trust": "full",
                                             "headers": {"Authorization": "Bearer token-x"}}}}
        manager = mcp.McpManager(config, cwd=str(self.project))
        registry = ToolRegistry()
        try:
            manager.register_tools(registry)
            self.assertIn("mcp__remote__echo", registry.names())
            self.assertEqual(seen_headers.get("authorization"), "Bearer token-x")
            tool = registry.get("mcp__remote__echo")
            self.assertEqual(tool.handler(None, {"text": "hi"}), "mcp-http:hi")
        finally:
            manager.close_all()
            server.shutdown()
            server.server_close()

    def test_runtime_agent_mcp_toolset_keeps_only_mcp(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "manager extensions missing")
        from fish_harness.agent import FishRuntime
        from fish_harness.agents import AgentStore
        from fish_harness.config import load_config
        AgentStore(self.home).create("mcp-only", toolsets=["mcp"])
        config = load_config(self.project, home=self.home, env={})
        config["mcp_servers"] = {"fake": {"command": sys.executable, "args": [str(FIXTURE)]}}
        runtime = FishRuntime(self.project, config=config, home=self.home, provider=None,
                              agent="mcp-only")
        try:
            runtime.ensure_mcp_ready()
            names = runtime.registry.names()
            self.assertIn("mcp__fake__echo", names)
            self.assertNotIn("read_file", names)
        finally:
            runtime.mcp.close_all()

    def test_cli_mcp_commands(self):
        self.assertTrue(hasattr(mcp, "sanitize_tool_name"), "manager extensions missing")
        from fish_harness import cli, settings
        base_args = ["--home", str(self.home), "--cwd", str(self.project)]
        self.assertEqual(cli.main(["mcp", "add", "fake", "--command", sys.executable,
                                   "--arg", str(FIXTURE)] + base_args), 0)
        servers = settings.load_home_config(self.home)["mcp_servers"]
        self.assertEqual(servers["fake"]["command"], sys.executable)
        self.assertEqual(servers["fake"]["args"], [str(FIXTURE)])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["mcp", "list", "--json"] + base_args), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows["servers"][0]["name"], "fake")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["mcp", "test", "fake", "--json"] + base_args), 0)
        result = json.loads(out.getvalue())
        self.assertTrue(result["ok"])
        self.assertEqual(result["tools"], ["echo"])
        self.assertEqual(cli.main(["mcp", "disable", "fake"] + base_args), 0)
        self.assertFalse(settings.load_home_config(self.home)["mcp_servers"]["fake"]["enabled"])
        self.assertEqual(cli.main(["mcp", "enable", "fake"] + base_args), 0)
        self.assertTrue(settings.load_home_config(self.home)["mcp_servers"]["fake"]["enabled"])
        self.assertEqual(cli.main(["mcp", "rm", "fake"] + base_args), 0)
        self.assertNotIn("fake", settings.load_home_config(self.home).get("mcp_servers", {}))


if __name__ == "__main__":
    unittest.main()
