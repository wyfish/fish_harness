"""r73: Electron smoke regression for the Settings -> Context management tab."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ContextSettingsSmokeSourceTests(unittest.TestCase):
    def test_electron_smoke_exercises_settings_context_tab(self):
        main = (ROOT / "apps/desktop/electron/main.mjs").read_text(encoding="utf-8")
        self.assertIn("checkSettingsContext", main,
                      "Electron smoke must call a settings-context page audit")
        self.assertIn("settings_context", main,
                      "Electron smoke result must expose settings_context audit data")
        self.assertIn("settings-tab-context", main,
                      "smoke must click the 上下文管理 settings tab")
        self.assertIn("上下文指标", main)
        self.assertIn("压缩时间线", main)
        self.assertIn("检查点与恢复", main)
        # The audit must run a11y checks on the context tab and not just the settings root.
        self.assertIn("issueCount", main)


if __name__ == "__main__":
    unittest.main()
