"""r48: narrow-window layout mirrors Hermes desktop (min 400x620, chat-only below 1024)."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
APPS = ROOT / "apps" / "desktop"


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


class NarrowResponsiveDesktopTests(unittest.TestCase):
    @_guarded
    def test_window_minimum_matches_hermes_400x620(self):
        main = (APPS / "electron" / "main.mjs").read_text(encoding="utf-8")
        self.assertIn("WINDOW_MIN_WIDTH = 400", main)
        self.assertIn("WINDOW_MIN_HEIGHT = 620", main)
        self.assertIn("minWidth: WINDOW_MIN_WIDTH", main)
        self.assertIn("minHeight: WINDOW_MIN_HEIGHT", main)

    @_guarded
    def test_renderer_collapses_to_chat_only_below_wide(self):
        css = (APPS / "src" / "styles.css").read_text(encoding="utf-8")
        app = (APPS / "src" / "App.tsx").read_text(encoding="utf-8")
        for needle in ["--chat-min-width: 28rem", "@media (max-width: 1023.98px)",
                       "transform: translateX(-105%)", ".shell.sidebar-open .sidebar",
                       ".chat-sessions { display: none; }", ".sidebar-reveal", ".sidebar-scrim"]:
            self.assertIn(needle, css, f"styles.css missing {needle}")
        for needle in ["sidebarOpen", "sidebar-reveal", "sidebar-scrim", "打开导航",
                       "return (localStorage.getItem('fish.page') as PageId) || 'chat'", "setSidebarOpen(false)",
                       "className={`shell ${sidebarOpen ? 'sidebar-open' : ''}`}"]:
            self.assertIn(needle, app, f"App.tsx missing {needle}")

    @_guarded
    def test_electron_smoke_verifies_narrow_chat_only_layout(self):
        main = (APPS / "electron" / "main.mjs").read_text(encoding="utf-8")
        for needle in ["setSize(400, 620)", "narrow", "sidebarHidden", "chatSessionsHidden",
                       "chatPageVisible", "chatMinWidth"]:
            self.assertIn(needle, main, f"main.mjs missing {needle}")


if __name__ == "__main__":
    unittest.main()
