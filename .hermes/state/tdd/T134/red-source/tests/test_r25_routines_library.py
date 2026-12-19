"""r25: routine templates + execution log details + library search/preview hardening."""
from __future__ import annotations

import base64
import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAusB9Wl2nWQAAAAASUVORK5CYII="
)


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


class RoutinesAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_routine_templates_from_template_and_log_details(self):
        code, payload = self.call("GET", "/cron/templates")
        self.assertEqual(code, 200)
        templates = payload["templates"]
        self.assertGreaterEqual(len(templates), 5)
        ids = {item["id"] for item in templates}
        self.assertIn("daily-brief", ids)
        self.assertIn("repo-health", ids)
        for item in templates:
            for key in ("id", "name", "description", "schedule", "category", "icon", "mode", "prompt"):
                self.assertIn(key, item)
        self.assertTrue(any("每日" in item["name"] for item in templates))

        code, error = self.call("POST", "/cron/from-template", {})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/cron/from-template", {"template_id": "missing"})
        self.assertEqual(code, 404)
        code, error = self.call("POST", "/cron/from-template",
                                {"template_id": "daily-brief", "schedule": "not a schedule"})
        self.assertEqual(code, 400)

        code, job = self.call("POST", "/cron/from-template",
                              {"template_id": "daily-brief", "name": "我的每日简报"})
        self.assertEqual(code, 201, job)
        self.assertEqual(job["name"], "我的每日简报")
        self.assertIn("每日简报", job["prompt"])
        self.assertEqual(job["state"], "scheduled")
        self.assertEqual(job["workdir"], str(self.work))
        self.assertTrue(job["schedule_display"])
        job_id = job["id"]

        code, custom = self.call("POST", "/cron/from-template",
                                 {"template_id": "repo-health", "schedule": "every 15m"})
        self.assertEqual(code, 201)
        self.assertIn("15", custom["schedule_display"])
        code, jobs = self.call("GET", "/cron")
        self.assertEqual(code, 200)
        listed = {item["id"] for item in jobs}
        self.assertTrue({job_id, custom["id"]}.issubset(listed))

        # Script execution + full log detail endpoint.
        code, script_job = self.call(
            "POST", "/cron",
            {"name": "log detail", "schedule": "every 30m", "script": "echo R25_LOG_OK"})
        self.assertEqual(code, 201, script_job)
        sid = script_job["id"]
        code, result = self.call("POST", f"/cron/{sid}/run")
        self.assertEqual(code, 200, result)
        self.assertEqual(result["status"], "ok")
        execution_id = result["execution_id"]
        self.assertIn("R25_LOG_OK", result["output"])
        code, logs = self.call("GET", f"/cron/{sid}/logs")
        self.assertEqual(code, 200)
        self.assertTrue(logs)
        self.assertIsNotNone(logs[0].get("duration_ms"))
        code, detail = self.call("GET", f"/cron/{sid}/logs/{execution_id}")
        self.assertEqual(code, 200, detail)
        self.assertEqual(detail["id"], execution_id)
        self.assertIn("R25_LOG_OK", detail["output"])
        self.assertIn("finished_at", detail)
        self.assertIn("duration_ms", detail)
        self.assertEqual(detail["exit_code"], 0)
        code, error = self.call("GET", f"/cron/{sid}/logs/missing")
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/cron/missing/logs/missing")
        self.assertEqual(code, 404)


class LibraryAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.outside = base / "outside"
        for path in (self.home, self.work, self.outside):
            path.mkdir()
        (self.outside / "secret.txt").write_text("OUTSIDE_SECRET", encoding="utf-8")
        (self.work / "docs").mkdir()
        (self.work / "docs" / "notes.md").write_text("# Notes\nR25_LIBRARY_MARKER\n", encoding="utf-8")
        (self.work / "src").mkdir()
        (self.work / "src" / "app.py").write_text("print('app')\n", encoding="utf-8")
        (self.work / ".hidden").write_text("hidden", encoding="utf-8")
        (self.work / "images").mkdir()
        (self.work / "images" / "pic.png").write_bytes(PNG_1X1)
        (self.work / "bin.dat").write_bytes(b"\x00\x01\xffBINARY")
        (self.work / "big.txt").write_text("A" * 200_005, encoding="utf-8")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_library_search_preview_and_path_guards(self):
        code, payload = self.call("GET", "/library", query={"q": "notes"})
        self.assertEqual(code, 200)
        self.assertEqual([item["label"] for item in payload["files"]], ["notes.md"])
        self.assertEqual(payload["images"], [])
        self.assertEqual(payload["links"], [])
        self.assertEqual(payload["query"], "notes")
        self.assertEqual(payload["total"], 1)

        code, payload = self.call("GET", "/library", query={"q": "pic"})
        self.assertEqual(code, 200)
        self.assertEqual([item["label"] for item in payload["images"]], ["pic.png"])

        code, payload = self.call("GET", "/library", query={"q": "no-such-item"})
        self.assertEqual(code, 200)
        self.assertEqual(payload["total"], 0)
        self.assertEqual(payload["files"], [])

        code, payload = self.call("GET", "/library", query={"path": "docs"})
        self.assertEqual(code, 200)
        self.assertTrue(payload["root"].endswith("docs"))
        self.assertEqual([item["label"] for item in payload["files"]], ["notes.md"])

        # Path guards: absolute paths, traversal and non-directories are rejected.
        code, error = self.call("GET", "/library", query={"path": str(self.outside)})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/library", query={"path": "../outside"})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/library", query={"path": "docs/notes.md"})
        self.assertEqual(code, 400)

        # Text preview.
        code, preview = self.call("GET", "/library/preview", query={"path": "docs/notes.md"})
        self.assertEqual(code, 200, preview)
        self.assertEqual(preview["kind"], "markdown")
        self.assertIn("R25_LIBRARY_MARKER", preview["content"])
        self.assertFalse(preview["truncated"])

        # Image preview.
        code, preview = self.call("GET", "/library/preview", query={"path": "images/pic.png"})
        self.assertEqual(code, 200, preview)
        self.assertEqual(preview["kind"], "image")
        self.assertEqual(preview["mime"], "image/png")
        self.assertEqual(base64.b64decode(preview["base64"]), PNG_1X1)

        # Binary + truncated previews.
        code, preview = self.call("GET", "/library/preview", query={"path": "bin.dat"})
        self.assertEqual(code, 200)
        self.assertEqual(preview["kind"], "binary")
        self.assertEqual(preview["content"], "")
        code, preview = self.call("GET", "/library/preview", query={"path": "big.txt"})
        self.assertEqual(code, 200)
        self.assertTrue(preview["truncated"])
        self.assertEqual(len(preview["content"]), 200_000)

        # Preview guards.
        code, error = self.call("GET", "/library/preview", {})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/library/preview", query={"path": "missing.txt"})
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/library/preview", query={"path": "docs"})
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/library/preview", query={"path": "../outside/secret.txt"})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/library/preview", query={"path": str(self.outside / "secret.txt")})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/library/preview", query={"path": "/etc/passwd"})
        self.assertEqual(code, 400)
        code, error = self.call("POST", "/library", body={})
        self.assertEqual(code, 405)


class RoutinesLibrarySourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        self.pages = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")
        self.routines = (ROOT / "src/fish_harness/routines.py").read_text(encoding="utf-8")
        self.scheduler = (ROOT / "src/fish_harness/scheduler.py").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_routines_backend_and_ui_wiring(self):
        for text in ["TEMPLATES = [", "def list_templates", "def get_template",
                     "def create_from_template", "daily-brief", "weekly-review", "repo-health"]:
            self.assertTrue(text in self.routines, f"routines missing {text}")
        for text in ["def _cron", 'segs[1] == "templates"', 'segs[1] == "from-template"',
                     "create_from_template", "unknown template:", "sched.log(job_id, segs[3])"]:
            self.assertTrue(text in self.api, f"desktop_api missing {text}")
        for text in ["def _execution_dict", "duration_ms", "def log(self, job_id: str, execution_id: str)"]:
            self.assertTrue(text in self.scheduler, f"scheduler missing {text}")
        for text in ["struct CronTemplate", "struct CronTemplateListResponse", "var duration_ms: Int?"]:
            self.assertTrue(text in self.models, f"Models missing {text}")
        for text in ["func cronTemplates", "func createCronFromTemplate", "func cronLogDetail",
                     "/cron/templates", "/cron/from-template"]:
            self.assertTrue(text in self.client, f"APIClient missing {text}")
        for text in ["cronTemplates: [CronTemplate]", "func loadCronTemplates"]:
            self.assertTrue(text in self.app, f"AppModel missing {text}")
        for text in ["从模板开始", "使用模板", "立即创建", "templateCard", "applyTemplate",
                     "createFromTemplate", "查看完整输出", "收起输出", "执行详情", "耗时",
                     "退出码", "loadCronTemplates", "已填入模板：", "已从模板创建："]:
            self.assertTrue(text in self.views, f"CronView missing {text}")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_library_backend_and_ui_wiring(self):
        for text in ['action == "preview"', '_workspace_relative(base, rel)', "too_large",
                     '"kind": "image"', "truncated = len(raw) > _WORKSPACE_MAX_PREVIEW",
                     "match(item)", '"query": q', '"total": len(images)', "not a directory"]:
            self.assertTrue(text in self.api, f"desktop_api missing {text}")
        for text in ["struct LibraryPreview", "var query: String?", "var total: Int?"]:
            self.assertTrue(text in self.models, f"Models missing {text}")
        for text in ["func libraryPreview", "/library/preview?path="]:
            self.assertTrue(text in self.client, f"APIClient missing {text}")
        for text in ["preview: LibraryPreview?", "previewLoading", "LibraryPreviewSheet",
                     "openPreview", "预览图片", "预览文件", "匹配 \\(allImages.count",
                     "文件过大，无法预览。", "二进制文件，无法以文本预览。",
                     "内容已截断，仅显示前 200 KB。", ".sheet(item: $state.preview)"]:
            self.assertTrue(text in self.pages, f"LibraryView missing {text}")


if __name__ == "__main__":
    unittest.main()
