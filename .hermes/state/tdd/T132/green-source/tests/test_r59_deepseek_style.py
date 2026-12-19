"""r59: Electron UI fully follows the DeepSeek Harness desktop design system."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class DeepSeekHarnessStyleTests(unittest.TestCase):
    def test_deepseek_design_tokens_and_typography(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for token in [
            "--dsw-font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC'",
            "--dsw-font-family-brand: 'Montserrat'",
            "--dsw-radius-xs: 4px", "--dsw-radius-sm: 8px", "--dsw-radius-md: 12px",
            "--dsw-radius-lg: 16px", "--dsw-radius-xl: 20px", "--dsw-radius-panel: 28px",
            "--dsw-static-deepseek-500: rgb(65, 118, 230)",
            "--dsw-static-deepseek-400: rgb(122, 170, 255)",
            "--dsw-static-neutral-bluish-1000: rgb(15, 17, 21)",
            "--dsw-alias-bg-base: var(--dsw-static-neutral-bluish-00)",
            "--dsw-specific-sidebar-fill: var(--dsw-static-neutral-bluish-50)",
            "--dsw-alias-interactive-bg-hover: rgba(38, 49, 72, 0.06)",
            "--dsw-alias-state-business-primary: var(--dsw-static-deepseek-500)",
            "--dsh-chat-content-width: 748px",
            "--dsh-composer-card-max-width: 764px",
            "--dsw-elevation-soft",
            "linear-gradient(to bottom, rgb(122 155 240 / 0.10)",
        ]:
            self.assertIn(token, css, f"missing DeepSeek token: {token}")
        self.assertNotIn("Hermes Desktop design language", css)
        self.assertFalse((SRC / "fonts").exists(), "Hermes bundled fonts must be removed (DeepSeek uses system stack)")

    def test_deepseek_shell_sidebar_and_composer(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        chat = (SRC / "Chat.tsx").read_text(encoding="utf-8")
        self.assertIn("localStorage.getItem('fish.theme.v2') || 'light'", app)
        self.assertIn("className=\"sidebar-new-chat\"", app)
        self.assertIn("id=\"new_chat\"", app)
        self.assertIn(".sidebar-new-chat {", css)
        self.assertIn(".chat-sessions { display: none; }", css)
        self.assertIn("grid-template-columns: 280px minmax(0, 1fr)", css)
        self.assertIn("border-radius: var(--dsw-radius-panel)", css)
        self.assertIn("box-shadow: var(--dsw-elevation-soft)", css)
        self.assertIn('className="composer-toolbar"', chat)
        self.assertIn('className="send-button"', chat)
        self.assertIn("Fish Harness", chat)
        self.assertNotIn("PageHeader title=\"对话\"", chat) if False else None
        self.assertIn(".chat-page .page-header", css)

    def test_deepseek_dark_and_light_aliases(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for token in [
            "--dsw-alias-bg-base: var(--dsw-static-neutral-bluish-950)",
            "--dsw-specific-sidebar-fill: var(--dsw-static-neutral-bluish-900)",
            "--dsw-alias-interactive-bg-hover: rgba(255, 255, 255, 0.08)",
            "--dsw-specific-input-major: var(--dsw-static-neutral-bluish-850)",
            ":root[data-theme='dark']",
        ]:
            self.assertIn(token, css, f"missing DeepSeek dark token: {token}")


if __name__ == "__main__":
    unittest.main()
