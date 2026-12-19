"""T33 (r10): Hermes Desktop-referenced shell/chat frontend structure checks."""
from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
BUILD = ROOT / "scripts" / "build_desktop_app.sh"


class HermesShellTests(unittest.TestCase):
    def setUp(self):
        self.shell_path = DESKTOP / "ShellViews.swift"
        self.assertTrue(self.shell_path.is_file(), "desktop/ShellViews.swift missing")
        self.shell = self.shell_path.read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_build_script_includes_shell_file(self):
        build = BUILD.read_text(encoding="utf-8")
        self.assertIn("desktop/ShellViews.swift", build)
        self.assertIn('"$ROOT/desktop/ShellViews.swift"', build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_settings_section_and_home_groups(self):
        self.assertIn("case appearance, settings", self.app)
        self.assertIn('case .settings: return "设置"', self.app)
        for text in ["struct SettingsHomeView", "搜索设置", "你的模型", "模型与提供商",
                     "上下文、压缩", "这些设置适用于所有智能体", "前往智能体",
                     "智能体与工作区", "数据与工作区", "返回设置"]:
            if text == "模型与提供商":
                self.assertIn(text, self.shell)
            elif text == "上下文、压缩":
                self.assertIn("上下文、压缩", self.shell)
            elif text == "返回设置":
                self.assertIn("返回设置", self.shell)
            else:
                self.assertIn(text, self.shell if text != "case settings" else self.app)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_sidebar_hermes_navigation_and_sessions(self):
        for label in ["连接", "资源库", "例行任务", "收件箱", "新建对话", "当前目录"]:
            self.assertIn(f'"{label}"', self.shell, f"sidebar label missing: {label}")
        self.assertIn("primarySidebarSections", self.shell)
        self.assertIn("SidebarNavRow", self.shell)
        self.assertIn("openSession", self.shell)
        self.assertIn("statusBar", self.shell.replace("StatusBarView", "statusBar"))

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_hermes_style_composer_and_model_picker(self):
        for text in ["给 Fish 发消息", "模型 ·", "推理 ·", "ModelPickerPopover",
                     "搜索模型", "所有提供商", "自定义模型", "隐藏右侧栏", "RightOverviewPanel",
                     "StatusBarView", "有什么可以帮你的"]:
            self.assertIn(text, self.shell, f"composer/picker element missing: {text}")
        self.assertNotIn("Message the agent", self.shell)
        # old ChatView & SidebarView/ContentView definitions removed from Views.swift
        self.assertNotIn("struct ContentView: View", self.views)
        self.assertNotIn("struct SidebarView: View", self.views)
        self.assertNotIn("struct ChatView: View", self.views)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_fish_features_preserved(self):
        joined = self.shell + "\n" + self.views
        for token in ["compactCurrentSession", "setChatModel", "setChatReasoningEffort",
                      "chatWorkspace", "chatAgent", "sessions", "setModel"]:
            self.assertIn(token, joined, f"feature hook missing: {token}")


if __name__ == "__main__":
    unittest.main()
