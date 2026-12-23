"""r26: MCP toolsets, tool filters and activity logs."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"
FIXTURE = ROOT / "tests" / "fixtures" / "fake_mcp_server.py"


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


class McpToolsAndLogsTests(unittest.TestCase):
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

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_mcp_toolset_discovery_filters_and_logs(self):
        from fish_harness.mcp_logs import McpLogStore

        code, created = self.call("POST", "/mcp", {
            "name": "fake", "command": sys.executable, "args": [str(FIXTURE)],
            "trust": "full",
        })
        self.assertEqual(code, 201, created)
        code, payload = self.call("GET", "/mcp")
        self.assertEqual(code, 200)
        servers = {item["name"]: item for item in payload["servers"]}
        self.assertIn("fake", servers)
        self.assertEqual(servers["fake"].get("tool_filter"), {"include": None, "exclude": []})

        code, tools = self.call("GET", "/mcp/fake/tools")
        self.assertEqual(code, 200, tools)
        self.assertTrue(tools["ok"])
        self.assertEqual(tools["count"], 1)
        self.assertEqual(tools["allowed"], 1)
        self.assertEqual(tools["tools"][0]["name"], "echo")
        self.assertTrue(tools["tools"][0]["allowed"])
        self.assertIn("description", tools["tools"][0])

        # Include filter that blocks echo.
        code, updated = self.call("POST", "/mcp/fake/tools", {"include": ["nope*"]})
        self.assertEqual(code, 200, updated)
        self.assertEqual(updated["tool_filter"]["include"], ["nope*"])
        code, tools = self.call("GET", "/mcp/fake/tools")
        self.assertTrue(tools["ok"])
        self.assertFalse(tools["tools"][0]["allowed"])
        self.assertEqual(tools["allowed"], 0)
        code, payload = self.call("GET", "/mcp")
        fake = [item for item in payload["servers"] if item["name"] == "fake"][0]
        self.assertEqual(fake["tool_filter"]["include"], ["nope*"])

        # Clear include, exclude echo instead.
        code, updated = self.call("POST", "/mcp/fake/tools", {"include": None, "exclude": ["ec*"]})
        self.assertEqual(code, 200)
        self.assertIsNone(updated["tool_filter"]["include"])
        self.assertEqual(updated["tool_filter"]["exclude"], ["ec*"])
        code, tools = self.call("GET", "/mcp/fake/tools")
        self.assertFalse(tools["tools"][0]["allowed"])

        # Remove filters again.
        code, updated = self.call("POST", "/mcp/fake/tools", {"include": None, "exclude": []})
        self.assertEqual(code, 200)
        code, tools = self.call("GET", "/mcp/fake/tools")
        self.assertTrue(tools["tools"][0]["allowed"])

        # Connection test records a log entry.
        code, result = self.call("POST", "/mcp/fake/test")
        self.assertEqual(code, 200)
        self.assertTrue(result["ok"])
        self.assertEqual(result["tools"], ["echo"])

        # Invalid filters / unknown servers.
        code, error = self.call("POST", "/mcp/fake/tools", {"include": "not-a-list"})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/mcp/fake/tools", {"exclude": "not-a-list"})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/mcp/missing/tools")
        self.assertEqual(code, 404)
        code, error = self.call("POST", "/mcp/missing/tools", {"include": []})
        self.assertEqual(code, 404)
        code, error = self.call("POST", "/mcp", {"name": "bad", "command": sys.executable,
                                                 "tools_include": "nope"})
        self.assertEqual(code, 400)

        # Activity log includes add/tools/test/filter events, newest first.
        code, logs = self.call("GET", "/mcp/logs", query={"limit": "50"})
        self.assertEqual(code, 200)
        kinds = [entry["kind"] for entry in logs["logs"]]
        for expected in ("server_added", "tools_listed", "tool_filter_updated", "test"):
            self.assertIn(expected, kinds)
        self.assertEqual(logs["logs"][0]["kind"], "test")
        self.assertEqual(logs["logs"][0]["server"], "fake")
        self.assertTrue(logs["logs"][0]["ok"])
        self.assertEqual(logs["logs"][0]["count"], 1)
        code, filtered = self.call("GET", "/mcp/logs", query={"server": "fake", "limit": "2"})
        self.assertEqual(code, 200)
        self.assertEqual(len(filtered["logs"]), 2)
        self.assertTrue(all(item["server"] == "fake" for item in filtered["logs"]))
        code, other = self.call("GET", "/mcp/logs", query={"server": "other"})
        self.assertEqual(other["logs"], [])
        code, invalid = self.call("GET", "/mcp/logs", query={"limit": "abc"})
        self.assertEqual(code, 200)

        # Runtime tool call is logged with duration and result detail.
        from fish_harness.kernel import Context
        from fish_harness.mcp import McpManager
        from fish_harness.permissions import PermissionEngine
        from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
        from fish_harness.types import ToolCall

        store = McpLogStore(self.home)
        manager = McpManager({"mcp_servers": {"fake": {
            "command": sys.executable, "args": [str(FIXTURE)], "trust": "full"}}},
            cwd=self.work, log_store=store)
        registry = ToolRegistry()
        try:
            manager.register_tools(registry)
            kernel = Context()
            permissions = PermissionEngine(mode="workspace-write", root=self.work)
            tools_ctx = ToolContext(cwd=self.work, kernel=kernel, permissions=permissions)
            pipeline = ToolPipeline(kernel, registry, tools_ctx)
            out = pipeline.run(tools_ctx, ToolCall("c1", "mcp__fake__echo", {"text": "r26"}))
            self.assertFalse(out.is_error, out.content)
            self.assertEqual(out.content, "mcp-echo:r26")
        finally:
            manager.close_all()
        rows = store.recent(limit=10)
        calls = [row for row in rows if row["kind"] == "tool_call"]
        self.assertTrue(calls)
        self.assertEqual(calls[0]["tool"], "echo")
        self.assertTrue(calls[0]["ok"])
        self.assertIsNotNone(calls[0]["duration_ms"])
        self.assertIn("mcp-echo:r26", calls[0]["detail"] or "")

        # Redaction: bearer/token/key material is never persisted.
        store.append("test", "secret-server", ok=False,
                     error="Authorization: Bearer SECRET-KEY-MATERIAL token=SECRET-KEY-MATERIAL")
        leaked = store.recent(limit=1)[0]
        self.assertNotIn("SECRET-KEY-MATERIAL", leaked["error"] or "")
        self.assertIn("[redacted]", leaked["error"] or "")

        code, closed = self.call("DELETE", "/mcp/fake")
        self.assertEqual(code, 200)
        code, logs = self.call("GET", "/mcp/logs", query={"server": "fake", "limit": "1"})
        self.assertEqual(logs["logs"][0]["kind"], "server_removed")


class McpToolsSourceTests(unittest.TestCase):
    def setUp(self):
        self.mcp = (ROOT / "src/fish_harness/mcp.py").read_text(encoding="utf-8")
        self.logs = (ROOT / "src/fish_harness/mcp_logs.py").read_text(encoding="utf-8")
        self.api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")
        self.agent = (ROOT / "src/fish_harness/agent.py").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
