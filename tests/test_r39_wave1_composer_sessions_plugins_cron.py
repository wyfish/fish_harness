"""r39 (wave 1): composer modes/references/recall, session sidebar upgrades,
built-in plugin config, automation recommendations/filter/search."""
from __future__ import annotations

import pathlib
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


class Wave1BackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.work = self.base / "work"
        self.work.mkdir()
        # a minimal local plugin for @plugin references
        plug = self.home / "plugins" / "demo"
        plug.mkdir(parents=True)
        (plug / "plugin.yaml").write_text("name: demo\nversion: 1.0.0\ndescription: Demo plugin\nkind: standalone\n", encoding="utf-8")
        (plug / "__init__.py").write_text("def register(ctx):\n    pass\n", encoding="utf-8")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        self.api = desktop_api
        self.call = lambda method, path, body=None, query=None: desktop_api.dispatch(
            self.console, method, path, query or {}, body or {})

    @_guarded
    def test_chat_modes_and_at_references_expansion(self):
        status, reply = self.call("POST", "/chat", {"text": "@plugin:demo hello", "mode": "chat"})
        self.assertEqual(status, 200, reply)
        text = reply.get("reply", "")
        self.assertIn("Referenced plugin: demo", text)
        self.assertIn("hello", text)
        sid = reply.get("session_id")
        self.assertTrue(sid)
        status2, reply2 = self.call("POST", "/chat", {"text": f"@session:{sid} summarize", "mode": "standard"})
        self.assertEqual(status2, 200, reply2)
        self.assertIn("Referenced session", reply2.get("reply", ""))
        status3, err = self.call("POST", "/chat", {"text": "hi", "mode": "bogus"})
        self.assertEqual(status3, 400)
        self.assertIn("mode", err.get("error", "").lower())
        # chat/minimal modes force read-only permission; stored on the session events? verify through mode normalization
        self.assertEqual(self.api._apply_composer_mode({"permission_mode": "workspace-write"}, "chat")["permission_mode"], "read-only")
        self.assertEqual(self.api._apply_composer_mode({"permission_mode": "workspace-write"}, "minimal")["permission_mode"], "read-only")
        self.assertEqual(self.api._apply_composer_mode({"permission_mode": "workspace-write"}, "ptc")["permission_mode"], "workspace-write")

    @_guarded
    def test_session_archive_all_endpoint(self):
        for title in ("one", "two", "three"):
            self.call("POST", "/sessions", {"title": title})
        status, res = self.call("POST", "/sessions/archive-all")
        self.assertEqual(status, 200, res)
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("archived"), 3)
        status, rows = self.call("GET", "/sessions", query={"all": "1"})
        self.assertEqual(status, 200)
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row.get("archived") for row in rows))
        status, res2 = self.call("POST", "/sessions/archive-all")
        self.assertEqual(res2.get("archived"), 0)

    @_guarded
    def test_builtin_plugin_config_roundtrip_and_validation(self):
        status, defaults = self.call("GET", "/plugins/builtin")
        self.assertEqual(status, 200, defaults)
        self.assertIn("subagents", defaults)
        self.assertIn("terminal", defaults)
        self.assertIn("auto_approval_review", defaults)
        self.assertGreaterEqual(defaults["terminal"]["max_sessions"], 16)
        status, updated = self.call("POST", "/plugins/builtin", {
            "subagents": {"max_depth": 5, "max_parallel": 6, "default_model": "echo",
                          "allow_model_choice": False},
            "terminal": {"max_sessions": 24, "timeout_seconds": 90, "max_output_chars": 100000},
            "auto_approval_review": True,
        })
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["subagents"]["max_depth"], 5)
        self.assertEqual(updated["terminal"]["max_sessions"], 24)
        self.assertTrue(updated["auto_approval_review"])
        status, again = self.call("GET", "/plugins/builtin")
        self.assertEqual(again["subagents"]["max_parallel"], 6)
        self.assertEqual(again["terminal"]["timeout_seconds"], 90)
        status, err = self.call("POST", "/plugins/builtin", {"terminal": {"max_sessions": 0}})
        self.assertEqual(status, 400)


class Wave1DesktopSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.session = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.extras = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
