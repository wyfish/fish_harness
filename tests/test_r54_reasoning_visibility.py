"""r54: hide model reasoning by default; opt in via model config (show_reasoning)."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
sys.path.insert(0, str(ROOT / "src"))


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


class ReasoningVisibilityTests(unittest.TestCase):
    @_guarded
    def test_config_default_and_schema_field(self):
        from fish_harness.config import DEFAULTS
        from fish_harness.configschema import build_config_schema
        self.assertIs(DEFAULTS.get("show_reasoning"), False)
        schema = build_config_schema({}, {"show_reasoning": False})
        fields = [f for g in schema["groups"] for f in g["fields"]]
        field = next((f for f in fields if f["key"] == "show_reasoning"), None)
        self.assertIsNotNone(field, "show_reasoning config schema field missing")
        self.assertEqual(field["type"], "bool")
        self.assertEqual(field["default"], False)
        self.assertIn("显示思考过程", field["label"])

    @_guarded
    def test_electron_bubble_hides_reasoning_by_default(self):
        chat = (ROOT / "apps" / "desktop" / "src" / "Chat.tsx").read_text(encoding="utf-8")
        config_page = (ROOT / "apps" / "desktop" / "src" / "pages" / "Config.tsx").read_text(encoding="utf-8")
        self.assertIn("function MessageBubble({ message, showReasoning }", chat)
        self.assertIn("showReasoning && message.reasoning", chat)
        self.assertIn("schema?.values?.show_reasoning", chat)
        self.assertIn("configSchema()", chat)
        self.assertIn("configSchema()", config_page)
        self.assertTrue("show_reasoning" in chat or "show_reasoning" in config_page)

if __name__ == "__main__":
    unittest.main()
