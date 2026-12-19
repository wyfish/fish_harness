"""r34: regressions found by the full end-to-end test suite."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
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


class WorkspaceResolveCLIRegressionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.area = (self.base / "proj").resolve()
        self.area.mkdir()
        (self.area / "sub").mkdir()
        from fish_harness import cli
        self.cli = cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.main(["workspace", "add", "e2e-resolve", "--path", str(self.area),
                           "--home", str(self.home)])
        self.assertEqual(rc, 0, out.getvalue())
        self.slug = "e2e-resolve"

    @_guarded
    def test_resolve_accepts_single_path_positional(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.cli.main(["workspace", "resolve", str(self.area / "sub" / "file.txt"),
                                "--home", str(self.home)])
        self.assertEqual(rc, 0, out.getvalue())
        data = json.loads(out.getvalue())
        self.assertEqual(data["slug"], self.slug)

    @_guarded
    def test_resolve_accepts_two_positional_form_and_reports_unknown(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.cli.main(["workspace", "resolve", "probe", str(self.area / "x.txt"),
                                "--home", str(self.home)])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["slug"], self.slug)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = self.cli.main(["workspace", "resolve", str(self.base / "elsewhere" / "x.txt"),
                                "--home", str(self.home)])
        self.assertEqual(rc, 1, out.getvalue())
        self.assertEqual(out.getvalue().strip(), "none")


class DesktopSettingsShortcutRegressionTests(unittest.TestCase):
    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_cmd_comma_is_bound_to_standard_app_settings_command(self):
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.assertIn("CommandGroup(replacing: .appSettings)", app)
        self.assertIn('Button("设置…") { model.select(.settings) }', app)
        # The old duplicate shortcut lived in the 前往 menu and could be shadowed
        # by the system/app Settings key equivalent.
        self.assertNotIn('Button("设置") { model.select(.settings) }.keyboardShortcut(",", modifiers: .command)', app)


if __name__ == "__main__":
    unittest.main()
