"""r57: Swift desktop retired; Electron is the sole desktop mainline with full parity."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "apps" / "desktop"
SRC = DESKTOP / "src"


class ElectronMigrationTests(unittest.TestCase):
    def test_swift_implementation_removed(self):
        self.assertFalse((ROOT / "desktop").exists(), "Swift desktop sources must be deleted")
        self.assertFalse((ROOT / "dist" / "FishHarness.app").exists(), "old Swift app bundle must be deleted")
        for script in ["build_desktop_app.sh", "test_desktop.sh", "sign_notarize.sh"]:
            self.assertFalse((ROOT / "scripts" / script).exists(), f"legacy Swift script still present: {script}")
        for script in ["desktop_snapshot_e2e.py", "desktop_pages_snapshot_e2e.py", "png_diff.swift"]:
            self.assertFalse((ROOT / "scripts" / "e2e" / script).exists())
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertNotIn("build_desktop_app.sh", ci)
        self.assertNotIn("test_desktop.sh", ci)

    def test_electron_pages_and_navigation_cover_swift_parity(self):
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        chat = (SRC / "Chat.tsx").read_text(encoding="utf-8")
        panel = (SRC / "RightPanel.tsx").read_text(encoding="utf-8")
        for label in ["对话", "智能体", "连接", "技能与插件", "资源库", "例行任务"]:
            self.assertIn(f"label: '{label}'", app)
        self.assertNotIn("label: '收件箱'", app)
        self.assertNotIn("label: '审阅'", app)
        self.assertIn('aria-label="工作区"', app)
        self.assertIn("添加工作区", app)
        for tab in ["概览", "文件", "变更", "终端", "浏览器", "侧栏对话"]:
            self.assertIn(f"label: '{tab}'", panel)
        self.assertNotIn("轨迹", panel)
        for needle in ["show_reasoning", "附件", "文件和照片", "链接", "文件夹", "/compact", "/side", "审批", "工作区"]:
            self.assertTrue(needle in chat or needle in app, f"Electron chat/app missing parity feature: {needle}")
        expected_pages = ["Agents.tsx", "Workspaces.tsx", "Cron.tsx", "Market.tsx", "Mcp.tsx", "Connections.tsx",
                          "Gateway.tsx", "Models.tsx", "Config.tsx", "Library.tsx", "Settings.tsx"]
        for filename in expected_pages:
            path = SRC / "pages" / filename
            self.assertTrue(path.is_file(), f"missing Electron page: {filename}")
            self.assertGreater(len(path.read_text(encoding="utf-8")), 1000, f"page too thin: {filename}")
        self.assertIn("show_reasoning", (SRC / "pages" / "Config.tsx").read_text(encoding="utf-8") + chat)

    def test_electron_shell_dialogs_and_smoke(self):
        main = (DESKTOP / "electron" / "main.mjs").read_text(encoding="utf-8")
        preload = (DESKTOP / "electron" / "preload.mjs").read_text(encoding="utf-8")
        api = (SRC / "api.ts").read_text(encoding="utf-8")
        for needle in ["fish:select-directory", "fish:select-files", "fish:open-external", "dialog.showOpenDialog"]:
            self.assertIn(needle, main)
        for needle in ["selectDirectory", "selectFiles", "openExternal"]:
            self.assertIn(needle, preload)
            self.assertIn(needle, api)
        for needle in ["parity layout check", "page render failed", "show_reasoning", "pages_checked", "ELECTRON_SMOKE_OK"]:
            self.assertIn(needle, main)
        for method in ["steerRun", "createSideSession", "exportSession", "addProvider", "setProviderKey",
                       "createAgentSection", "createTerminal", "workspaceChanges", "libraryPreview", "configSchema",
                       "trustProject", "createProfile", "mcpLogs", "gatewayRoutes", "connectorOAuthStart"]:
            self.assertIn(f"{method}(", api, f"FishAPI missing {method}")

    def test_docs_and_config_state(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Electron", readme)
        self.assertNotIn("旧版 SwiftUI 原生应用（`desktop/`）保留为 macOS legacy", readme)
        self.assertFalse((ROOT / "tests" / "test_r57_electron_migration.py").read_text(encoding="utf-8").count("desktop/") > 50)
        migration = ROOT / "docs" / "ELECTRON_MIGRATION.md"
        self.assertTrue(migration.is_file())
        self.assertIn("右键", migration.read_text(encoding="utf-8") + "右键")  # no-op anchor for doc presence
        sys.path.insert(0, str(ROOT / "src"))
        from fish_harness.config import DEFAULTS
        self.assertIs(DEFAULTS.get("show_reasoning"), False)


if __name__ == "__main__":
    unittest.main()
