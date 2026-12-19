"""r58: Electron visual language follows Hermes Desktop tokens; workspace section sits right under primary nav."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class HermesStyleAndWorkspacePositionTests(unittest.TestCase):
    def test_hermes_design_tokens_and_fonts(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for token in ["--portal-raw-blue: #0000f2", "--portal-raw-navy: #0b0b24", "--portal-radius-control: 3px",
                      "--portal-radius-frame: 15px", "--portal-stroke-hairline", "font-family: 'Oswald'",
                      "font-family: 'Mona Sans'", "font-family: 'JetBrains Mono'"]:
            self.assertIn(token, css, f"Hermes style token missing: {token}")
        for font in ["Oswald.ttf", "MonaSans.ttf", "JetBrainsMono-Regular.woff2", "Oswald-OFL.txt", "MonaSans-OFL.txt"]:
            self.assertTrue((SRC / "fonts" / font).is_file(), f"missing bundled Hermes font asset: {font}")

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
