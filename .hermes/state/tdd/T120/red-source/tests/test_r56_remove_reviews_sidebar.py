"""r56: remove 审阅 from the left primary sidebar (feature kept dormant)."""
from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"


class RemoveReviewsSidebarTests(unittest.TestCase):
    def test_primary_sidebar_excludes_reviews(self):
        shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        line = shell.split("let primarySidebarSections")[1].split("\n")[0]
        self.assertNotIn(".reviews", line)
        self.assertIn(".chat", line)
        self.assertIn(".cron", line)

    def test_reviews_page_and_route_remain_available(self):
        shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.assertIn("case .reviews: ReviewsView()", shell)
        self.assertIn("case .reviews: return \"审阅\"", app)


if __name__ == "__main__":
    unittest.main()
