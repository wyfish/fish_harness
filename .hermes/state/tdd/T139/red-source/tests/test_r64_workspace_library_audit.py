"""r64: DeepSeek workspace sidebar replication, library card fix, page-by-page UI audit fixes."""
from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "apps" / "desktop" / "src"
MAIN = ROOT / "apps" / "desktop" / "electron" / "main.mjs"


class WorkspaceSidebarReplicationTests(unittest.TestCase):
    def test_workspace_browser_component_exists_with_deepseek_features(self):
        path = SRC / "WorkspaceBrowser.tsx"
        self.assertTrue(path.exists(), "missing apps/desktop/src/WorkspaceBrowser.tsx")
        src = path.read_text(encoding="utf-8")
        needles = [
            "export default function WorkspaceBrowser", "搜索会话", "搜索会话名称", "视图选项",
            "分组方式", "按工作区", "单列表", "排序方式", "最近更新", "按名称",
            "隐藏已归档", "全部对话（显示已归档）", "仅已归档", "添加工作区",
            "sidebar-popover", "sidebar-hovercard", "role=\"treeitem\"", "role=\"menu\"",
            "重命名", "置顶会话", "取消置顶", "标为已读", "标为未读", "分叉会话", "复制 Session ID",
            "归档会话", "取消归档", "删除会话", "api.deleteSession", "api.forkSession",
            "api.renameSession", "api.setSessionUnread", "api.archiveSession", "api.pinSession",
            "confirmDanger", "promptText", "onSessionDeleted", "workspace-search", "workspace-view-options",
            "workspace-session-actions", "aria-label", "aria-expanded", "aria-selected",
        ]
        for needle in needles:
            self.assertIn(needle, src, f"WorkspaceBrowser.tsx missing {needle}")
        self.assertIn("focus-within", (SRC / "styles.css").read_text(encoding="utf-8"))

    def test_app_uses_workspace_browser_and_deletes_active_session(self):
        app = (SRC / "App.tsx").read_text(encoding="utf-8")
        self.assertIn("import WorkspaceBrowser from './WorkspaceBrowser'", app)
        self.assertIn("<WorkspaceBrowser", app)
        self.assertNotIn('<details className="workspace-menu">', app)
        self.assertIn("onSessionDeleted", app)
        self.assertIn("activeSessionId", app)
        self.assertIn("setActiveSessionId", app)

    def test_chat_handles_stale_session_and_reports_changes(self):
        chat = (SRC / "Chat.tsx").read_text(encoding="utf-8")
        self.assertIn("onSessionChange", chat)
        self.assertIn("unknown session", chat)
        self.assertIn("setError('')", chat)
        self.assertIn("clearStaleSession", chat)
        self.assertIn("onDeleted", chat)


class LibraryRenderingTests(unittest.TestCase):
    def test_library_thumbnail_cards_and_controls(self):
        lib = (SRC / "pages" / "Library.tsx").read_text(encoding="utf-8")
        for needle in ["function LibraryThumb", "libraryPreview", "IntersectionObserver", "library-thumb",
                       "library-name", "library-meta", "role=\"tablist\"", "role=\"tab\"", "aria-selected",
                       "Skeleton", "icon-card", "library-empty", "title={data?.root"]:
            self.assertIn(needle, lib, f"Library.tsx missing {needle}")
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        for needle in [".library-item.image-card { height: auto", ".library-thumb", "aspect-ratio: 4 / 3",
                       ".library-thumb img", "object-fit: cover", ".library-name", "-webkit-line-clamp: 2",
                       ".library-meta", ".library-item.list-row { height: auto"]:
            self.assertIn(needle, css, f"styles.css missing library rule {needle}")

    def test_backend_library_skips_build_and_resource_trees(self):
        sys.path.insert(0, str(ROOT / "src"))
        from fish_harness import desktop_api
        for skip in ["build", "resources", "release", "coverage", "target", "__MACOSX"]:
            self.assertIn(skip, desktop_api._LIBRARY_SKIP_DIRS)


class GlobalPageAuditFixesTests(unittest.TestCase):
    def test_global_button_height_does_not_clip_card_buttons(self):
        css = (SRC / "styles.css").read_text(encoding="utf-8")
        self.assertIn("min-height: 32px; height: auto;", css)
        self.assertIn(".settings-link { height: auto", css)
        self.assertIn("min-height: 44px", css)
        self.assertIn(".settings-entry[aria-current='page']", css)
        self.assertIn("padding: 24px 32px 56px;", css)

    def test_page_specific_fixes(self):
        agents = (SRC / "pages" / "Agents.tsx").read_text(encoding="utf-8")
        self.assertIn("disabled={!newSection.trim()}", agents)
        self.assertIn("aria-label=\"上移分区\"", agents)
        self.assertIn("aria-label=\"下移分区\"", agents)
        self.assertIn("onClick={() => void save()}", agents)
        cron = (SRC / "pages" / "Cron.tsx").read_text(encoding="utf-8")
        self.assertIn("创建任务后在此查看详情", cron)
        self.assertIn("form-actions", cron)

    def test_smoke_audits_populated_sidebar_and_library_layout(self):
        main = MAIN.read_text(encoding="utf-8")
        for needle in ["seedSmokeData", "sidebar-hovercard", "checkSidebarLayout", "checkWorkspaceMenu",
                       "checkLibraryLayout", "library card overlap", "sidebar footer overlap",
                       "Smoke Workspace", "smoke.png"]:
            self.assertIn(needle, main, f"main.mjs missing {needle}")


if __name__ == "__main__":
    unittest.main()
