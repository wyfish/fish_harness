"""r55: remove right-sidebar trajectory tab; merge inbox results into 例行任务."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class MergeInboxRemoveTrajectoryTests(unittest.TestCase):
    def test_right_panel_has_no_trajectory_tab(self):
        panel = (SRC / "RightPanel.tsx").read_text(encoding="utf-8")
        self.assertNotIn("轨迹", panel)
        self.assertNotIn("trajectoryPane", panel)
        self.assertNotIn("sessionTrajectory", panel)
        for label in ["概览", "文件", "变更", "终端", "浏览器", "侧栏对话"]:
            self.assertIn(f"label: '{label}'", panel)

    def test_sidebar_has_no_inbox_entry(self):
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        self.assertNotIn("label: '收件箱'", app)
        self.assertNotIn("id: 'inbox'", app)

    def test_routines_page_embeds_inbox_results(self):
        cron = (SRC / "pages" / "Cron.tsx").read_text(encoding="utf-8")
        self.assertIn("useState<'jobs' | 'inbox'>('jobs')", cron)
        self.assertIn("任务", cron)
        self.assertIn("运行结果", cron)
        self.assertIn("api.inbox()", cron)
        self.assertIn("setPane('inbox')", cron)
        self.assertIn("setPane('jobs')", cron)
        self.assertIn("搜索收件", cron)
        self.assertIn("暂无收件", cron)


if __name__ == "__main__":
    unittest.main()
