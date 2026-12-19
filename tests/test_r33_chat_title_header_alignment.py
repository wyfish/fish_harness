"""r33: align the chat page header title with the other PageHeader pages."""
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


class ChatHeaderAlignmentTests(unittest.TestCase):
    def setUp(self):
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_page_header_typography_reference(self):
        # Other pages use PageHeader: FishFont.display bold title, 18/12 padding.
        for text in ["Text(title).font(FishFont.display).bold()",
                     ".padding(.horizontal, 18)", ".padding(.vertical, 12)",
                     "ViewThatFits(in: .horizontal)"]:
            self.assertIn(text, self.views)
        self.assertIn("static var display: Font { Font.system(size: 30 * scale, weight: .semibold) }", self.models)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_chat_title_uses_same_display_typography_and_header_padding(self):
        start = self.shell.index("private var chatTitleBlock: some View")
        end = self.shell.index("private var messageList: some View", start)
        block = self.shell[start:end]
        for text in ["Text(currentTitle)", ".font(FishFont.display)", ".fontWeight(.bold)",
                     ".lineLimit(1)", ".menuStyle(.borderlessButton)",
                     '"切换会话"', "当前对话：\\(currentTitle)，切换会话",
                     'Label("工作区：\\(workspaceLabel)", systemImage: "folder")',
                     'Label("智能体：\\(agentLabel)", systemImage: "person")',
                     "private var chatHeaderActions: some View",
                     "private var topBar: some View",
                     "ViewThatFits(in: .horizontal)",
                     ".padding(.horizontal, 18)", ".padding(.vertical, 12)",
                     ".frame(maxWidth: .infinity, alignment: .leading)"]:
            self.assertIn(text, block, f"chat header missing {text}")
        # The old small ui-font title in the menu label is gone.
        self.assertNotIn('Text(currentTitle).fontWeight(.medium).lineLimit(1)', self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_chat_header_actions_and_menus_preserved(self):
        start = self.shell.index("private var chatTitleBlock: some View")
        end = self.shell.index("private var messageList: some View", start)
        block = self.shell[start:end]
        for text in ["sessionState.showSidebar.toggle()", "隐藏会话列表", "显示会话列表",
                     "model.newChat()", "新建对话", "SessionMenuContent(session: session, state: sessionState)",
                     "会话操作", "compactCurrentSession()", "压缩", "state.showRightPanel.toggle()",
                     "隐藏右侧栏", "显示右侧栏", "chatHeaderActions.fixedSize(horizontal: true, vertical: false)"]:
            self.assertIn(text, block, f"chat header actions missing {text}")


if __name__ == "__main__":
    unittest.main()
