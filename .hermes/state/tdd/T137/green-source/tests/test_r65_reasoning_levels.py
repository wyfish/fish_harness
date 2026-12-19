"""r65: expose all backend reasoning effort levels in the desktop chat composer."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"
sys.path.insert(0, str(ROOT / "src"))


class ReasoningLevelsTests(unittest.TestCase):
    def test_chat_composer_shows_all_seven_chinese_reasoning_levels(self):
        chat = (SRC / "Chat.tsx").read_text(encoding="utf-8")
        m = re.search(r'<select aria-label="推理强度".*?</select>', chat, re.S)
        self.assertIsNotNone(m, "reasoning effort select not found")
        block = m.group(0)
        expected = [
            ('value=""', '推理 · 默认'),
            ('value="none"', '推理 · 关闭'),
            ('value="minimal"', '推理 · 最低'),
            ('value="low"', '推理 · 低'),
            ('value="medium"', '推理 · 中'),
            ('value="high"', '推理 · 高'),
            ('value="xhigh"', '推理 · 最高'),
        ]
        for value, label in expected:
            self.assertIn(value, block, f"missing option {value}")
            self.assertIn(label, block, f"missing label {label}")
        self.assertEqual(block.count("<option"), 7, "expected exactly 7 reasoning options")

    def test_options_match_backend_reasoning_efforts_order(self):
        from fish_harness import desktop_api
        self.assertEqual(
            tuple(desktop_api.REASONING_EFFORTS),
            ("", "none", "minimal", "low", "medium", "high", "xhigh"),
        )


if __name__ == "__main__":
    unittest.main()
