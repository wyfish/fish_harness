"""T31 (r9): Desktop Chinese UI localization regression checks."""
from __future__ import annotations

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"
CJK = re.compile(r"[\u4e00-\u9fff]")


class DesktopLocalizationTests(unittest.TestCase):
    def _sources(self):
        return {path.name: path.read_text(encoding="utf-8")
                for path in sorted(DESKTOP.glob("*.swift"))}

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_sidebar_sections_and_key_pages_are_chinese(self):
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        expected_titles = ["对话", "概览", "会话", "智能体", "工作区", "定时任务", "技能",
                           "插件", "网关", "配置"]
        for title in expected_titles:
            self.assertIn(f'return "{title}"', app, f"sidebar title missing: {title}")
        sources = "\n".join(self._sources().values())
        for header in ["模型与提供商", "配置", "工作区", "定时任务", "技能", "插件", "智能体"]:
            self.assertIn(header, sources, f"missing localized page header: {header}")

    def test_no_legacy_english_ui_phrases(self):
        sources = self._sources()
        joined = "\n".join(sources.values())
        forbidden = [
            'PageHeader("Chat"', 'PageHeader("Overview"', 'PageHeader("Sessions"',
            'PageHeader("Agents"', 'PageHeader("Workspaces"', 'PageHeader("Cron"',
            'PageHeader("Skills"', 'PageHeader("Plugins"', 'PageHeader("Profiles"',
            'PageHeader("Gateway"', 'PageHeader("Config"', 'PageHeader("Models & Providers"',
            '"Models & Providers"', '"Add provider"', '"Run doctor"', '"New chat"',
            '"New Chat"', '"Starting fish_harness backend…"', '"Backend failed"',
            '"Dismiss"', '"Refresh"', '"Remove"', '"Delete"', '"Save"', '"Cancel"',
            '"Untitled"', '"Thinking…"', '"Message the agent…"', '"Send"',
            '"Select a session', '"New workspace"', '"Create workspace"',
            '"New scheduled job"', '"Execution log"', '"Create job"',
            '"Install folder…"', '"Install zip…"', '"Add MCP server"', '"Skill audit"',
            '"Open Data Folder"', '"Open Documentation"', '"New Session"',
            '"Reasoning:', '"Model: ', '"Default (provider)"', '"Reset to global default"',
            '"Preview"', '"Profile details"', '"New profile"', '"Open profiles folder"',
            '"No matching settings."', '"Click “Run doctor”', '"Show raw config editor"',
            '"Advanced: raw config & diagnostics"', '"Search settings',
            '"Hermes provider & model catalog"', '"Configured providers',
            '"Hermes import completed"', '"Bundled from Hermes', '"No catalog matches."',
            '"Use in form"', '"Add all models"', '"Use model"', '"Save key"', '"Sync from /models"',
            '"Add model"', '"Edit provider:', '"Save changes"', '"Add MCP server"',
            '"Gateway adapters run inside', 'backed by', 'fish_harness desktop · native macOS client',
        ]
        hits = [phrase for phrase in forbidden if phrase in joined]
        self.assertEqual(hits, [], f"legacy English UI phrases remain: {hits}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_swift_files_have_no_empty_or_broken_chinese_placeholders(self):
        for name, text in self._sources().items():
            self.assertNotIn('Text("")', text.replace('Text("") }', ''), name) if name != "Views.swift" else None
            # Ensure no accidental replacement characters or unfinished format strings
            self.assertNotIn("\ufffd", text, name)
        views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.assertIn("模型与提供商", views2)
        self.assertIn("当前模型", views2)
        self.assertIn("Hermes 提供商与模型目录", views2)
        self.assertIn("高级：原始配置与诊断", views2)

    def test_config_schema_labels_are_chinese(self):
        from fish_harness.configschema import build_config_schema

        schema = build_config_schema({}, {})
        self.assertTrue(schema["groups"])
        for group in schema["groups"]:
            self.assertTrue(CJK.search(group["title"]), group["title"])
            for field in group["fields"]:
                self.assertTrue(CJK.search(field["label"]), f"field label not Chinese: {field['key']} -> {field['label']}")
                self.assertTrue(CJK.search(field["description"]),
                                f"field description not Chinese: {field['key']}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_code_and_technical_identifiers_preserved(self):
        sources = "\n".join(self._sources().values())
        for token in ["chat_completions", "codex_responses", "anthropic_messages",
                      "base_url", "key_env", "api_mode", "default_model", "/providers",
                      "/config/schema", "/sessions/"]:
            self.assertIn(token, sources, f"technical token disappeared: {token}")


if __name__ == "__main__":
    unittest.main()
