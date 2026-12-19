"""r37: terminal persistence, higher configurable limits, ANSI color/IME/composition."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import time
import unittest
from unittest import mock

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


class TerminalLimitAndStyledOutputTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = pathlib.Path(self._tmp.name)
        from fish_harness.terminals import TerminalManager, TerminalTextFilter
        self.manager = TerminalManager()
        self.addCleanup(self.manager.close_all)
        self.Filter = TerminalTextFilter

    @_guarded
    def test_max_sessions_default_extended_and_configurable(self):
        from fish_harness import terminals
        self.assertGreaterEqual(terminals.max_sessions(), 16)
        with mock.patch.dict(os.environ, {"FISH_TERMINAL_MAX_SESSIONS": "3"}):
            self.assertEqual(terminals.max_sessions(), 3)
        with mock.patch.dict(os.environ, {"FISH_TERMINAL_MAX_SESSIONS": "bad"}):
            self.assertGreaterEqual(terminals.max_sessions(), 16)
        with mock.patch.object(terminals, "max_sessions", return_value=2):
            snaps = [self.manager.create(self.work, shell="/bin/sh") for _ in range(2)]
            self.assertEqual(len(snaps), 2)
            with self.assertRaises(ValueError):
                self.manager.create(self.work, shell="/bin/sh")

    @_guarded
    def test_filter_preserves_sgr_only_when_requested(self):
        plain = self.Filter()
        self.assertEqual(plain.feed("A\x1b[31mRED\x1b[0m B\x1b[2K\x1b[H", ""), "ARED B")
        styled = self.Filter(preserve_sgr=True)
        out = styled.feed("A\x1b[31mRED\x1b[0m B\x1b[2K\x1b[H", "")
        self.assertIn("\x1b[31m", out)
        self.assertIn("\x1b[0m", out)
        self.assertIn("RED", out)
        self.assertNotIn("\x1b[2K", out)
        self.assertNotIn("\x1b[H", out)

    @_guarded
    def test_snapshot_exposes_styled_stream_without_polluting_plain_output(self):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.work)}
        snap = self.manager.create(self.work, shell="/bin/sh", cols=80, rows=24, env=env)
        sid = snap["id"]
        cursor = snap.get("cursor") or 0
        styled_cursor = snap.get("styled_cursor") or 0
        time.sleep(0.25)
        self.manager.write(sid, "printf '\\033[31mR37_COLOR\\033[0m\\n'\r")
        plain = ""
        styled = ""
        deadline = time.time() + 6
        while time.time() < deadline and "R37_COLOR" not in plain:
            cur = self.manager.snapshot(sid, since=cursor, styled_since=styled_cursor)
            plain += cur.get("output") or ""
            styled += cur.get("styled") or ""
            cursor = cur.get("cursor") or cursor
            styled_cursor = cur.get("styled_cursor") or styled_cursor
            time.sleep(0.05)
        self.assertIn("R37_COLOR", plain)
        self.assertNotIn("\x1b", plain)
        # Shell line editing can echo the literal escape before execution; the
        # executed output must still arrive with SGR color in the styled stream.
        self.assertIn("\x1b[31m", styled)
        self.assertIn("R37_COLOR", styled)


class TerminalPersistenceAndSurfaceSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.surface = (DESKTOP / "TerminalSurfaceView.swift").read_text(encoding="utf-8")
        self.terminals = (ROOT / "src" / "fish_harness" / "terminals.py").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_layout_is_persisted_restored_and_cleared_on_empty(self):
        for text in ["struct TerminalLayoutEntry", "struct TerminalLayoutState",
                     "fish.layout.terminalLayout", "func saveTerminalLayout()",
                     "func restoreTerminalLayoutIfNeeded() async", "didRestoreTerminalLayout",
                     "await restoreTerminalLayoutIfNeeded()", "TerminalLayoutState(entries:",
                     "activeIndex:", "splitIndex:"]:
            self.assertIn(text, self.models + "\n" + self.app, f"missing {text}")
        for call in ["await startTerminal()", "func closeTerminalTab("]:
            self.assertIn(call, self.app)
        self.assertIn("saveTerminalLayout()", self.app)
        self.assertIn("if terminalTabs.isEmpty {\n            activeTerminalId = nil", self.app)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_styled_stream_is_wired_end_to_end(self):
        for text in ['"styled"', '"styled_cursor"', "styledSince"]:
            self.assertIn(text, self.client + "\n" + self.app + "\n" + self.terminals)
        for text in ["var styled: String = \"\"", "var styledCursor: Int = 0",
                     "var styled: String?", "var styled_cursor: Int?"]:
            self.assertIn(text, self.models, f"Models missing {text}")
        for text in ["styled: tab.styled", "styled: styled", "AnsiTextRenderer",
                     "parseSGR", "NSAttributedString", "textView.textStorage?.setAttributedString",
                     "NSFontManager.shared.convert"]:
            self.assertIn(text, self.surface + "\n" + self.panel, f"surface missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_ime_composition_and_key_routing(self):
        for text in ["override func insertText(_ string: Any, replacementRange: NSRange)",
                     "override func setMarkedText(_ string: Any, selectedRange: NSRange, replacementRange: NSRange)",
                     "override func unmarkText()", "override func hasMarkedText() -> Bool",
                     "override func markedRange() -> NSRange", "override func selectedRange() -> NSRange",
                     "override func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect",
                     "interpretKeyEvents([event])", "markedText", "NSNotFound"]:
            self.assertIn(text, self.surface, f"TerminalSurfaceView missing {text}")


if __name__ == "__main__":
    unittest.main()
