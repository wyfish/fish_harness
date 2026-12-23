"""r67: Hermes-style context reference expansion (@file/@folder/@image/@link)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _expand():
    try:
        from fish_harness.context_refs import expand_context_references
    except ImportError as exc:
        raise AssertionError(f"fish_harness.context_refs missing: {exc}")
    return expand_context_references


def _make_loop_ctx(root: pathlib.Path):
    from fish_harness.builtin_tools import register_builtin_tools
    from fish_harness.kernel import Context
    from fish_harness.permissions import PermissionEngine
    from fish_harness.prompt import PromptBuilder
    from fish_harness.tools import ToolContext, ToolPipeline, ToolRegistry

    kernel = Context()
    registry = ToolRegistry()
    register_builtin_tools(registry, root=root)
    permissions = PermissionEngine(mode="workspace-write", root=root)
    tool_ctx = ToolContext(cwd=root, kernel=kernel, permissions=permissions,
                           config={"max_output_chars": 4000})
    pipeline = ToolPipeline(kernel, registry, tool_ctx)
    builder = PromptBuilder()
    builder.add("identity", "sys", priority=10)
    return kernel, pipeline, tool_ctx, builder


class ContextReferenceExpansionTests(unittest.TestCase):
    def test_file_folder_image_links_expand_into_bounded_blocks(self):
        expand = _expand()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            (root / "note.md").write_text("hello reference\nsecond line\n", encoding="utf-8")
            sub = root / "docs"
            sub.mkdir()
            (sub / "a.txt").write_text("A content\n", encoding="utf-8")
            (sub / "b.py").write_text("print('b')\n", encoding="utf-8")
            (root / "pic.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            text = "@file:note.md\n@folder:docs\n@image:pic.png\nSummarize these."
            result = expand(text, root)
            self.assertIn("hello reference", result.expanded)
            self.assertIn("second line", result.expanded)
            self.assertIn("docs/a.txt", result.expanded.replace("\\", "/"))
            self.assertIn("docs/b.py", result.expanded.replace("\\", "/"))
            self.assertIn("pic.png", result.expanded)
            self.assertIn("Summarize these.", result.expanded)
            self.assertNotIn("iVBOR", result.expanded)  # never inline image base64
            kinds = [ref["kind"] for ref in result.references]
            self.assertEqual(kinds, ["file", "folder", "image"])
            self.assertTrue(all(ref["status"] == "ok" for ref in result.references))
            self.assertIn("@file:note.md", result.expanded, "original reference line stays visible")

    def test_sensitive_binary_escape_and_oversize_are_blocked_or_truncated(self):
        expand = _expand()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp) / "project"
            root.mkdir()
            outside = pathlib.Path(tmp) / "outside.txt"
            outside.write_text("OUTSIDE-SECRET", encoding="utf-8")
            (root / ".env").write_text("SECRET-KEY-MATERIAL=1\n", encoding="utf-8")
            (root / "ssh_key.pem").write_text("PRIVATE KEY", encoding="utf-8")
            (root / "blob.bin").write_bytes(b"abc\x00def")
            (root / "big.txt").write_text("B" * 5000, encoding="utf-8")
            text = ("@file:.env\n@file:ssh_key.pem\n@file:blob.bin\n@file:../outside.txt\n"
                    "@file:big.txt\nquestion")
            result = expand(text, root, max_inline_chars=500, max_total_chars=1000)
            self.assertNotIn("SECRET-KEY-MATERIAL", result.expanded)
            self.assertNotIn("PRIVATE KEY", result.expanded)
            self.assertNotIn("OUTSIDE-SECRET", result.expanded)
            self.assertNotIn("abc\x00def", result.expanded)
            statuses = {ref["target"]: ref["status"] for ref in result.references}
            self.assertEqual(statuses[".env"], "skipped")
            self.assertEqual(statuses["ssh_key.pem"], "skipped")
            self.assertEqual(statuses["blob.bin"], "skipped")
            self.assertEqual(statuses["../outside.txt"], "skipped")
            self.assertEqual(statuses["big.txt"], "truncated")
            self.assertIn("truncated", result.expanded.lower())

    def test_link_reference_blocks_private_hosts_and_uses_fetcher(self):
        expand = _expand()
        calls = []

        def fake_fetcher(url):
            calls.append(url)
            return "REMOTE DOC CONTENT " + "R" * 2000

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            private = expand("@link:http://127.0.0.1:8080/admin\nread", root, fetcher=fake_fetcher)
            self.assertNotIn("REMOTE DOC CONTENT", private.expanded)
            self.assertEqual(private.references[0]["status"], "skipped")
            self.assertEqual(calls, [])

            local = expand("@link:http://localhost/secret", root, fetcher=fake_fetcher)
            self.assertEqual(local.references[0]["status"], "skipped")

            public = expand("@link:https://example.com/doc\nread", root, fetcher=fake_fetcher,
                            max_inline_chars=200)
            self.assertEqual(public.references[0]["status"], "truncated")
            self.assertIn("REMOTE DOC CONTENT", public.expanded)
            self.assertEqual(calls, ["https://example.com/doc"])

            bad = expand("@link:file:///etc/passwd", root, fetcher=fake_fetcher)
            self.assertEqual(bad.references[0]["status"], "skipped")

    def test_loop_expands_references_before_model_call_and_emits_event(self):
        from fish_harness.loop import AgentLoop
        from fish_harness.providers import MockProvider
        from fish_harness.session import SessionStore
        from fish_harness.thread import Thread
        from fish_harness.types import UserInput

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp) / "project"
            home = pathlib.Path(tmp) / "home"
            root.mkdir()
            home.mkdir()
            (root / "note.md").write_text("NOTE-FOR-MODEL\n", encoding="utf-8")
            kernel, pipeline, tool_ctx, builder = _make_loop_ctx(root)
            store = SessionStore(home / "sessions")
            log = store.create(cwd=str(root), model="mock")
            captured = []

            def script(messages, tools):
                captured.append(messages)
                return {"text": "done"}

            loop = AgentLoop(kernel, MockProvider(script), pipeline, tool_ctx, builder,
                             config={"model": "mock", "home": str(home),
                                     "context_window": 128000,
                                     "context_engine": "staged"}, variables={})
            thread = Thread(kernel, log=log, engine=loop, cwd=str(root))
            thread.start()
            self.addCleanup(thread.stop)
            thread.submit(UserInput("@file:note.md\nwhat is in this note?"))
            self.assertTrue(thread.wait_idle(timeout=5))
            events = thread.drain_events()
            self.assertTrue(captured)
            user_rows = [m for m in captured[-1] if m.get("role") == "user"]
            self.assertTrue(user_rows)
            self.assertIn("NOTE-FOR-MODEL", user_rows[-1]["content"])
            refs_events = [e for e in events if e.type == "context_references"]
            self.assertEqual(len(refs_events), 1)
            self.assertEqual(refs_events[0].data["references"][0]["kind"], "file")
            self.assertIn("NOTE-FOR-MODEL", log.messages()[-2].content)


if __name__ == "__main__":
    unittest.main()
