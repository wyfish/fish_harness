"""r40 (wave 2): trajectory/compaction APIs, /side chat, session drag to side panel,
browser panel, split/fullscreen wiring."""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"
BUILD = ROOT / "scripts" / "build_desktop_app.sh"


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


class Wave2BackendTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.work = self.base / "work"
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        self.api = desktop_api
        self.call = lambda method, path, body=None, query=None: desktop_api.dispatch(
            self.console, method, path, query or {}, body or {})

    def _append_event(self, sid: str, event_type: str, data: dict):
        path = self.home / "sessions" / f"{sid}.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        seq = 1
        if lines:
            try:
                seq = int(json.loads(lines[-1]).get("seq") or len(lines)) + 1
            except Exception:
                seq = len(lines) + 1
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"seq": seq, "ts": "2026-12-19T00:00:00+00:00",
                                 "type": event_type, "data": data}, ensure_ascii=False) + "\n")
        return seq

    @_guarded
    def test_trajectory_and_compaction_summary_endpoints(self):
        status, reply = self.call("POST", "/chat", {"text": "hello trajectory"})
        self.assertEqual(status, 200, reply)
        sid = reply["session_id"]
        self._append_event(sid, "compaction", {"summary": "SUMMARY-R40", "engine": "staged",
                                              "tokens_before": 100, "tokens_after": 40})
        status, traj = self.call("GET", f"/sessions/{sid}/trajectory")
        self.assertEqual(status, 200, traj)
        self.assertEqual(traj.get("session_id"), sid)
        kinds = {item.get("kind") for item in traj.get("items", [])}
        self.assertIn("user", kinds)
        self.assertIn("assistant", kinds)
        self.assertIn("compaction", kinds)
        comp = next(item for item in traj["items"] if item.get("kind") == "compaction")
        self.assertIn("SUMMARY-R40", comp.get("detail") or "")
        status2, summary = self.call("GET", f"/sessions/{sid}/compaction")
        self.assertEqual(status2, 200, summary)
        self.assertTrue(any("SUMMARY-R40" in str(item.get("summary") or "")
                            for item in summary.get("summaries", [])))
        status3, missing = self.call("GET", "/sessions/does-not-exist/trajectory")
        self.assertEqual(status3, 404)

    @_guarded
    def test_side_session_endpoint_derives_from_current_session(self):
        status, reply = self.call("POST", "/chat", {"text": "hello side chat"})
        self.assertEqual(status, 200, reply)
        sid = reply["session_id"]
        status2, side = self.call("POST", f"/sessions/{sid}/side", {})
        self.assertEqual(status2, 200, side)
        self.assertNotEqual(side.get("id"), sid)
        self.assertTrue(str(side.get("title") or "").startswith("侧栏"))
        self.assertEqual(side.get("parent_id"), sid)


class Wave2DesktopSourceTests(unittest.TestCase):
    def setUp(self):
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
        self.session = (DESKTOP / "SessionMenuViews.swift").read_text(encoding="utf-8")
        self.extras = (DESKTOP / "ComposerExtras.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.build = BUILD.read_text(encoding="utf-8")
        self.browser = (DESKTOP / "BrowserPanelView.swift").read_text(encoding="utf-8") if (DESKTOP / "BrowserPanelView.swift").exists() else ""

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_browser_panel_webkit_and_right_panel_tabs_fullscreen_split(self):
        for text in ["import WebKit", "WKWebView", "struct BrowserPanelView", "NSViewRepresentable",
                     "load(URLRequest", "navigationDelegate"]:
            self.assertIn(text, self.browser, f"BrowserPanelView missing {text}")
        self.assertIn("BrowserPanelView.swift", self.build)
        self.assertIn("-framework WebKit", self.build)
        for text in ["浏览器", "侧栏对话", "全屏", "分屏",
                     "BrowserPanelView(", "browserPane", "sidePane"]:
            self.assertIn(text, self.panel, f"WorkspacePanel missing {text}")
        self.assertNotIn('("trajectory", "轨迹"', self.panel, "右侧边栏不应再提供轨迹标签")
        self.assertNotIn("trajectoryPane", self.panel, "右侧边栏轨迹面板已移除")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_side_chat_slash_command_and_drag_session_to_right_panel(self):
        for text in ["/side", "侧栏对话", "runSlash"]:
            self.assertIn(text, self.extras + "\n" + self.shell, f"slash missing {text}")
        self.assertIn('case "/side": Task { await model.openSideChat() }', self.shell)
        for text in ["@Published var sideSessionId", "@Published var sideMessages: [ChatMessage]",
                     "@Published var sideInput", "func openSideChat()",
                     "func openSessionInRightPanel(_ id: String)", "func sendSideMessage()",
                     "@Published var trajectory", "func loadTrajectory()",
                     "@Published var compactionSummaries"]:
            self.assertIn(text, self.app, f"AppModel missing {text}")
        for text in ["func createSideSession(", "func sessionTrajectory(",
                     "func sessionCompaction(", "/side", "/trajectory", "/compaction"]:
            self.assertIn(text, self.client, f"APIClient missing {text}")
        for text in ["struct TrajectoryItem", "struct TrajectoryResponse",
                     "struct CompactionSummary", "struct CompactionResponse"]:
            self.assertIn(text, self.models, f"Models missing {text}")
        for text in [".draggable(session.id)", "openSessionInRightPanel", ".dropDestination(for: String.self)"]:
            self.assertIn(text, self.session + "\n" + self.panel, f"drag-to-side missing {text}")


if __name__ == "__main__":
    unittest.main()
