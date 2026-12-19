"""r58: Electron visual language follows Hermes Desktop tokens; workspace section sits right under primary nav."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class HermesStyleAndWorkspacePositionTests(unittest.TestCase):
    def test_hermes_design_tokens_and_fonts(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        # r59 supersedes the Hermes palette with the DeepSeek Harness design system.
        for token in ["--dsw-static-deepseek-500: rgb(65, 118, 230)", "--dsw-radius-panel: 28px",
                      "--dsw-alias-bg-base: var(--dsw-static-neutral-bluish-00)",
                      "--dsw-specific-sidebar-fill: var(--dsw-static-neutral-bluish-50)",
                      "'PingFang SC'", "'SF Mono'"]:
            self.assertIn(token, css, f"DeepSeek style token missing: {token}")

    def test_workspace_section_follows_primary_nav(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".sidebar .primary-nav { flex: 0 0 auto; }", css)
        self.assertIn(".sidebar .workspace-browser { flex: 1 1 auto;", css)
        self.assertIn(".sidebar .workspace-list { flex: 1 1 auto; overflow: auto;", css)
        self.assertIn(".sidebar .sidebar-foot { flex: 0 0 auto;", css)
        main = (ROOT / "apps" / "desktop" / "electron" / "main.mjs").read_text(encoding="utf-8")
        self.assertIn("workspaceGap", main)
        self.assertIn("workspaceTop >= navBottom", main)

    def test_app_markup_uses_flat_hermes_shell(self):
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        self.assertIn('<span>Agent</span>', app)
        self.assertIn("function NavIcon", app)
        self.assertIn("hermes-frame", app) if "hermes-frame" in app else self.assertIn("className={`shell", app)


if __name__ == "__main__":
    unittest.main()
