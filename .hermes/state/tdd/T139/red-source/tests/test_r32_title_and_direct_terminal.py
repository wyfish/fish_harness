"""r32: hide the window title (Hermes-like) + direct interactive terminal surface (no bottom input box)."""
from __future__ import annotations

import os
import pathlib
import sys
import tempfile
import time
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


class DirectTerminalBackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = pathlib.Path(self._tmp.name)
        try:
            from fish_harness.terminals import TerminalManager, TerminalTextFilter
        except ImportError as exc:
            self.fail(f"terminals.py missing helpers: {exc}")
        self.manager = TerminalManager()
        self.addCleanup(self.manager.close_all)
        self.Filter = TerminalTextFilter

    def _create(self):
        snap = self.manager.create(self.work, shell="/bin/sh", cols=80, rows=24,
                                   env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                                        "HOME": str(self.work)})
        return snap["id"], snap.get("cursor") or 0

    def _poll(self, sid, cursor, marker, timeout=6.0):
        out = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            snap = self.manager.snapshot(sid, since=cursor)
            self.assertIsNotNone(snap)
            out += snap.get("output") or ""
            cursor = snap.get("cursor") or cursor
            if marker in out:
                return out, cursor
            time.sleep(0.05)
        self.fail(f"marker {marker!r} not observed; tail={out[-400:]!r}")

    @_guarded
    def test_filter_cr_crlf_echo_and_prompt_redraw(self):
        f = self.Filter()
        self.assertEqual(f.feed("echo ok\r\r\nok\r\n", ""), "echo ok\nok\n")
        f2 = self.Filter()
        buf = f2.feed("%" + " " * 30 + "\r \r\r", "")
        buf = f2.feed("user@host dir % ", buf)
        self.assertEqual(buf, "user@host dir % ")
        self.assertEqual(f2.feed("echo hi\r\r\nhi\r\n", buf), "user@host dir % echo hi\nhi\n")
        self.assertEqual(f2.feed("a\r\rb\n", ""), "b\n")

    @_guarded
    def test_direct_raw_enter_echoes_command_and_runs_it(self):
        sid, cursor = self._create()
        time.sleep(0.3)
        self.manager.write(sid, "echo R32_DIRECT_OK\r")
        out, cursor = self._poll(sid, cursor, "R32_DIRECT_OK")
        time.sleep(0.4)
        out += self.manager.snapshot(sid, since=cursor).get("output") or ""
        self.assertGreaterEqual(out.count("R32_DIRECT_OK"), 2, out)
        self.assertIn("echo R32_DIRECT_OK", out)
        self.assertNotIn("\ufffd", out)
        self.assertNotIn("\x1b", out)
        self.manager.write(sid, "printf '中文直接输入\\n'\r")
        out, cursor = self._poll(sid, cursor, "中文直接输入")
        self.assertIn("中文直接输入", out)
        self.assertNotIn("\ufffd", out)
        self.assertNotIn("\x1b", out)
        # Backspace editing through raw PTY echo still yields a readable line.
        self.manager.write(sid, "echo ab\u007fc\r")
        out, cursor = self._poll(sid, cursor, "ac")
        self.assertIn("ac", out)


class DirectTerminalSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        surface_path = DESKTOP / "TerminalSurfaceView.swift"
        self.surface = surface_path.read_text(encoding="utf-8") if surface_path.exists() else ""
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
        self.terminals = (ROOT / "src" / "fish_harness" / "terminals.py").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_window_title_hidden_like_hermes(self):
        for text in ["window.titleVisibility = .hidden", "window.titlebarAppearsTransparent = true",
                     'window.title = ""']:
            self.assertIn(text, self.app)
        self.assertIn('.navigationTitle("")', self.shell)
        # The sidebar brand (logo + name) remains; only the top window title is removed.
        self.assertIn('Text("Fish Harness")', self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_direct_terminal_surface_keyboard_and_paste(self):
        for text in ["enum TerminalKeyEncoder", "final class TerminalKeyTextView: NSTextView",
                     "override func keyDown(with event: NSEvent)", "override func paste(_ sender: Any?)",
                     "NSPasteboard.general.string(forType: .string)",
                     "case 36, 76: return \"\\r\"", "case 51: return option ?",
                     "case 48: return shift ?", "case 53: return \"\\u{1b}\"",
                     "case 123:", "case 126:", "if control {", "String(UnicodeScalar(value - 96)!)",
                     "TerminalSurfaceRepresentable", "NSScrollView", "NSFont.monospacedSystemFont",
                     "textView.isEditable = false", "struct TerminalSurface: View",
                     "final class TerminalFocusState: ObservableObject",
                     "let onSend: (String) -> Void",
                     "终端已就绪 · 点击此处后直接输入命令"]:
            self.assertIn(text, self.surface, f"TerminalSurfaceView missing {text}")
        self.assertIn('"$ROOT/desktop/TerminalSurfaceView.swift"', self.build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_terminal_pane_types_directly_no_bottom_input(self):
        for text in ["TerminalSurface(", "onSend: { keys in model.sendTerminalKeys(keys, tabId: id) }",
                     "resizeTerminal(tabId: id, cols: cols, rows: rows)", "GeometryReader { geo in",
                     "model.activeTerminalTitle", "关闭终端"]:
            self.assertIn(text, self.panel, f"WorkspacePanelViews missing {text}")
        for forbidden in ['TextField("输入命令…"', 'Button("发送")', "发送终端输入", "terminalInputBinding("]:
            self.assertNotIn(forbidden, self.panel)
        for text in ["func sendTerminalKeys(_ text: String, tabId: String)",
                     "private var terminalWriteTasks: [String: Task<Void, Never>] = [:]",
                     "let previous = terminalWriteTasks[tabId]", "try await client.terminalInput(tabId, text: text)",
                     "func resizeTerminal(tabId: String, cols: Int, rows: Int) async",
                     "try? await client.resizeTerminal(tabId, cols: cols, rows: rows)",
                     "Task.sleep(nanoseconds: 100_000_000)"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")
        self.assertIn("if ch == \"\\r\":", self.terminals)


if __name__ == "__main__":
    unittest.main()
