"""r28: multi-terminal tabs (independent persistent PTY sessions in the workspace terminal panel)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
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


class MultiTerminalAPITests(unittest.TestCase):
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
        from fish_harness import desktop_api
        manager = getattr(desktop_api, "_TERMINALS", None)
        if manager is not None:
            self.addCleanup(manager.close_all)

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    def _poll_until(self, tid, cursor, marker, timeout=6.0):
        collected = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            code, snap = self.call("GET", f"/terminals/{tid}", query={"since": str(cursor)})
            self.assertEqual(code, 200, snap)
            collected += snap.get("output") or ""
            cursor = snap.get("cursor") or cursor
            if marker in collected:
                return collected, cursor, snap
            time.sleep(0.05)
        self.fail(f"marker {marker!r} not observed; collected={collected[:300]!r}")

    @_guarded
    def test_two_terminals_are_independent_and_can_be_closed_individually(self):
        code, a = self.call("POST", "/terminals", {"shell": "/bin/sh", "cols": 80, "rows": 20})
        self.assertEqual(code, 201, a)
        code, b = self.call("POST", "/terminals", {"shell": "/bin/sh", "cols": 100, "rows": 30})
        self.assertEqual(code, 201, b)
        a_id, b_id = a["id"], b["id"]
        self.assertNotEqual(a_id, b_id)

        code, listing = self.call("GET", "/terminals")
        self.assertEqual(code, 200)
        ids = {item["id"] for item in listing["terminals"]}
        self.assertEqual(ids, {a_id, b_id})
        self.assertTrue(all(item["alive"] for item in listing["terminals"]))

        # Independent inputs and incremental outputs.
        code, ok = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo R28_ALPHA\n"})
        self.assertEqual(code, 200)
        code, ok = self.call("POST", f"/terminals/{b_id}/input", {"text": "echo R28_BETA\n"})
        self.assertEqual(code, 200)
        out_a, cur_a, _ = self._poll_until(a_id, a.get("cursor") or 0, "R28_ALPHA")
        out_b, cur_b, _ = self._poll_until(b_id, b.get("cursor") or 0, "R28_BETA")
        self.assertIn("R28_ALPHA", out_a)
        self.assertNotIn("R28_BETA", out_a)
        self.assertIn("R28_BETA", out_b)
        self.assertNotIn("R28_ALPHA", out_b)

        # Resume incremental polling for each tab using its own cursor.
        code, ok = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo R28_SECOND\n"})
        self.assertEqual(code, 200)
        extra_a, cur_a, _ = self._poll_until(a_id, cur_a, "R28_SECOND")
        self.assertNotIn("R28_ALPHA", extra_a)
        code, snap_b = self.call("GET", f"/terminals/{b_id}", query={"since": str(cur_b)})
        self.assertEqual(code, 200)
        self.assertEqual(snap_b.get("output") or "", "")

        # Resize only affects the targeted terminal.
        code, resized = self.call("POST", f"/terminals/{b_id}/resize", {"cols": 132, "rows": 42})
        self.assertEqual(code, 200)
        self.assertTrue(resized["ok"])
        code, snap_a = self.call("GET", f"/terminals/{a_id}")
        code2, snap_b = self.call("GET", f"/terminals/{b_id}")
        self.assertEqual((code, code2), (200, 200))
        self.assertEqual((snap_a["cols"], snap_a["rows"]), (80, 20))
        self.assertEqual((snap_b["cols"], snap_b["rows"]), (132, 42))

        # Close one tab; the other keeps running.
        code, closed = self.call("DELETE", f"/terminals/{a_id}")
        self.assertEqual(code, 200)
        self.assertTrue(closed["ok"])
        code, listing = self.call("GET", "/terminals")
        self.assertEqual([item["id"] for item in listing["terminals"]], [b_id])
        self.assertTrue(listing["terminals"][0]["alive"])
        code, error = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo late\n"})
        self.assertEqual(code, 404)
        code, ok = self.call("POST", f"/terminals/{b_id}/input", {"text": "echo R28_BETA_TWO\n"})
        self.assertEqual(code, 200)
        out_b2, _, _ = self._poll_until(b_id, cur_b, "R28_BETA_TWO")
        self.assertIn("R28_BETA_TWO", out_b2)

        code, closed = self.call("POST", f"/terminals/{b_id}/close", {})
        self.assertEqual(code, 200)
        code, listing = self.call("GET", "/terminals")
        self.assertEqual(listing["terminals"], [])


class MultiTerminalSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_terminal_tab_model_and_app_state(self):
        for text in ["struct TerminalTab", "var title: String", "var output: String",
                     "var cursor: Int", "var alive: Bool", "var shell: String?", "var cwd: String?"]:
            self.assertTrue(text in self.models, f"Models missing {text}")
        for text in ["terminalTabs: [TerminalTab]", "activeTerminalId: String?",
                     "private var terminalSequence = 0", "var terminalPollKey: String",
                     "func addTerminal", "func selectTerminalTab", "func closeTerminalTab",
                     "func pollTerminalTabsOnce", "terminalTabs.append(tab)",
                     '"终端 \\(terminalSequence)"', "activeTerminalTitle", "activeTerminalShell",
                     "activeTerminalCwd",                     "terminalTabs.remove(at: index)",
                     "candidates[min(index, candidates.count - 1)].element.id"]:
            self.assertTrue(text in self.app, f"FishHarnessApp missing {text}")
        self.assertNotIn("terminalInfo =", self.app)
        # The old single-session polling loop is replaced by all-tab polling.
        self.assertTrue("for id in terminalTabs.map" in self.app)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_terminal_panel_tabs_ui(self):
        for text in ["model.terminalTabs", "model.activeTerminalId == tab.id",
                     "model.selectTerminalTab(tab.id)", "ForEach(model.terminalTabs)",
                     "model.addTerminal()", "新建终端", "切换到", "关闭 \\(tab.title)",
                     ".task(id: model.terminalPollKey)", "pollTerminalLoop",
                     "可同时打开多个终端标签", "终端运行中", "尚未启动终端",
                     "model.activeTerminalTitle", "TerminalSurface(",
                     "model.sendTerminalKeys(keys, tabId: id)", "resizeTerminal(tabId: id",
                     "发送中断（Ctrl-C）", "重启终端", "清空终端", "关闭终端"]:
            self.assertTrue(text in self.panel, f"WorkspacePanelViews missing {text}")
        self.assertNotIn('.task(id: model.terminalId ?? "none")', self.panel)


if __name__ == "__main__":
    unittest.main()
