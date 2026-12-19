"""r30: responsive desktop layout — adaptive two-axis scrolling, adaptive headers/toolbars, font-scale resilience."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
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


class ResponsiveLayoutSourceTests(unittest.TestCase):
    def setUp(self):
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.hermes = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.connections = (DESKTOP / "ConnectionsViews.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.appearance = (DESKTOP / "AppearanceSettingsView.swift").read_text(encoding="utf-8")
        self.agents = (DESKTOP / "AgentsEditor.swift").read_text(encoding="utf-8")
        self.composer = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_adaptive_scroll_helpers_and_header(self):
        for text in ["struct AdaptiveScrollView", "GeometryReader { geo in",
                     "ScrollView([.horizontal, .vertical])",
                     "content\n                    .frame(minWidth: geo.size.width, alignment: .topLeading)",
                     "struct ResponsiveBar", "ViewThatFits(in: .horizontal)",
                     "ScrollView(.horizontal, showsIndicators: true)",
                     "content.fixedSize(horizontal: true, vertical: false)"]:
            self.assertTrue(text in self.views, f"Views.swift missing {text}")
        # PageHeader adapts: horizontal HStack when it fits, stacked + horizontally
        # scrollable trailing actions when narrow or font scale grows.
        self.assertIn("private var titleBlock: some View", self.views)
        self.assertIn("trailing().fixedSize(horizontal: true, vertical: false)", self.views)
        self.assertIn("fixedSize(horizontal: false, vertical: true)", self.views)
        # Long values in KeyValueRow scroll horizontally instead of clipping.
        self.assertIn("ScrollView(.horizontal, showsIndicators: false)", self.views)
        self.assertIn("Text(value)\n                    .textSelection(.enabled)\n                    .fixedSize(horizontal: true, vertical: false)", self.views)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_chat_composer_right_panel_and_terminal_adapt(self):
        for text in ["GeometryReader { geo in", "min(256, max(150, geo.size.width * 0.24))",
                     "let maxRightWidth: CGFloat = min(", "rightPanelDragStart: CGFloat?",
                     "rightPanelResizeHandle(totalWidth: geo.size.width", ".frame(width: rightWidth)",
                     "ResponsiveBar {\n            HStack(spacing: 10) {\n                Button {\n                    sessionState.showSidebar.toggle()",
                     "Label(\"工作区：\\(workspaceLabel)\", systemImage: \"folder\")",
                     "ResponsiveBar {\n                HStack(spacing: 8) {\n                    modelChip\n                    reasoningChip"]:
            self.assertTrue(text in self.shell, f"ShellViews missing {text}")
        self.assertIn("@Published var rightPanelWidth: Double", self.appearance)
        self.assertNotIn("geo.size.width >= 640", self.shell)
        self.assertNotIn("geo.size.width >= 720", self.shell)
        for text in ["AdaptiveScrollView {", "filePreview", "changesPane", "filesPane",
                     "TerminalSurface(", "onSend: { keys in model.sendTerminalKeys(keys, tabId: id) }",
                     "resizeTerminal(tabId: id, cols: cols, rows: rows)",
                     "ScrollView(.horizontal, showsIndicators: false) {\n                    HStack(spacing: 4) {\n                        ForEach(tabs, id: \\.id)",
                     "ResponsiveBar {\n            HStack(spacing: 6) {\n                Circle()\n                    .fill(model.terminalAlive",
                     "ViewThatFits(in: .horizontal) {", ".frame(minWidth: 220, maxWidth: .infinity, maxHeight: .infinity)"]:
            self.assertTrue(text in self.panel, f"WorkspacePanelViews missing {text}")
        for text in ["ScrollView(.horizontal, showsIndicators: false) {\n                    Text(call.arguments)",
                     "ScrollView([.horizontal, .vertical]) {\n                    Text(result)"]:
            self.assertTrue(text in self.composer, f"ComposerExtras missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_all_pages_use_adaptive_scroll_and_responsive_toolbars(self):
        for name, text in [("Views2", self.views2), ("HermesPages", self.hermes),
                           ("ConnectionsViews", self.connections), ("AgentsEditor", self.agents),
                           ("AppearanceSettingsView", self.appearance)]:
            self.assertGreaterEqual(text.count("AdaptiveScrollView {"), 1, f"{name} has no AdaptiveScrollView")
        self.assertGreaterEqual(self.views.count("AdaptiveScrollView {"), 3)
        for text in ["ResponsiveBar {\n                HStack(spacing: 10) {\n                    Button(\"从文件夹安装…\") {",
                     "ResponsiveBar {\n                    HStack {\n                        TextField(\"技能源名称\"",
                     "ResponsiveBar {\n                        HStack(spacing: 10) {\n                            Text(\"提供商\")",
                     "ResponsiveBar {\n                        HStack(spacing: 10) {\n                            Text(\"已选模型\")"]:
            self.assertTrue(text in self.views2, f"Views2 missing {text}")
        for text in ["ResponsiveBar {\n                HStack(spacing: 8) {\n                    HStack(spacing: 6) {\n                        Image(systemName: \"magnifyingglass\").foregroundStyle(.secondary)\n                        TextField(\"搜索技能与插件\"",
                     "ResponsiveBar {\n                    HStack(spacing: 8) {\n                        Picker(\"安装类型\"",
                     "ResponsiveBar {\n                HStack(spacing: 8) {\n                    libTab(\"全部\"",
                     "ResponsiveBar {\n            HStack {\n                HStack(spacing: 6) {\n                    Image(systemName: \"magnifyingglass\").foregroundStyle(.secondary)\n                    TextField(\"搜索收件\""]:
            self.assertTrue(text in self.hermes, f"HermesPages missing {text}")
        self.assertIn("ResponsiveBar {\n        HStack(spacing: 8) {\n            HStack(spacing: 6) {\n                Image(systemName: \"magnifyingglass\").foregroundStyle(.secondary)\n                TextField(\"搜索连接\"", self.connections)
        self.assertIn("ResponsiveBar {\n                            HStack {\n                                Button(\"在对话中打开\")", self.views)
        # Window can shrink to a compact size, is freely resizable (min-size based),
        # and the adaptive layer prevents content-driven window growth.
        for text in [".frame(minWidth: 1200, minHeight: 620)", ".windowResizability(.contentMinSize)"]:
            self.assertTrue(text in self.app, f"FishHarnessApp missing {text}")
        for text in ["ResponsiveBar {\n            HStack(spacing: 14) {\n                Label(workspaceLabel, systemImage: \"folder\")",
                     "AdaptiveScrollView {\n                VStack(alignment: .leading, spacing: 18) {\n                    if state.showBanner"]:
            self.assertTrue(text in self.shell, f"ShellViews missing {text}")


if __name__ == "__main__":
    unittest.main()
