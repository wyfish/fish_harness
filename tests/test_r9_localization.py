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
if __name__ == "__main__":
    unittest.main()
