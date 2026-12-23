"""r22: right workspace panel (files/changes) + command palette + composer slash/@/drop."""
from __future__ import annotations

import base64
import pathlib
import subprocess
import sys
import tempfile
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


class WorkspacePanelAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        (self.work / "a.txt").write_text("hello\nworld\n", encoding="utf-8", newline="\n")
        (self.work / "sub").mkdir()
        (self.work / "sub" / "b.py").write_text("print(1)\n", encoding="utf-8")
        (self.work / ".hidden").write_text("secret", encoding="utf-8")
        (self.work / "image.png").write_bytes(base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="))
        (self.work / "blob.bin").write_bytes(b"\x00\x01\x02\xff\xfe")
        (self.work / "large.md").write_text("x" * 210_000, encoding="utf-8")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def call(self, path, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, "GET", path, query or {}, {})

    @_guarded
    def test_workspace_files_file_preview_and_path_safety(self):
        status, listing = self.call("/workspace/files")
        self.assertEqual(status, 200)
        self.assertEqual(listing["path"], "")
        self.assertEqual(listing["parent"], "")
        names = [entry["name"] for entry in listing["entries"]]
        self.assertIn("a.txt", names)
        self.assertIn("sub", names)
        self.assertNotIn(".hidden", names)
        self.assertTrue(listing["entries"][0]["is_dir"], "directories should sort first")
        sub = next(entry for entry in listing["entries"] if entry["name"] == "sub")
        self.assertTrue(sub["is_dir"])
        self.assertEqual(sub["path"], "sub")

        status, sub_listing = self.call("/workspace/files", {"path": "sub"})
        self.assertEqual(status, 200)
        self.assertEqual(sub_listing["path"], "sub")
        self.assertEqual(sub_listing["parent"], "")
        self.assertIn("b.py", [entry["name"] for entry in sub_listing["entries"]])

        status, text = self.call("/workspace/file", {"path": "a.txt"})
        self.assertEqual(status, 200)
        self.assertEqual(text["kind"], "text")
        self.assertEqual(text["content"], "hello\nworld\n")
        self.assertFalse(text["truncated"])

        status, code = self.call("/workspace/file", {"path": "sub/b.py"})
        self.assertEqual(status, 200)
        self.assertEqual(code["kind"], "text")
        self.assertIn("print(1)", code["content"])

        status, binary = self.call("/workspace/file", {"path": "blob.bin"})
        self.assertEqual(status, 200)
        self.assertEqual(binary["kind"], "binary")

        status, image = self.call("/workspace/file", {"path": "image.png"})
        self.assertEqual(status, 200)
        self.assertEqual(image["kind"], "image")
        self.assertTrue(image["base64"])

        status, large = self.call("/workspace/file", {"path": "large.md"})
        self.assertEqual(status, 200)
        self.assertEqual(large["kind"], "markdown")
        self.assertTrue(large["truncated"])
        self.assertEqual(len(large["content"]), 200_000)

        status, error = self.call("/workspace/file", {"path": "../outside.txt"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/files", {"path": "/etc"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/file", {"path": "missing.txt"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/file", {"path": "sub"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/files", {"path": "sub/../../x"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/unknown")
        self.assertEqual(status, 404)
        from fish_harness import desktop_api
        status, _ = desktop_api.dispatch(self.console, "POST", "/workspace/files", {}, {})
        self.assertEqual(status, 405)

    @_guarded
    def test_workspace_git_changes_and_diff(self):
        status, non_git = self.call("/workspace/changes")
        self.assertEqual(status, 200)
        self.assertFalse(non_git["git"])
        self.assertEqual(non_git["files"], [])

        def git(*args):
            subprocess.run(["git", *args], cwd=self.work, check=True, capture_output=True, text=True)

        git("init", "-q")
        git("config", "user.email", "test@example.com")
        git("config", "user.name", "Test")
        git("add", "a.txt", "sub/b.py")
        git("commit", "-qm", "initial")

        (self.work / "a.txt").write_text("hello\nworld changed\n", encoding="utf-8", newline="\n")
        (self.work / "new.txt").write_text("brand new\n", encoding="utf-8")

        status, changes = self.call("/workspace/changes")
        self.assertEqual(status, 200)
        self.assertTrue(changes["git"])
        by_path = {item["path"]: item for item in changes["files"]}
        self.assertIn("a.txt", by_path)
        self.assertIn("new.txt", by_path)
        self.assertEqual(by_path["a.txt"]["status"], "M")
        self.assertGreaterEqual(by_path["a.txt"]["additions"], 1)
        self.assertGreaterEqual(by_path["a.txt"]["deletions"], 1)
        self.assertEqual(by_path["new.txt"]["status"], "??")
        self.assertTrue(by_path["new.txt"]["untracked"])

        status, diff = self.call("/workspace/diff", {"path": "a.txt"})
        self.assertEqual(status, 200)
        self.assertIn("world changed", diff["diff"])
        self.assertFalse(diff["truncated"])

        status, new_diff = self.call("/workspace/diff", {"path": "new.txt"})
        self.assertEqual(status, 200)
        self.assertIn("new file", new_diff["diff"])
        self.assertIn("+brand new", new_diff["diff"])

        status, error = self.call("/workspace/diff", {"path": "../outside"})
        self.assertEqual(status, 400)
        status, error = self.call("/workspace/diff", {"path": "missing.txt"})
        self.assertEqual(status, 404)
        status, error = self.call("/workspace/diff", {})
        self.assertEqual(status, 400)


class DesktopFeatureSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.palette = (DESKTOP / "CommandPaletteView.swift").read_text(encoding="utf-8")
        self.composer = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
