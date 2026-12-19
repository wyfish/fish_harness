"""r55: remove right-sidebar trajectory tab; merge inbox results into 例行任务."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"


class MergeInboxRemoveTrajectoryTests(unittest.TestCase):
    def test_right_panel_has_no_trajectory_tab(self):
        panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.assertNotIn('("trajectory", "轨迹", "切换到轨迹")', panel)
        self.assertNotIn("case \"trajectory\": trajectoryPane", panel)
        self.assertNotIn("private var trajectoryPane", panel)
        self.assertNotIn("loadTrajectory()", panel)

    def test_sidebar_has_no_inbox_entry(self):
        shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        line = shell.split("let primarySidebarSections")[1].split("\n")[0]
        self.assertNotIn(".inbox", line)

    def test_routines_page_embeds_inbox_results(self):
        views2 = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        pages = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.assertIn("@Published var pane = \"jobs\"", views2)
        self.assertIn('Text("任务")', views2)
        self.assertIn('Button { state.pane = "inbox" }', views2)
        self.assertIn("运行结果", views2)
        self.assertIn("InboxView(embedded: true)", views2)
        self.assertIn("state.selected = id", views2)
        self.assertIn("state.pane = \"jobs\"", views2)
        self.assertIn("var embedded: Bool = false", pages)
        self.assertIn("var onSelect: ((String) -> Void)? = nil", pages)
        self.assertIn("onSelect(item.id)", pages)
        self.assertIn('Text("运行结果")', pages)


if __name__ == "__main__":
    unittest.main()
