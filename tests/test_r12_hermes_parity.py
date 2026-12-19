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

        with tempfile.TemporaryDirectory() as tmp:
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

        with tempfile.TemporaryDirectory() as tmp:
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

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_plus_menu_offers_files_photos_link_folder(self):
        for label in ["文件和照片", "链接", "文件夹"]:
            self.assertIn(f'Button("{label}…")', self.shell, f"composer + menu missing {label}")
        for fn in ["pickFilesOrPhotos", "pickFolder", "attachLink"]:
            self.assertIn(fn, self.shell, f"composer picker missing {fn}")
        self.assertNotIn('Image(systemName: "paperclip")', self.shell)
        self.assertRegex(self.shell, r'Image\(systemName: "plus"\)')

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_attachment_chips_and_send_refs(self):
        self.assertIn("struct ComposerAttachment", self.models)
        self.assertIn("var chatAttachments: [ComposerAttachment]", self.app)
        self.assertIn("composedText", self.app)
        self.assertIn("@image:", self.app)
        self.assertIn("@file:", self.app)
        self.assertIn("@folder:", self.app)
        self.assertIn("@link:", self.app)
        self.assertIn("chatAttachments = []", self.app)
        self.assertIn("ForEach(model.chatAttachments)", self.shell)
        self.assertIn("移除附件", self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_link_sheet_validates_http_urls(self):
        self.assertIn("showLinkSheet", self.shell)
        self.assertIn("链接地址", self.shell)
        self.assertIn("https://", self.shell)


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

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_primary_navigation_matches_hermes_order(self):
        self.assertIn("case connections, market, library, inbox", self.app)
        self.assertIn(
            "let primarySidebarSections: [AppSection] = [.chat, .agents, .connections, .market, .library, .cron]",
            self.shell,
        )
        sidebar_line = self.shell.split("let primarySidebarSections")[1].split("\n")[0]
        self.assertNotIn(".inbox", sidebar_line, "收件箱应合并进例行任务，不再作为独立侧栏入口")
        self.assertNotIn(".reviews", sidebar_line, "审阅暂时不需要，不应出现在左侧主导航")
        for title in ["连接", "技能与插件", "资源库", "例行任务"]:
            self.assertIn(f'return "{title}"', self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_hermes_pages_exist_and_build_includes_file(self):
        self.assertIn('"$ROOT/desktop/HermesPages.swift"', self.build)
        for view in ["struct ConnectionsView", "struct MarketView", "struct LibraryView", "struct InboxView"]:
            self.assertIn(view, self.pages, f"missing {view}")
        for needle in ["搜索技能与插件", "从 Git 安装", "图片", "文件", "链接", "在访达中显示",
                       "暂无收件", "打开例行任务", "已连接", "推荐连接"]:
            self.assertIn(needle, self.pages, f"HermesPages missing {needle}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_detail_switch_routes_new_sections(self):
        for call in ["ConnectionsView()", "MarketView()", "LibraryView()", "InboxView()"]:
            self.assertIn(call, self.shell, f"ContentView missing route {call}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_library_and_inbox_client_endpoints(self):
        self.assertIn("/library", self.client)
        self.assertIn("/inbox", self.client)
        self.assertIn("struct LibraryItem", self.models)
        self.assertIn("struct InboxItem", self.models)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_agents_page_reflects_hermes_copy_search_import(self):
        for text in ["此设备和已连接机器上的所有智能体", "搜索智能体", "创建智能体",
                     "从文件导入智能体…", "此设备", "AI 账户与密钥"]:
            self.assertIn(text, self.views, f"AgentsView missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_cron_page_reflects_hermes_heading_and_groups(self):
        for text in ["例行任务", "让智能体在你选定的时间自动完成工作，并把结果发给你。",
                     "已计划", "已暂停", "已结束", "新建例行任务"]:
            self.assertIn(text, self.views2, f"CronView missing {text}")


if __name__ == "__main__":
    unittest.main()
