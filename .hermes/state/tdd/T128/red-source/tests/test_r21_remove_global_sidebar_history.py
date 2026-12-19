"""r21: rollback r20; remove the chat history block under the global left sidebar only."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"


class GlobalSidebarHistoryRemovalTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.menu = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")

    def _sidebar(self) -> str:
        start = self.shell.index("struct SidebarView: View")
        end = self.shell.index("// MARK: - Settings home", start)
        return self.shell[start:end]

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_global_sidebar_has_no_chat_history_block(self):
        sidebar = self._sidebar()
        for removed in [
            "visibleSessions",
            "ForEach(visibleSessions)",
            'Text("对话").font(FishFont.ui).fontWeight(.semibold)',
            "model.createNewSession()",
            "model.openSession(session.id)",
            "model.chatWorkspace",
            'Text(session.title ?? "未命名对话")',
            'Button("当前目录")',
        ]:
            self.assertNotIn(removed, sidebar, f"global SidebarView still renders chat history piece: {removed}")
        # Global navigation, search, settings and backend status stay.
        for kept in [
            "ForEach(visiblePrimary)",
            "SidebarNavRow(section:",
            "model.select(section)",
            "visiblePrimary",
            "搜索设置与页面",
            'Text("设置")',
            "后端 :",
            "model.refreshAll()",
            "model.backendPort",
        ]:
            self.assertIn(kept, sidebar, f"global SidebarView lost piece: {kept}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_r20_rollback_restored_chat_view_session_sidebar(self):
        chat = self.shell[self.shell.index("struct ChatView: View"):]
        for kept in [
            "ChatSessionSidebar(state: sessionState)",
            "sessionState.showSidebar",
            "隐藏会话列表",
            "显示会话列表",
            "SessionMenuContent(session: session, state: sessionState)",
            "重命名会话",
            "删除会话？",
        ]:
            self.assertIn(kept, chat, f"ChatView session sidebar/menu not restored: {kept}")
        for kept in [
            "struct ChatSessionSidebar",
            "struct SessionSidebarRow",
            "搜索会话…",
            "已归档会话",
            "这里的全部已置顶。取消置顶某个对话即可在最近中显示。",
            "struct SessionMenuContent",
        ]:
            self.assertIn(kept, self.menu, f"SessionMenuViews sidebar component not restored: {kept}")


if __name__ == "__main__":
    unittest.main()
