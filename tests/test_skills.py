import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.skills import SkillLibrary, parse_frontmatter, render_skill


def write_skill(root, name, description, body, extra_files=None):
    skill_dir = root / name
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\nversion: 1.0.0\n---\n\n{body}\n")
    for rel, content in (extra_files or {}).items():
        target = skill_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.user = self.base / "user-skills"
        self.project = self.base / "project-skills"
        self.user.mkdir()
        self.project.mkdir()
        write_skill(self.user, "deploy", "Deploy checklist for releases", "FULL BODY DEPLOY",
                    {"references/checklist.md": "STEP 1\nSTEP 2"})
        write_skill(self.project, "review", "Code review procedure", "FULL BODY REVIEW")
        self.lib = SkillLibrary([self.project, self.user])

    def test_parse_frontmatter(self):
        meta, body = parse_frontmatter("---\nname: x\ndescription: do things\n---\nBODY")
        self.assertEqual(meta.get("name"), "x")
        self.assertEqual(meta.get("description"), "do things")
        self.assertIn("BODY", body)

    def test_list_is_progressive_name_and_description_only(self):
        entries = self.lib.list()
        by_name = {e["name"]: e for e in entries}
        self.assertEqual(set(by_name), {"deploy", "review"})
        self.assertIn("Deploy checklist", by_name["deploy"]["description"])
        self.assertNotIn("FULL BODY DEPLOY", by_name["deploy"]["description"])

    def test_get_returns_full_body_and_read_file_reads_references(self):
        skill = self.lib.get("deploy")
        self.assertIn("FULL BODY DEPLOY", skill.body)
        ref = self.lib.read_file("deploy", "references/checklist.md")
        self.assertIn("STEP 1", ref)

    def test_read_file_rejects_traversal(self):
        with self.assertRaises(ValueError):
            self.lib.read_file("deploy", "../../etc/passwd")

    def test_project_skill_shadows_user_skill(self):
        write_skill(self.project, "deploy", "Project deploy override", "PROJECT DEPLOY")
        lib = SkillLibrary([self.project, self.user])
        self.assertIn("PROJECT DEPLOY", lib.get("deploy").body)

    def test_save_creates_and_updates_skill(self):
        lib = SkillLibrary([self.project, self.user])
        path = lib.save("triage", "Triage failing tests", "BODY V1")
        self.assertTrue(path.is_file())
        self.assertIn("BODY V1", lib.get("triage").body)
        lib.save("triage", "Triage failing tests", "BODY V2")
        self.assertIn("BODY V2", lib.get("triage").body)

    def test_save_rejects_bad_name(self):
        with self.assertRaises(ValueError):
            self.lib.save("../evil", "bad", "body")

    def test_index_text_bounded(self):
        text = self.lib.index_text(max_chars=500)
        self.assertIn("deploy", text)
        self.assertIn("review", text)
        self.assertNotIn("FULL BODY", text)
        self.assertLessEqual(len(text), 500)

    def test_render_skill_roundtrip(self):
        text = render_skill("x", "desc", "BODY")
        meta, body = parse_frontmatter(text)
        self.assertEqual(meta.get("name"), "x")
        self.assertIn("BODY", body)


if __name__ == "__main__":
    unittest.main()
