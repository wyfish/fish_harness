import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.builtin_tools import register_builtin_tools
from fish_harness.kernel import Context
from fish_harness.permissions import PermissionEngine
from fish_harness.tools import ToolContext, ToolDenied, ToolPipeline, ToolRegistry
from fish_harness.types import ToolCall


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "notes.txt").write_text("alpha\nbeta\ngamma\n")
        self.kernel = Context()
        self.registry = ToolRegistry()
        self.registry.register({
            "name": "echo", "description": "echo text",
            "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
            "handler": lambda tc, args: args["text"],
            "read_only": True,
        })
        self.registry.register({
            "name": "boom", "description": "raises",
            "parameters": {"type": "object", "properties": {}},
            "handler": lambda tc, args: (_ for _ in ()).throw(RuntimeError("kaput")),
        })
        self.permissions = PermissionEngine(mode="workspace-write", root=self.root)
        self.ctx = ToolContext(cwd=self.root, kernel=self.kernel, permissions=self.permissions)
        self.pipeline = ToolPipeline(self.kernel, self.registry, self.ctx)

    def test_registry_schemas_and_get(self):
        self.assertIn("echo", self.registry.names())
        self.assertEqual(self.registry.get("echo").name, "echo")
        schemas = self.registry.schemas()
        names = [s["name"] for s in schemas]
        self.assertIn("echo", names)
        echo_schema = [s for s in schemas if s["name"] == "echo"][0]
        self.assertEqual(echo_schema["parameters"]["required"], ["text"])

    def test_pipeline_returns_tool_output(self):
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "hello"}))
        self.assertEqual(out.content, "hello")
        self.assertFalse(out.is_error)
        self.assertEqual(out.name, "echo")

    def test_missing_required_argument_is_error(self):
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {}))
        self.assertTrue(out.is_error)
        self.assertIn("text", out.content)

    def test_unknown_tool_is_error(self):
        out = self.pipeline.run(self.ctx, ToolCall("c1", "nope", {}))
        self.assertTrue(out.is_error)
        self.assertIn("unknown tool", out.content)

    def test_handler_exception_becomes_error_outcome(self):
        out = self.pipeline.run(self.ctx, ToolCall("c1", "boom", {}))
        self.assertTrue(out.is_error)
        self.assertIn("kaput", out.content)

    def test_pre_execute_waterfall_can_rewrite_args(self):
        self.kernel.on("tools/pre-execute", lambda value, nxt, **kw:
                       nxt() | {"text": value["text"].upper()})
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "hi"}))
        self.assertEqual(out.content, "HI")

    def test_pre_execute_can_deny(self):
        def deny(value, nxt, **kw):
            raise ToolDenied("policy says no")
        self.kernel.on("tools/pre-execute", deny)
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "hi"}))
        self.assertTrue(out.is_error)
        self.assertIn("denied", out.content.lower())

    def test_ask_requires_approval_callback(self):
        self.pipeline.permissions = PermissionEngine(
            mode="workspace-write", root=self.root,
            rules=[{"action": "ask", "tool": "echo", "pattern": "*"}])
        seen = []

        def approve(request):
            seen.append(request.tool)
            return True

        self.ctx.approve = approve
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "hi"}))
        self.assertEqual(out.content, "hi")
        self.assertEqual(seen, ["echo"])

    def test_ask_without_approver_denies(self):
        self.pipeline.permissions = PermissionEngine(
            mode="workspace-write", root=self.root,
            rules=[{"action": "ask", "tool": "echo", "pattern": "*"}])
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "hi"}))
        self.assertTrue(out.is_error)

    def test_output_truncation(self):
        self.pipeline.config["max_output_chars"] = 40
        self.registry.register({
            "name": "big", "description": "big", "parameters": {"type": "object", "properties": {}},
            "handler": lambda tc, args: "A" * 500, "read_only": True})
        out = self.pipeline.run(self.ctx, ToolCall("c1", "big", {}))
        self.assertLess(len(out.content), 500)
        self.assertIn("truncated", out.content)

    def test_secret_redaction(self):
        self.registry.register({
            "name": "leak", "description": "leak", "parameters": {"type": "object", "properties": {}},
            "handler": lambda tc, args: "token sk-abcdef1234567890abcdef and AKIAABCDEFGHIJKLMNOP",
            "read_only": True})
        out = self.pipeline.run(self.ctx, ToolCall("c1", "leak", {}))
        self.assertNotIn("sk-abcdef1234567890abcdef", out.content)
        self.assertNotIn("AKIAABCDEFGHIJKLMNOP", out.content)
        self.assertIn("REDACTED", out.content)

    def test_post_execute_waterfall_modifies_content(self):
        self.kernel.on("tools/post-execute", lambda value, nxt, **kw: "post:" + nxt())
        out = self.pipeline.run(self.ctx, ToolCall("c1", "echo", {"text": "x"}))
        self.assertEqual(out.content, "post:x")


class BuiltinToolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "src").mkdir()
        (self.root / "src" / "a.py").write_text("def hello():\n    return 'world'\n")
        self.registry = ToolRegistry()
        register_builtin_tools(self.registry, root=self.root)
        self.kernel = Context()
        self.permissions = PermissionEngine(mode="workspace-write", root=self.root)
        self.ctx = ToolContext(cwd=self.root, kernel=self.kernel, permissions=self.permissions)
        self.pipeline = ToolPipeline(self.kernel, self.registry, self.ctx)

    def run_tool(self, name, **args):
        return self.pipeline.run(self.ctx, ToolCall("c1", name, args))

    def test_read_file_numbers_lines(self):
        out = self.run_tool("read_file", path="src/a.py")
        self.assertFalse(out.is_error)
        self.assertIn("1|def hello():", out.content)

    def test_write_then_read_and_edit(self):
        out = self.run_tool("write_file", path="out.txt", content="one\ntwo\n")
        self.assertFalse(out.is_error)
        self.assertTrue((self.root / "out.txt").exists())
        self.assertEqual((self.root / "out.txt").read_text(), "one\ntwo\n")
        edit = self.run_tool("edit_file", path="out.txt", old_string="two", new_string="three")
        self.assertFalse(edit.is_error)
        self.assertEqual((self.root / "out.txt").read_text(), "one\nthree\n")

    def test_edit_requires_unique_match(self):
        self.run_tool("write_file", path="dup.txt", content="x\nx\n")
        out = self.run_tool("edit_file", path="dup.txt", old_string="x", new_string="y")
        self.assertTrue(out.is_error)

    def test_write_outside_workspace_denied(self):
        out = self.run_tool("write_file", path="../escape.txt", content="nope")
        self.assertTrue(out.is_error)
        self.assertFalse((self.root.parent / "escape.txt").exists())

    def test_glob_and_grep(self):
        glob_out = self.run_tool("glob", pattern="**/*.py")
        self.assertIn("src/a.py", glob_out.content)
        grep_out = self.run_tool("grep", pattern="hello", path=".")
        self.assertIn("src/a.py", grep_out.content)
        self.assertIn("hello", grep_out.content)

    def test_apply_patch_tool(self):
        patch = """*** Begin Patch
*** Update File: src/a.py
-    return 'world'
+    return 'fish'
*** End Patch
"""
        out = self.run_tool("apply_patch", patch=patch)
        self.assertFalse(out.is_error, out.content)
        self.assertIn("fish", (self.root / "src" / "a.py").read_text())

    def test_shell_echo(self):
        out = self.run_tool("shell", command="echo fish-shell-ok")
        self.assertFalse(out.is_error, out.content)
        self.assertIn("fish-shell-ok", out.content)

    def test_toolset_filtering(self):
        allowed = self.registry.schemas(toolsets={"core"})
        denied = self.registry.schemas(toolsets={"nonexistent"})
        self.assertTrue(allowed)
        self.assertFalse(denied)


if __name__ == "__main__":
    unittest.main()
