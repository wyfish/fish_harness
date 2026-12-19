"""r35: desktop chat window has a minimum width that fully fits the composer input."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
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


class ChatWindowMinWidthSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.appearance = (DESKTOP / "AppearanceSettingsView.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_window_min_width_is_1200_with_content_min_resizability(self):
        self.assertIn(".frame(minWidth: 1200, minHeight: 620)", self.app)
        self.assertIn(".windowResizability(.contentMinSize)", self.app)
        self.assertNotIn(".frame(minWidth: 920, minHeight: 620)", self.app)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_chat_column_keeps_composer_width_and_right_panel_caps_around_it(self):
        for text in [
            "let centerMinWidth: CGFloat = 380",
            ".frame(minWidth: centerMinWidth, maxWidth: .infinity, maxHeight: .infinity)",
            "geo.size.width - leftWidth - centerMinWidth - handleWidth",
            "let maxRightWidth: CGFloat = min(",
        ]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")
        # Composer input itself should resist being squeezed by action buttons.
        start = self.shell.index("TextField(\"给 Fish 发消息…\"")
        block = self.shell[start:start + 400]
        self.assertIn(".font(FishFont.composer)", block)
        self.assertIn(".layoutPriority(1)", block)
        self.assertIn("static let defaultRightPanelWidth: Double = 320", self.appearance)


if __name__ == "__main__":
    unittest.main()
