"""r62: Chat page title typography matches other main page headers."""
from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CSS = ROOT / "apps" / "desktop" / "src" / "styles.css"
CHAT = ROOT / "apps" / "desktop" / "src" / "Chat.tsx"


def _block(css: str, selector: str, marker: str) -> str:
    blocks = re.findall(r"(?m)^\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)
    matches = [block for block in blocks if marker in block]
    if not matches:
        raise AssertionError(f"selector block not found: {selector} ({marker})")
    return matches[-1]


class ChatTitleTypographyTests(unittest.TestCase):
    def test_chat_header_title_matches_page_header_format(self):
        css = CSS.read_text(encoding="utf-8")
        base = _block(css, ".page-header h1", "letter-spacing: -0.01em")
        chat = _block(css, ".chat-page .page-header h1", "line-height: 32px")
        for prop in ["font-size: 24px", "line-height: 32px", "font-weight: 600", "letter-spacing: -0.01em"]:
            self.assertIn(prop, base)
            self.assertIn(prop, chat, f"chat header title missing shared typography: {prop}")
        self.assertNotIn("font-size: 14px", chat)
        self.assertIn("color: var(--dsw-alias-label-primary)", chat)

    def test_narrow_chat_title_follows_page_header_scale(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertIn(".chat-page .page-header h1 { font-size: 22px; line-height: 28px; }", css)
        self.assertIn(".chat-page .page-header h1 { font-size: 20px; line-height: 26px; }", css)
        self.assertIn('<PageHeader title="对话"', CHAT.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
