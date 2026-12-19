"""r29: terminal tab drag reorder, split view, and rename."""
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


class TerminalExtrasSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_drag_reorder_wiring_and_move_logic(self):
        # Per-tab input state keeps split-pane input independent.
        for text in ["struct TerminalTab", "var input: String = \"\""]:
            self.assertTrue(text in self.models, f"Models missing {text}")
        for text in ["func moveTerminalTab(draggedId: String, before targetId: String)",
                     "let tab = terminalTabs.remove(at: from)",
                     "let insertion = from < target ? targetAfter + 1 : targetAfter",
                     "terminalTabs.insert(tab, at: min(insertion, terminalTabs.count))",
                     "func terminalInput(for id: String?) -> String",
                     "func setTerminalInput(_ text: String, for id: String)"]:
            self.assertTrue(text in self.app, f"FishHarnessApp missing {text}")
        for text in [".draggable(tab.id)", ".dropDestination(for: String.self)",
                     "model.moveTerminalTab(draggedId: dragged, before: tab.id)",
                     "let dragged = items.first"]:
            self.assertTrue(text in self.panel, f"WorkspacePanelViews missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_split_view_and_rename_ui_and_state(self):
        for text in ["terminalSplit = false", "splitTerminalId: String?", "renameTerminalId: String?",
                     "renameDraft = \"\"", "func toggleTerminalSplit()", "func assignSplitTerminal(_ id: String)",
                     "func beginTerminalRename(_ id: String)", "func renameTerminalTab(_ id: String, title: String)",
                     "func commitTerminalRename()", "func cancelTerminalRename()",
                     "if splitTerminalId == id { splitTerminalId = snapshot.id }",
                     "terminalSplit && splitTerminalId == nil",
                     "if terminalSplit, splitTerminalId == id",
                     "if terminalTabs.count < 2"]:
            self.assertTrue(text in self.app, f"FishHarnessApp missing {text}")
        for text in ['Button(model.terminalSplit ? "取消分屏" : "分屏")',
                     "切换终端分屏", "重命名当前终端", "重命名 \\(tab.title)",
                     "重命名终端", 'TextField("终端名称", text: $model.renameDraft)',
                     '"取消"', '"保存"', "model.commitTerminalRename()",
                     "model.toggleTerminalSplit()", "model.assignSplitTerminal",
                     "terminalColumn(model.activeTerminalId, side: \"左侧\")",
                     "terminalColumn(model.splitTerminalId, side: \"右侧\")",
                     "选择左侧终端", "选择右侧终端", "关闭右侧终端",
                     "选择要并排显示的终端", "model.sendTerminalKeys(keys, tabId: id)",
                     "resizeTerminal(tabId: id", "关闭右侧终端"]:
            self.assertTrue(text in self.panel, f"WorkspacePanelViews missing {text}")


if __name__ == "__main__":
    unittest.main()
