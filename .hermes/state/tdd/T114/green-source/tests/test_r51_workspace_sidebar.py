"""r51: DeepSeek-Harness-style workspace browser in the desktop sidebar."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DESKTOP = ROOT / "desktop"
sys.path.insert(0, str(ROOT / "src"))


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


class WorkspaceSidebarTests(unittest.TestCase):
    @_guarded
    def test_workspace_store_and_api_support_rename(self):
        from fish_harness.workspaces import WorkspaceStore
        with tempfile.TemporaryDirectory() as tmp:
            store = WorkspaceStore(pathlib.Path(tmp) / "home")
            ws = store.create("Fish", path=tmp)
            self.assertTrue(hasattr(store, "rename"), "WorkspaceStore.rename missing")
            updated = store.rename(ws["id"], "Fish Renamed")
            self.assertEqual(updated["name"], "Fish Renamed")
            self.assertEqual(store.get(ws["id"])["name"], "Fish Renamed")
        api = (ROOT / "src" / "fish_harness" / "desktop_api.py").read_text(encoding="utf-8")
        block = api[api.index("def _workspaces("):api.index("def _cron(")]
        self.assertIn('method == "PUT"', block)
        self.assertIn("store.rename", block)
        self.assertIn('body.get("name")', block)

    @_guarded
    def test_sidebar_contains_workspace_browser(self):
        shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        sidebar = shell[shell.index("struct SidebarView"):shell.index("// MARK: - Settings home")]
        self.assertIn("WorkspaceBrowserSection()", sidebar)
        for needle in ["struct WorkspaceBrowserSection", "final class WorkspaceBrowserState",
                       "添加工作区", "未分组", "新建对话", "重命名工作区", "删除工作区",
                       "model.createSession(in:", "model.openSession(", "model.moveSession(",
                       "NSOpenPanel", "选择工作区目录"]:
            self.assertIn(needle, shell, f"ShellViews missing {needle}")

    @_guarded
    def test_model_and_client_wire_workspaces(self):
        api = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.assertIn("func createSession(title: String?, workspaceId: String? = nil)", api)
        self.assertIn('body["workspace_id"] = workspaceId', api)
        self.assertIn("func renameWorkspace(_ key: String, name: String)", api)
        for needle in ["func createWorkspace(name: String, path: String)",
                       "func renameWorkspace(_ workspace: WorkspaceRow, name: String)",
                       "func deleteWorkspace(_ workspace: WorkspaceRow)",
                       "func createSession(in workspace: WorkspaceRow)",
                       "func moveSession(_ id: String, workspaceId: String?)",
                       "workspaceId: workspaceId"]:
            self.assertIn(needle, app, f"FishHarnessApp missing {needle}")


if __name__ == "__main__":
    unittest.main()
