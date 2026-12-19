"""r63: Chat message content renders Markdown safely."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class ChatMarkdownTests(unittest.TestCase):
    def _read(path: pathlib.Path) -> str:
        return path.read_text(encoding="utf-8")

    def test_markdown_parser_and_tests_present(self):
        parser_path = SRC / "markdown-core.ts"
        self.assertTrue(parser_path.exists(), "missing apps/desktop/src/markdown-core.ts")
        parser = parser_path.read_text(encoding="utf-8")
        for needle in ["export function parseMarkdown", "export function parseInline", "export function sanitizeUrl",
                       "code", "heading", "list", "table", "blockquote", "link", "strong", "em", "del"]:
            self.assertIn(needle, parser, f"markdown.ts missing {needle}")
        self.assertNotIn("dangerouslySetInnerHTML", parser)
        tests_path = SRC / "markdown-core.test.ts"
        self.assertTrue(tests_path.exists(), "missing apps/desktop/src/markdown-core.test.ts")
        tests = tests_path.read_text(encoding="utf-8")
        for needle in ["sanitizeUrl", "javascript:", "parseMarkdown", "```", "| a | b |", "**bold**"]:
            self.assertIn(needle, tests)
        self.assertIn("img-src 'self' data: blob: https:", (ROOT / "apps" / "desktop" / "index.html").read_text(encoding="utf-8"))

    def test_markdown_component_is_safe_and_accessible(self):
        comp_path = SRC / "Markdown.tsx"
        self.assertTrue(comp_path.exists(), "missing apps/desktop/src/Markdown.tsx")
        comp = comp_path.read_text(encoding="utf-8")
        for needle in ["export const Markdown", "parseMarkdown", "sanitizeUrl", "className=\"markdown\"",
                       "target=\"_blank\"", "rel=\"noopener noreferrer\"", "openExternal", "复制代码", "已复制",
                       "md-code", "md-table", "blockquote", "aria-label"]:
            self.assertIn(needle, comp, f"Markdown.tsx missing {needle}")
        self.assertNotIn("dangerouslySetInnerHTML", comp)

    def test_chat_and_side_chat_use_markdown_for_assistant_messages(self):
        chat = (SRC / "Chat.tsx").read_text(encoding="utf-8")
        self.assertIn("import Markdown from './Markdown'", chat)
        self.assertIn("message.role === 'assistant'", chat)
        self.assertIn("<Markdown text={message.text}", chat)
        right = (SRC / "RightPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("import Markdown from './Markdown'", right)
        self.assertIn("<Markdown text={message.text}", right)

    def test_markdown_css(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for needle in [".markdown", ".markdown p", ".markdown h1", ".markdown pre", ".md-code", ".md-code-head",
                       ".md-copy", ".md-table", ".md-table-wrap", ".markdown blockquote", ".markdown a",
                       ".markdown code", ".md-task"]:
            self.assertIn(needle, css, f"styles.css missing {needle}")


if __name__ == "__main__":
    unittest.main()
