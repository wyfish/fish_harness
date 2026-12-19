"""r31: draggable right sidebar width + terminal UTF-8 / ANSI clean output for Chinese."""
from __future__ import annotations

import os
import pathlib
import shlex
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


class TerminalTextUtf8Tests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.work = pathlib.Path(self._tmp.name)
        try:
            from fish_harness.terminals import TerminalManager, TerminalTextFilter, ensure_utf8_locale
        except ImportError as exc:
            self.fail(f"terminals.py missing UTF-8/filter helpers: {exc}")
        self.manager = TerminalManager()
        self.addCleanup(self.manager.close_all)
        self.Filter = TerminalTextFilter
        self.ensure = ensure_utf8_locale

    def _create_session(self, shell="/bin/sh", env=None):
        snap = self.manager.create(self.work, shell=shell, cols=80, rows=24, env=env)
        return snap["id"], snap.get("cursor") or 0

    def _poll(self, sid, cursor, marker, timeout=8.0):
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
    def test_filter_strips_ansi_and_handles_cr_crlf_backspace_osc(self):
        f = self.Filter()
        buf = ""
        buf = f.feed("\x1b[31m红", buf)
        buf = f.feed("色\x1b[0m\n", buf)
        self.assertEqual(buf, "红色\n")
        f2 = self.Filter()
        self.assertEqual(f2.feed("旧内容\r新内容\n", ""), "新内容\n")
        buf2 = f2.feed("第一行\r\n第二行\r\n", "")
        self.assertEqual(buf2, "第一行\n第二行\n")
        self.assertEqual(f2.feed("第三行\r\n", buf2), "第一行\n第二行\n第三行\n")
        self.assertEqual(self.Filter().feed("abc\b\bX\n", ""), "aX\n")
        self.assertEqual(self.Filter().feed("A\x1b]0;窗口标题\x07B\n", ""), "AB\n")
        self.assertEqual(self.Filter().feed("a\x1b]0;title\x1b\\b\n", ""), "ab\n")
        self.assertEqual(self.Filter().feed("ok\x00\x07\x7f\n", ""), "ok\n")

    @_guarded
    def test_ensure_utf8_locale_overrides_c_and_preserves_utf8(self):
        env = self.ensure({"LC_ALL": "C", "LANG": "C", "LC_CTYPE": "POSIX"})
        self.assertEqual(env["LC_ALL"], "en_US.UTF-8")
        self.assertEqual(env["LANG"], "en_US.UTF-8")
        self.assertEqual(env["LC_CTYPE"], "en_US.UTF-8")
        self.assertEqual(env["PYTHONIOENCODING"], "utf-8")
        kept = self.ensure({"LANG": "zh_CN.UTF-8", "TERM": "xterm-256color"})
        self.assertEqual(kept["LANG"], "zh_CN.UTF-8")
        self.assertNotIn("LC_ALL", kept)

    @_guarded
    def test_terminal_chinese_survives_split_utf8_chunks_and_ansi(self):
        script = self.work / "emit_cn.py"
        script.write_text(
            "import sys, time\n"
            "for b in '中文边界'.encode('utf-8'):\n"
            "    sys.stdout.buffer.write(bytes([b]))\n"
            "    sys.stdout.buffer.flush()\n"
            "    time.sleep(0.04)\n"
            "print()\n",
            encoding="utf-8",
        )
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(self.work),
               "LC_ALL": "C", "LANG": "C", "LC_CTYPE": "C"}
        sid, cursor = self._create_session(env=env)
        self.manager.write(sid, f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}\n")
        out, cursor = self._poll(sid, cursor, "中文边界")
        self.assertIn("中文边界", out)
        self.assertNotIn("\ufffd", out)
        self.assertNotIn("\x1b", out)
        # Terminal must be back at a readable prompt with UTF-8 while parent env was C/POSIX.
        time.sleep(0.4)
        self.manager.write(sid, "locale charmap\n")
        out, cursor = self._poll(sid, cursor, "UTF-8")
        self.assertIn("UTF-8", out)
        self.assertNotIn("\ufffd", out)
        # Chinese input typed into the PTY is echoed back intact.
        self.manager.write(sid, "printf '中文输入\\n'\n")
        out, cursor = self._poll(sid, cursor, "中文输入")
        self.assertIn("中文输入", out)
        self.assertNotIn("\ufffd", out)
        self.assertNotIn("\x1b", out)


class RightSidebarResizeSourceTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.appearance = (DESKTOP / "AppearanceSettingsView.swift").read_text(encoding="utf-8")
        self.terminals = (ROOT / "src/fish_harness/terminals.py").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_right_panel_width_state_persist_and_reset(self):
        for text in ["@Published var rightPanelWidth: Double",
                     'defaults.set(rightPanelWidth, forKey: "fish.layout.rightPanelWidth")',
                     'defaults.object(forKey: "fish.layout.rightPanelWidth")',
                     "static let defaultRightPanelWidth: Double = 320",
                     "static let minRightPanelWidth: Double = 200",
                     "static let maxRightPanelWidth: Double = 760",
                     "rightPanelWidth = Self.defaultRightPanelWidth"]:
            self.assertTrue(text in self.appearance, f"AppearanceSettingsView missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_drag_handle_resize_ui_wiring(self):
        for text in ["@EnvironmentObject var appearance: AppearanceStore",
                     "@Published var resizingRightPanel = false",
                     "@Published var hoverRightHandle = false",
                     "var rightPanelDragStart: CGFloat?",
                     "private func rightPanelResizeHandle(totalWidth: CGFloat, leftWidth: CGFloat, handleWidth: CGFloat) -> some View",
                     "NSCursor.resizeLeftRight.push()",
                     "DragGesture(minimumDistance: 1)",
                     "state.rightPanelDragStart = CGFloat(appearance.rightPanelWidth)",
                     "let proposed = start - value.translation.width",
                     "appearance.rightPanelWidth = Double(clamped)",
                     'Button("恢复默认宽度")',
                     "appearance.rightPanelWidth = AppearanceStore.defaultRightPanelWidth",
                     'help("左右拖拽调整右侧边栏宽度")',
                     'accessibilityLabel("调整右侧边栏宽度")',
                     "accessibleValue" if False else 'accessibilityValue("\\(Int(appearance.rightPanelWidth)) 点")',
                     "rightPanelResizeHandle(totalWidth: geo.size.width, leftWidth: leftWidth, handleWidth: handleWidth)",
                     ".frame(width: rightWidth)",
                     "let maxRightWidth: CGFloat = min(",
                     "let rightWidth: CGFloat = state.showRightPanel"]:
            self.assertTrue(text in self.shell, f"ShellViews missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_terminal_utf8_and_ansi_filter_implementation(self):
        for text in ["codecs.getincrementaldecoder(\"utf-8\")(\"replace\")",
                     "decoder.decode(b\"\", final=True)",
                     "class TerminalTextFilter", "def ensure_utf8_locale",
                     'out["LC_ALL"] = "en_US.UTF-8"', 'out["LANG"] = "en_US.UTF-8"',
                     "PYTHONIOENCODING", "def _erase_current_line",
                     "self._text_filter.feed(text, self._buffer)",
                     "while sent < len(view):",
                     "fd = self._master_fd",
                     "except (OSError, TypeError):"]:
            self.assertTrue(text in self.terminals, f"terminals.py missing {text}")


if __name__ == "__main__":
    unittest.main()
