"""r56: remove 审阅 from the left primary sidebar (backend API kept dormant)."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"


class RemoveReviewsSidebarTests(unittest.TestCase):
    def test_primary_sidebar_excludes_reviews(self):
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        self.assertNotIn("label: '审阅'", app)
        self.assertNotIn("id: 'reviews'", app)
        for label in ["对话", "智能体", "连接", "技能与插件", "资源库", "例行任务"]:
            self.assertIn(f"label: '{label}'", app)

    def test_reviews_backend_route_remains_available(self):
        api = (SRC / "api.ts").read_text(encoding="utf-8")
        backend = (ROOT / "src" / "fish_harness" / "desktop_api.py").read_text(encoding="utf-8")
        self.assertIn("reviews()", api)
        self.assertIn('"reviews": wave3._reviews', backend)


if __name__ == "__main__":
    unittest.main()
