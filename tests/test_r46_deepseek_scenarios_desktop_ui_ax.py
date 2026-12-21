"""r46: DeepSeek scenario E2E script + desktop UI wiring + AX/snapshot page regression."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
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


class DeepSeekScenarioScriptTests(unittest.TestCase):
    def test_deepseek_scenarios_script_covers_required_paths(self):
        script = ROOT / "scripts" / "e2e" / "deepseek_scenarios_e2e.py"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        for needle in ["stream", "approval", "compact", "concurrent", "invalid",
                       "DEEPSEEK_STREAM", "DEEPSEEK_APPROVAL", "DEEPSEEK_CANCEL",
                       "DEEPSEEK_CONCURRENT_A", "DEEPSEEK_CONCURRENT_B",
                       "SKIP DeepSeek", "DEEPSEEK_API_KEY"]:
            self.assertIn(needle, text, f"deepseek scenario script missing {needle}")


class DesktopCapabilityUITests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.hermes = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.entry = (DESKTOP / "AppEntry.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
        self.oauth_path = DESKTOP / "ConnectorOAuthViews.swift"
        self.oauth = self.oauth_path.read_text(encoding="utf-8") if self.oauth_path.is_file() else ""
if __name__ == "__main__":
    unittest.main()
