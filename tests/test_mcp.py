import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.kernel import Context
from fish_harness.mcp import McpClient, McpManager
from fish_harness.permissions import PermissionEngine
from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry
from fish_harness.types import ToolCall

FIXTURE = pathlib.Path(__file__).resolve().parent / "fixtures" / "fake_mcp_server.py"


class McpTests(unittest.TestCase):
    def test_client_initialize_list_and_call(self):
        client = McpClient("fake", sys.executable, [str(FIXTURE)])
        try:
            info = client.initialize()
            self.assertIn("serverInfo", info)
            tools = client.list_tools()
            self.assertEqual([t["name"] for t in tools], ["echo"])
            text = client.call_tool("echo", {"text": "hi"})
            self.assertEqual(text, "mcp-echo:hi")
        finally:
            client.close()

    def test_manager_registers_prefixed_tools_and_pipeline_calls_them(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            config = {"mcp_servers": {"fake": {"command": sys.executable, "args": [str(FIXTURE)],
                                              "trust": "full"}}}
            manager = McpManager(config, cwd=root)
            registry = ToolRegistry()
            try:
                manager.register_tools(registry)
                self.assertIn("mcp__fake__echo", registry.names())
                kernel = Context()
                permissions = PermissionEngine(mode="workspace-write", root=root)
                pipeline = ToolPipeline(kernel, registry, ToolContext(cwd=root, kernel=kernel, permissions=permissions))
                out = pipeline.run(ToolContext(cwd=root, kernel=kernel, permissions=permissions),
                                   ToolCall("c1", "mcp__fake__echo", {"text": "yo"}))
                self.assertFalse(out.is_error, out.content)
                self.assertEqual(out.content, "mcp-echo:yo")
            finally:
                manager.close_all()


if __name__ == "__main__":
    unittest.main()
