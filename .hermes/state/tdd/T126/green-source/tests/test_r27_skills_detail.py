"""r27: skill detail (SKILL.md + files), progressive-disclosure file preview, Git/URL install UI."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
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


class SkillDetailAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.source = base / "source-skill"
        (self.source / "references").mkdir(parents=True)
        (self.source / "scripts").mkdir(parents=True)
        (self.source / "SKILL.md").write_text(
            "---\nname: demo-skill\ndescription: Demo skill for r27\nversion: 1.2.0\n---\n\n"
            "# Demo Skill\nR27_SKILL_BODY_MARKER\n", encoding="utf-8")
        (self.source / "references" / "guide.md").write_text(
            "# Guide\nR27_GUIDE_MARKER\n", encoding="utf-8")
        (self.source / "scripts" / "helper.py").write_text(
            "print('R27_SCRIPT_MARKER')\n", encoding="utf-8")
        (self.source / ".hidden").write_text("HIDDEN", encoding="utf-8")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_skill_install_detail_list_and_file_preview(self):
        # Install via the public API (local folder; Git/URL share this path).
        code, installed = self.call("POST", "/skills/install", {"source": str(self.source)})
        self.assertEqual(code, 201, installed)
        self.assertEqual(installed.get("name"), "demo-skill")

        code, listing = self.call("GET", "/skills")
        self.assertEqual(code, 200)
        rows = {row["name"]: row for row in listing}
        self.assertIn("demo-skill", rows)
        self.assertEqual(rows["demo-skill"].get("source"), "installed")
        self.assertEqual(rows["demo-skill"].get("version"), "1.2.0")
        self.assertEqual(rows["demo-skill"].get("install_source"), str(self.source))

        code, detail = self.call("GET", "/skills/demo-skill")
        self.assertEqual(code, 200, detail)
        self.assertEqual(detail["name"], "demo-skill")
        self.assertEqual(detail["description"], "Demo skill for r27")
        self.assertEqual(detail["version"], "1.2.0")
        self.assertTrue(detail["installed"])
        self.assertEqual(detail["source"], str(self.source))
        self.assertIn("R27_SKILL_BODY_MARKER", detail["skill_md"])
        self.assertFalse(detail["truncated"])
        files = {item["path"]: item for item in detail["files"]}
        self.assertIn("SKILL.md", files)
        self.assertIn("references/guide.md", files)
        self.assertIn("scripts/helper.py", files)
        self.assertTrue(all(not path.startswith(".") for path in files))

        code, preview = self.call("GET", "/skills/demo-skill/file",
                                  query={"path": "references/guide.md"})
        self.assertEqual(code, 200, preview)
        self.assertIn("R27_GUIDE_MARKER", preview["content"])
        self.assertEqual(preview["path"], "references/guide.md")
        self.assertFalse(preview["truncated"])

        # Project skill (no install lock) is visible with installed=false.
        proj = self.work / ".fish_harness" / "skills" / "proj-skill"
        proj.mkdir(parents=True)
        (proj / "SKILL.md").write_text(
            "---\nname: proj-skill\ndescription: Project skill\n---\n\nPROJ_BODY\n",
            encoding="utf-8")
        code, detail = self.call("GET", "/skills/proj-skill")
        self.assertEqual(code, 200)
        self.assertFalse(detail["installed"])
        self.assertIn("PROJ_BODY", detail["skill_md"])

        # Guards: unknown skill, invalid name, traversal, absolute path, missing file.
        code, error = self.call("GET", "/skills/missing-skill")
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/skills/Bad_Name")
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/skills/demo-skill/file",
                                query={"path": "../secret.txt"})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/skills/demo-skill/file",
                                query={"path": "/etc/passwd"})
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/skills/demo-skill/file", query={"path": "missing.md"})
        self.assertEqual(code, 404)
        code, error = self.call("GET", "/skills/demo-skill/file")
        self.assertEqual(code, 400)
        code, error = self.call("GET", "/skills/missing-skill/file", query={"path": "a.md"})
        self.assertEqual(code, 404)

        # Large linked file is truncated at 200 KB.
        (pathlib.Path(self.home) / "skills" / "demo-skill" / "big.txt").write_text(
            "B" * 200_050, encoding="utf-8")
        code, preview = self.call("GET", "/skills/demo-skill/file", query={"path": "big.txt"})
        self.assertEqual(code, 200)
        self.assertTrue(preview["truncated"])
        self.assertEqual(len(preview["content"]), 200_000)


class SkillDetailSourceTests(unittest.TestCase):
    def setUp(self):
        self.hub = (ROOT / "src/fish_harness/skillhub.py").read_text(encoding="utf-8")
        self.api = (ROOT / "src/fish_harness/desktop_api.py").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_skill_detail_backend_models_client_and_ui_wiring(self):
        for text in ["def skill_detail", "def skill_file", "skill_md", "content_hash",
                     "installed_at", "files", "200_000"]:
            self.assertTrue(text in self.hub, f"skillhub missing {text}")
        for text in ["hub.skill_detail(segs[1])", 'segs[2] == "file"',
                     "hub.skill_file(segs[1], rel)", "unknown skill file:",
                     "install_source", 'row["version"]']:
            self.assertTrue(text in self.api, f"desktop_api missing {text}")
        for text in ["struct SkillFileEntry", "struct SkillDetail", "struct SkillFilePreview",
                     "var skill_md: String?", "var install_source: String?"]:
            self.assertTrue(text in self.models, f"Models missing {text}")
        for text in ["func skillDetail", "func skillFile", "/skills/",
                     "/file?path="]:
            self.assertTrue(text in self.client, f"APIClient missing {text}")
        for text in ["installSource", "Git URL 或本地路径", "从 Git/URL/路径安装技能",
                     "查看技能详情", "SkillDetailSheet", "返回 SKILL.md", "查看技能文件",
                     "内容已截断，仅显示前 200 KB。", "项目/本地", "已安装", "loadDetail",
                     "detail: SkillDetail?", ".sheet(item: $state.detail)"]:
            self.assertTrue(text in self.views, f"SkillsView missing {text}")


if __name__ == "__main__":
    unittest.main()
