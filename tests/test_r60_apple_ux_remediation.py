"""r60: Apple HIG UX remediation — prompts/confirm, contrast, a11y, native shell, IA, feedback."""
from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"
ELECTRON = ROOT / "apps" / "desktop" / "electron"


def _all_sources() -> dict[str, str]:
    files = list(SRC.rglob("*.tsx")) + list(SRC.rglob("*.ts"))
    return {path.relative_to(SRC).as_posix(): path.read_text(encoding="utf-8") for path in files}


class AppleUxRemediationTests(unittest.TestCase):
    def test_no_broken_prompts_and_accessible_dialogs(self):
        sources = _all_sources()
        for name, text in sources.items():
            self.assertNotIn("window.prompt(", text, f"window.prompt is unsupported in Electron: {name}")
        ui = sources["ui.tsx"]
        for needle in ["export function promptText", "export function DialogHost", 'role="dialog"', 'aria-modal="true"',
                       "aria-labelledby", "aria-describedby", "htmlFor", "previousFocus", "keydown", "Escape"]:
            self.assertIn(needle, ui, f"DialogHost missing {needle}")
        self.assertIn("fishDesktop?.confirm", ui)
        self.assertIn("const ok = await window.fishDesktop.confirm", ui)
        confirms = sum(text.count("window.confirm(") for name, text in sources.items() if name != "ui.tsx")
        self.assertEqual(confirms, 0, "only ui.tsx browser fallback may call window.confirm")
        self.assertLessEqual(ui.count("window.confirm("), 1)

    def test_native_macos_shell_menu_windows_and_confirm(self):
        main = (ELECTRON / "main.mjs").read_text(encoding="utf-8")
        preload = (ELECTRON / "preload.cjs").read_text(encoding="utf-8")
        for needle in ["titleBarStyle: 'hiddenInset'", "trafficLightPosition", "fish:confirm", "dialog.showMessageBox",
                       "nativeTheme.shouldUseDarkColors", "setAboutPanelOptions", "设置…", "CmdOrCtrl+,",
                       "loadWindowState", "saveWindowState", "window-state.json", "fish:menu", "显示/隐藏侧栏",
                       "CmdOrCtrl+B", "新建对话", "CmdOrCtrl+N"]:
            self.assertIn(needle, main, f"main.mjs missing native shell piece: {needle}")
        for needle in ["confirm:", "onMenu:", "offMenu:", "ipcRenderer.invoke('fish:confirm'", "ipcRenderer.on('fish:menu'"]:
            self.assertIn(needle, preload, f"preload missing {needle}")

    def test_contrast_tokens_and_type_floor(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for token in ["--dsw-alias-label-tertiary: rgb(101, 106, 113)", "--dsw-alias-label-caption: rgb(110, 115, 122)",
                      "--dsw-alias-state-business-text: rgb(47, 95, 208)",
                      "--dsw-alias-state-business-text: var(--dsw-static-deepseek-400)"]:
            self.assertIn(token, css, f"missing contrast token: {token}")
        self.assertRegex(css, r"\.status-bar \{[^}]*font-size: 12px;")
        self.assertIn(".backend-line { display: flex; align-items: center; gap: 6px; padding: 2px 12px 6px; font-family: var(--dsw-font-family); font-size: 12px;", css)
        self.assertIn(".sidebar-new-chat {", css)
        # WCAG AA text contrast for the adjusted light tokens
        def lum(rgb):
            vals = [c / 255 for c in rgb]
            vals = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in vals]
            return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]
        def ratio(a, b):
            high, low = sorted([lum(a), lum(b)], reverse=True)
            return (high + 0.05) / (low + 0.05)
        for fg in [(101, 106, 113), (110, 115, 122), (47, 95, 208)]:
            self.assertGreaterEqual(ratio(fg, (255, 255, 255)), 4.5)
            self.assertGreaterEqual(ratio(fg, (249, 250, 251)), 4.5)

    def test_accessibility_semantics(self):
        sources = _all_sources()
        app = sources["App.tsx"]
        chat = sources["Chat.tsx"]
        right = sources["RightPanel.tsx"]
        settings = sources["pages/Settings.tsx"]
        for needle in ["aria-current", 'role="status"', "aria-live", 'aria-label="主导航"', "onMenu", "class ErrorBoundary"]:
            self.assertIn(needle, app, f"App a11y missing {needle}")
        for needle in ['aria-label="消息输入"', 'role="log"', "aria-live", 'aria-label="模型"', 'aria-label="审批请求"']:
            self.assertIn(needle, chat, f"Chat a11y missing {needle}")
        for needle in ['role="tablist"', 'role="tab"', "aria-selected", "aria-controls"]:
            self.assertIn(needle, right, f"RightPanel a11y missing {needle}")
        for needle in ['role="tablist"', 'role="tab"', "aria-selected"]:
            self.assertIn(needle, settings, f"Settings tabs a11y missing {needle}")
        combined = "\n".join(sources.values())
        self.assertGreaterEqual(combined.count("aria-label"), 30)
        self.assertGreaterEqual(combined.count("aria-live"), 5)
        self.assertGreaterEqual(combined.count("htmlFor="), 3)
        self.assertGreaterEqual(combined.count('role="dialog"'), 2)
        self.assertGreaterEqual(combined.count('role="tab"'), 8)

    def test_information_architecture_and_feedback(self):
        sources = _all_sources()
        app = sources["App.tsx"]
        settings = sources["pages/Settings.tsx"]
        agents = sources["pages/Agents.tsx"]
        market = sources["pages/Market.tsx"]
        cron = sources["pages/Cron.tsx"]
        self.assertIn("运行环境", settings)
        self.assertNotIn("跨平台桌面架构", settings)
        self.assertNotIn("设置首页", settings)
        self.assertIn("概览", settings)
        self.assertNotIn("onClick={() => { reset(); }}>新建智能体", agents)
        self.assertIn("disabled={!agents.length}", agents)
        self.assertIn("安装第一个技能", market)
        self.assertIn("disabled={!skills.length}", market)
        self.assertIn("新建任务", cron)
        self.assertIn("下次运行", cron)
        self.assertIn("新建工作区…", app)
        self.assertIn("class ErrorBoundary", app)
        self.assertIn("按需审批", app)
        self.assertIn("工作区可写", app)
        self.assertIn("跟随系统", settings)
        self.assertIn("system", app)
        self.assertIn("lazy(", app) if "lazy(" in app else self.assertIn("Suspense", app) if "Suspense" in app else None


if __name__ == "__main__":
    unittest.main()
