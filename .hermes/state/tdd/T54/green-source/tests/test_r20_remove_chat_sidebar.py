"""r20: remove the always-visible conversation history list from the chat left side."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"


class RemoveChatSidebarTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.menu = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")

    def test_chat_view_has_no_embedded_history_sidebar(self):
        chat = self.shell[self.shell.index("struct ChatView: View"):]
        for removed in [
            "ChatSessionSidebar(state: sessionState)",
            "sessionState.showSidebar",
            "sidebar.left",
            "隐藏会话列表",
            "显示会话列表",
            "SessionSidebarRow",
        ]:
            self.assertNotIn(removed, chat, f"ChatView still renders history sidebar: {removed}")

    def test_sidebar_components_removed_but_session_menu_remains(self):
        for removed in ["struct ChatSessionSidebar", "struct SessionSidebarRow",
                        "搜索会话…", "筛选会话", "已归档会话", "暂无会话",
                        "这里的全部已置顶。取消置顶某个对话即可在最近中显示。"]:
            self.assertNotIn(removed, self.menu, f"SessionMenuViews still has sidebar piece: {removed}")
        for kept in ["struct SessionMenuContent", "SessionSidebarState",
                     "重命名…", "在终端中打开", "标记为未读", "外观",
                     "移动到工作区", "归档", "删除"]:
            self.assertIn(kept, self.menu, f"session menu lost piece: {kept}")
        for kept in ["SessionMenuContent(session: session, state: sessionState)",
                     "会话操作", "重命名会话", "留空则清除。", "删除会话？",
                     "这将永久删除“", "且无法撤销。"]:
            self.assertIn(kept, self.shell, f"ChatView session menu lost piece: {kept}")
        # Global left navigation is untouched.
        self.assertIn("primarySidebarSections", self.shell)


if __name__ == "__main__":
    unittest.main()
