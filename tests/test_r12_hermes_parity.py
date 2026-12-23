"""r12 Hermes Desktop page-by-page parity + composer '+' attachment menu."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"
BUILD = ROOT / "scripts" / "build_desktop_app.sh"


class LibraryInboxAPITests(unittest.TestCase):
    def test_library_endpoint_scans_images_files_and_session_links(self):
        from fish_harness import desktop_api

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            base = pathlib.Path(tmp)
            home = base / "home"
            work = base / "work"
            (home / "sessions").mkdir(parents=True)
            work.mkdir()
            (work / "diagram.png").write_bytes(b"png-bytes")
            (work / "readme.md").write_text("# 说明\n", encoding="utf-8")
            (work / "nested").mkdir()
            (work / "nested" / "report.txt").write_text("hello", encoding="utf-8")
            (home / "sessions" / "s1.jsonl").write_text(
                json.dumps({"type": "user_message", "text": "see https://example.com/a"}) + "\n",
                encoding="utf-8",
            )
            console = types.SimpleNamespace(home=str(home), cwd=str(work), config={})
            status, payload = desktop_api.dispatch(console, "GET", "/library", {}, {})
            self.assertEqual(status, 200)
            self.assertEqual(payload["root"], str(work))
            images = {item["label"] for item in payload["images"]}
            self.assertIn("diagram.png", images)
            files = {item["label"] for item in payload["files"]}
            self.assertTrue({"diagram.png", "readme.md", "report.txt"} <= files)
            links = {item["value"] for item in payload["links"]}
            self.assertIn("https://example.com/a", links)

    def test_inbox_endpoint_lists_cron_runs_with_unread_errors(self):
        from fish_harness import desktop_api

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            home = pathlib.Path(tmp) / "home"
            (home / "cron").mkdir(parents=True)
            (home / "cron" / "jobs.json").write_text(
                json.dumps(
                    {
                        "jobs": {
                            "j1": {
                                "id": "j1", "name": "每日巡检", "state": "scheduled",
                                "schedule_display": "每 30 分钟", "last_run_at": "2026-12-18T10:00:00+00:00",
                                "last_status": "error", "last_error": "boom",
                            },
                            "j2": {
                                "id": "j2", "name": "从未运行", "state": "scheduled",
                                "schedule_display": "每 1 小时",
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )
            console = types.SimpleNamespace(home=str(home), cwd=str(home), config={})
            status, payload = desktop_api.dispatch(console, "GET", "/inbox", {}, {})
            self.assertEqual(status, 200)
            self.assertEqual(len(payload["items"]), 1)
            item = payload["items"][0]
            self.assertEqual(item["title"], "每日巡检")
            self.assertEqual(item["status"], "error")
            self.assertEqual(item["last_error"], "boom")
            self.assertTrue(item["unread"])
            self.assertEqual(payload["unread"], 1)


class ComposerPlusMenuTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
class NavigationAndPagesTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.pages_path = DESKTOP / "HermesPages.swift"
        self.pages = self.pages_path.read_text(encoding="utf-8") if self.pages_path.is_file() else ""
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.build = BUILD.read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
