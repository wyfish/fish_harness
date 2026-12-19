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
    def test_swift_bubble_hides_reasoning_by_default(self):
        views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        bubble = views[views.index("struct MessageBubble"):]
        bubble = bubble[:bubble.index("final class ChatViewState")]
        self.assertIn("var showReasoning: Bool = false", bubble)
        self.assertIn("if showReasoning, let reasoning = message.reasoning, !reasoning.isEmpty", bubble)
        self.assertIn("showReasoning: model.showReasoning", shell)
        self.assertIn('configValues["show_reasoning"]?.boolValue ?? false', app)
        self.assertIn("var showReasoning: Bool", app)


if __name__ == "__main__":
    unittest.main()
