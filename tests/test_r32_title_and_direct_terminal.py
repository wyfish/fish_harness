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


@unittest.skipIf(sys.platform == "win32", "PTY terminals require POSIX")
class DirectTerminalBackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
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
if __name__ == "__main__":
    unittest.main()
