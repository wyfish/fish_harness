"""r36: skill authoring/full-text search + library semantic search."""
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


class SkillAuthoringAndFullTextTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.project = self.base / "project"
        self.project.mkdir()
        from fish_harness.skillhub import SkillHub
        self.hub = SkillHub(self.home, self.project)

    @_guarded
    def test_create_edit_and_full_text_search_in_body_and_files(self):
        rec = self.hub.create_skill("canary-ops", "发布 SOP", "# Canary\n\nRun canary-deploy --safe.\n")
        self.assertEqual(rec["name"], "canary-ops")
        detail = self.hub.skill_detail("canary-ops")
        self.assertIn("canary-deploy --safe", detail["skill_md"])
        hits = self.hub.search("canary-deploy")
        self.assertEqual([h["name"] for h in hits if h.get("source") == "installed"], ["canary-ops"])
        self.assertIn("canary-deploy", hits[0].get("match") or "")
        # full-text also finds text in linked reference files
        ref = self.hub.skills_root / "canary-ops" / "references" / "runbook.md"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text("rollback command: restore-previous-release", encoding="utf-8")
        hits2 = self.hub.search("restore-previous-release")
        self.assertTrue(any(h["name"] == "canary-ops" for h in hits2))
        self.assertTrue(any("references/runbook.md" in (h.get("match") or "") for h in hits2))
        # edit existing skill body and description
        updated = self.hub.save_skill("canary-ops", "发布 SOP v2", "# Canary\n\nNew unique token zeta-rollback-42.\n")
        self.assertEqual(updated["name"], "canary-ops")
        detail2 = self.hub.skill_detail("canary-ops")
        self.assertIn("zeta-rollback-42", detail2["skill_md"])
        self.assertEqual(detail2["description"], "发布 SOP v2")
        self.assertFalse(any(h["name"] == "canary-ops" for h in self.hub.search("canary-deploy")))
        self.assertTrue(any(h["name"] == "canary-ops" for h in self.hub.search("zeta-rollback-42")))

    @_guarded
    def test_create_rejects_duplicate_invalid_and_secrets(self):
        self.hub.create_skill("dup-skill", "d", "body")
        with self.assertRaises(FileExistsError):
            self.hub.create_skill("dup-skill", "d", "body")
        with self.assertRaises(ValueError):
            self.hub.create_skill("Bad Name!", "d", "body")
        with self.assertRaises(ValueError):
            self.hub.create_skill("secret-skill", "d", "-----BEGIN PRIVATE KEY-----\nabc")
        with self.assertRaises(KeyError):
            self.hub.save_skill("missing-skill", "d", "body")

    @_guarded
    def test_edit_installed_skill_updates_lock_and_audit_stays_ok(self):
        src = self.base / "src-skill"
        src.mkdir()
        (src / "SKILL.md").write_text("---\nname: installed-edit\ndescription: d\nversion: 1.0.0\n---\n\nold body\n", encoding="utf-8")
        self.hub.install(str(src))
        self.assertTrue(self.hub.audit()["ok"])
        self.hub.save_skill("installed-edit", "d", "edited body token omega-edit")
        self.assertTrue(self.hub.audit()["ok"])
        self.assertIn("omega-edit", self.hub.skill_detail("installed-edit")["skill_md"])


class DesktopSkillAuthoringAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.work = self.base / "work"
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})
        from fish_harness import desktop_api
        self.api = desktop_api
        self.call = lambda method, path, body=None, query=None: desktop_api.dispatch(
            self.console, method, path, query or {}, body or {})

    @_guarded
    def test_create_edit_search_and_conflicts_over_api(self):
        status, detail = self.call("POST", "/skills", {"name": "api-made", "description": "API skill",
                                                        "content": "alpha body\n"})
        self.assertEqual(status, 201, detail)
        self.assertEqual(detail["name"], "api-made")
        status, detail = self.call("PUT", "/skills/api-made", {"description": "API skill v2",
                                                               "content": "beta-token-777 body\n"})
        self.assertEqual(status, 200, detail)
        self.assertIn("beta-token-777", detail["skill_md"])
        status, hits = self.call("GET", "/skills", query={"query": "beta-token-777"})
        self.assertEqual(status, 200)
        self.assertTrue(any(h["name"] == "api-made" for h in hits))
        status, err = self.call("POST", "/skills", {"name": "api-made", "description": "x", "content": "y"})
        self.assertEqual(status, 409)
        self.assertIn("already", err["error"])
        status, err = self.call("POST", "/skills", {"name": "bad name", "description": "x", "content": "y"})
        self.assertEqual(status, 400)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    @_guarded
    def test_desktop_ui_exposes_new_edit_and_full_text_controls(self):
        views = (DESKTOP / "Views2.swift").read_text(encoding="utf-8")
        client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        for text in ["Button(\"新建技能\")", "新增技能", "新建技能", "editDraft", "保存修改",
                     "搜索已安装技能与技能源（名称、描述、全文）…"]:
            self.assertIn(text, views, f"Views2 missing {text}")
        for text in ["func createSkill(", "func updateSkillContent("]:
            self.assertIn(text, client, f"APIClient missing {text}")


class LibrarySemanticSearchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.work = self.base / "work"
        (self.work / "docs").mkdir(parents=True)
        (self.work / "docs" / "notes.md").write_text(
            "# 说明\n\n本项目安装与发布配置指南，记录部署步骤。\n", encoding="utf-8")
        (self.work / "src").mkdir()
        (self.work / "src" / "server.py").write_text("def serve():\n    return 'http handler'\n", encoding="utf-8")
        (self.work / "image.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})
        from fish_harness import desktop_api
        self.dispatch = desktop_api.dispatch

    @_guarded
    def test_semantic_query_matches_related_terms_and_ranks(self):
        status, payload = self.dispatch(self.console, "GET", "/library", {"q": "部署说明"}, {})
        self.assertEqual(status, 200)
        self.assertTrue(payload.get("semantic"))
        names = [item["label"] for item in payload["files"]]
        self.assertIn("notes.md", names)
        note = next(item for item in payload["files"] if item["label"] == "notes.md")
        self.assertGreater(note.get("score", 0), 0)
        self.assertIn("部署", note.get("snippet", "") + note.get("match", ""))
        # unrelated source file must not outrank / match this semantic query
        self.assertNotIn("server.py", names)

    @_guarded
    def test_english_synonym_and_metadata_queries_still_work(self):
        status, payload = self.dispatch(self.console, "GET", "/library", {"q": "deployment guide"}, {})
        self.assertEqual(status, 200)
        names = [item["label"] for item in payload["files"]]
        self.assertIn("notes.md", names)
        status, payload2 = self.dispatch(self.console, "GET", "/library", {"q": "server.py"}, {})
        self.assertEqual(status, 200)
        self.assertIn("server.py", [item["label"] for item in payload2["files"]])
        status, payload3 = self.dispatch(self.console, "GET", "/library", {"q": "zzz-does-not-exist"}, {})
        self.assertEqual(status, 200)
        self.assertEqual(payload3["files"], [])


if __name__ == "__main__":
    unittest.main()
