"""r19: Hermes-style Chat session menu — sidebar, actions, unread/color/export."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import types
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


class SessionMenuIndexTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"
        self.home.mkdir()

    @_guarded
    def test_unread_color_workspace_persist_and_export_markdown(self):
        from fish_harness.conversations import ConversationIndex

        index = ConversationIndex(self.home)
        row = index.create(title="排查登录问题", source="desktop", model="echo", provider="echo")
        sid = row["id"]
        self.assertFalse(row["unread"])
        self.assertIsNone(row["color"])
        log = index.sessions.open(sid)
        log.append("user_message", text="为什么登录失败？")
        log.append("assistant_message", text="因为令牌过期了。")
        index.sync()

        self.assertTrue(index.set_unread(sid, True))
        self.assertTrue(index.set_color(sid, "blue"))
        self.assertTrue(index.set_workspace(sid, "ws-1"))
        self.assertFalse(index.set_unread("missing", True))
        self.assertFalse(index.set_color("missing", "blue"))

        updated = index.get(sid)
        self.assertTrue(updated["unread"])
        self.assertEqual(updated["color"], "blue")
        self.assertEqual(updated["workspace_id"], "ws-1")

        # Reindex after a new message must preserve menu metadata.
        log.append("user_message", text="怎么修复？")
        index.sync()
        preserved = index.get(sid)
        self.assertTrue(preserved["unread"])
        self.assertEqual(preserved["color"], "blue")
        self.assertEqual(preserved["workspace_id"], "ws-1")
        self.assertEqual(preserved["message_count"], 3)

        export = index.export_markdown(sid)
        self.assertEqual(export["session_id"], sid)
        self.assertEqual(export["title"], "排查登录问题")
        self.assertTrue(export["filename"].endswith(".md"))
        self.assertIn("# 排查登录问题", export["markdown"])
        self.assertIn("## 用户", export["markdown"])
        self.assertIn("为什么登录失败？", export["markdown"])
        self.assertIn("## 助手", export["markdown"])
        self.assertIn("因为令牌过期了。", export["markdown"])
        self.assertIn(sid, export["markdown"])
        self.assertIsNone(index.export_markdown("missing"))

        # Clearing title (rename with empty) and clearing color / workspace.
        self.assertTrue(index.rename(sid, ""))
        self.assertTrue(index.set_color(sid, None))
        self.assertTrue(index.set_color(sid, ""))
        self.assertTrue(index.set_workspace(sid, None))
        reopened = ConversationIndex(self.home)
        row2 = reopened.get(sid)
        self.assertEqual(row2["title"], "")
        self.assertIsNone(row2["color"])
        self.assertIsNone(row2["workspace_id"])
        self.assertTrue(row2["unread"])
        self.assertEqual(reopened.export_markdown(sid)["title"], "无标题会话")


class SessionMenuAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_session_menu_api_unread_color_workspace_export_and_clear_rename(self):
        from fish_harness.conversations import ConversationIndex

        status, created = self.call("POST", "/sessions", {"title": "客户工单跟进", "model": "echo",
                                                          "provider": "echo"})
        self.assertEqual(status, 201)
        sid = created["id"]
        log = ConversationIndex(self.home).sessions.open(sid)
        log.append("user_message", text="帮我整理今天的客户工单")
        log.append("assistant_message", text="已整理完成。")
        ConversationIndex(self.home).sync()

        status, payload = self.call("POST", f"/sessions/{sid}/unread", {"unread": True})
        self.assertEqual(status, 200)
        self.assertTrue(payload["unread"])
        status, listing = self.call("GET", "/sessions")
        self.assertEqual(status, 200)
        self.assertTrue(next(r for r in listing if r["id"] == sid)["unread"])
        status, payload = self.call("POST", f"/sessions/{sid}/unread", {"unread": False})
        self.assertEqual(status, 200)
        self.assertFalse(payload["unread"])

        status, payload = self.call("POST", f"/sessions/{sid}/color", {"color": "blue"})
        self.assertEqual(status, 200)
        self.assertEqual(payload["color"], "blue")
        status, listing = self.call("GET", "/sessions")
        self.assertEqual(next(r for r in listing if r["id"] == sid)["color"], "blue")
        status, error = self.call("POST", f"/sessions/{sid}/color", {"color": "rainbow"})
        self.assertEqual(status, 400)
        status, cleared = self.call("POST", f"/sessions/{sid}/color", {"color": None})
        self.assertEqual(status, 200)
        self.assertEqual(cleared["color"], "")
        status, listing = self.call("GET", "/sessions")
        self.assertIsNone(next(r for r in listing if r["id"] == sid)["color"])

        status, moved = self.call("POST", f"/sessions/{sid}/workspace", {"workspace_id": "ws-demo"})
        self.assertEqual(status, 200)
        self.assertEqual(moved["workspace_id"], "ws-demo")
        status, listing = self.call("GET", "/sessions")
        self.assertEqual(next(r for r in listing if r["id"] == sid)["workspace_id"], "ws-demo")
        status, detached = self.call("POST", f"/sessions/{sid}/workspace", {"workspace_id": None})
        self.assertEqual(status, 200)
        self.assertIsNone(detached["workspace_id"])

        status, export = self.call("GET", f"/sessions/{sid}/export")
        self.assertEqual(status, 200)
        self.assertEqual(export["session_id"], sid)
        self.assertEqual(export["title"], "客户工单跟进")
        self.assertIn("帮我整理今天的客户工单", export["markdown"])
        self.assertIn("已整理完成。", export["markdown"])
        self.assertTrue(export["filename"].endswith(".md"))

        status, payload = self.call("POST", f"/sessions/{sid}/rename", {"title": ""})
        self.assertEqual(status, 200)
        status, detail = self.call("GET", f"/sessions/{sid}")
        self.assertEqual(detail["session"]["title"], "")
        status, export = self.call("GET", f"/sessions/{sid}/export")
        self.assertEqual(export["title"], "无标题会话")
        status, error = self.call("POST", f"/sessions/{sid}/rename", {})
        self.assertEqual(status, 400)
        status, error = self.call("GET", "/sessions/missing/export")
        self.assertEqual(status, 404)
        status, error = self.call("POST", "/sessions/missing/unread", {"unread": True})
        self.assertEqual(status, 404)
        status, error = self.call("POST", "/sessions/missing/color", {"color": "red"})
        self.assertEqual(status, 404)
        status, error = self.call("POST", "/sessions/missing/workspace", {"workspace_id": "ws"})
        self.assertEqual(status, 404)

        status, branch = self.call("POST", f"/sessions/{sid}/fork", {})
        self.assertEqual(status, 200)
        self.assertEqual(branch["parent_id"], sid)
        status, pinned = self.call("POST", f"/sessions/{sid}/pin", {"pinned": True})
        self.assertEqual(status, 200)
        status, archived = self.call("POST", f"/sessions/{sid}/archive", {"archived": True})
        self.assertEqual(status, 200)
        status, archived_list = self.call("GET", "/sessions", query={"all": "1"})
        self.assertEqual(status, 200)
        self.assertTrue(next(r for r in archived_list if r["id"] == sid)["archived"])
        status, deleted = self.call("DELETE", f"/sessions/{sid}")
        self.assertEqual(status, 200)
        status, error = self.call("GET", f"/sessions/{sid}")
        self.assertEqual(status, 404)


class SessionMenuUITests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.menu = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_session_menu_copy_and_sidebar_controls(self):
        for text in [
            "会话操作", "重命名…", "置顶", "取消置顶", "标记为未读", "标记为已读",
            "外观", "无颜色", "红色", "蓝色", "复制 ID", "分支", "导出",
            "移动到工作区", "当前目录（无工作区）", "归档", "取消归档", "删除",
            "在终端中打开", "搜索会话…", "已置顶", "已归档会话", "暂无会话",
            "没有会话符合这些筛选条件", "这里的全部已置顶。取消置顶某个对话即可在最近中显示。",
            "筛选会话", "清除搜索", "新建对话", "无标题会话", "刚刚",
            "SessionMenuContent", "ChatSessionSidebar", "SessionSidebarRow",
            "SessionColorPalette", "contextMenu",
        ]:
            self.assertIn(text, self.menu, f"SessionMenuViews missing {text}")
        for text in [
            "ChatSessionSidebar(state: sessionState)", "重命名会话", "留空则清除。",
            "删除会话？", "这将永久删除“", "且无法撤销。", "会话操作",
            "隐藏会话列表", "显示会话列表", "SessionMenuContent(session: session, state: sessionState)",
        ]:
            self.assertIn(text, self.shell, f"ShellViews missing {text}")
        self.assertIn('"$ROOT/desktop/SessionMenuViews.swift"', self.build)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_session_menu_models_api_and_app_actions(self):
        self.assertIn("var unread: Bool?", self.models)
        self.assertIn("var color: String?", self.models)
        self.assertIn("struct SessionExportResponse", self.models)
        for text in ["setSessionUnread", "setSessionColor", "moveSessionWorkspace", "exportSession",
                     "/unread", "/color", "/workspace", "/export"]:
            self.assertIn(text, self.client, f"APIClient missing {text}")
        for text in ["archivedSessions", "setSessionUnread", "setSessionColor",
                     "moveSessionWorkspace", "forkSession", "copySessionId", "exportSession",
                     "openSessionInTerminal", "已标记为未读", "已复制会话 ID", "已导出会话",
                     "已在终端中打开", "已分支会话"]:
            self.assertIn(text, self.app, f"FishHarnessApp missing {text}")


if __name__ == "__main__":
    unittest.main()
