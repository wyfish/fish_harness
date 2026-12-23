"""r82: project-level skills/ management mechanism + migrated Hermes software-development pack."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def _write_skill(directory: pathlib.Path, name: str, description: str, body: str = "body") -> pathlib.Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "SKILL.md"
    path.write_text(f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n", encoding="utf-8")
    return path


class ProjectSkillManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.project = self.base / "project"
        self.project.mkdir()
        self.home = self.base / "home"
        from fish_harness.skill_manager import ProjectSkillManager
        self.mgr = ProjectSkillManager(self.project, home=self.home)

    def test_create_list_registry_verify_index(self):
        record = self.mgr.create("demo-skill", "Demo description", "Step one")
        self.assertEqual(record["name"], "demo-skill")
        self.assertTrue((self.project / "skills" / "demo-skill" / "SKILL.md").is_file())
        rows = self.mgr.list()
        self.assertEqual([r["name"] for r in rows], ["demo-skill"])
        self.assertEqual(rows[0]["source"], "created")
        registry = json.loads((self.project / "skills" / "registry.json").read_text(encoding="utf-8"))
        self.assertIn("demo-skill", registry["skills"])
        report = self.mgr.verify()
        self.assertTrue(report["ok"], report)
        index = self.mgr.index()
        text = index.read_text(encoding="utf-8")
        self.assertIn("demo-skill", text)
        self.assertTrue(self.mgr.remove("demo-skill"))
        self.assertFalse(self.mgr.list())

    def test_install_local_dir_and_read_reference(self):
        src = self.base / "src-skill"
        _write_skill(src, "installed-skill", "Installed from local dir", "Follow ref")
        (src / "references").mkdir()
        (src / "references" / "guide.md").write_text("guide body", encoding="utf-8")
        record = self.mgr.install(str(src))
        self.assertEqual(record["name"], "installed-skill")
        skill = self.mgr.library().get("installed-skill")
        self.assertIsNotNone(skill)
        self.assertIn("guide body", self.mgr.library().read_file("installed-skill", "references/guide.md"))
        self.assertTrue(self.mgr.verify()["ok"])

    def test_install_zip_traversal_rejected(self):
        bad = self.base / "bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("../evil.txt", "nope")
            zf.writestr("SKILL.md", "---\nname: bad\ndescription: d\n---\nbody")
        with self.assertRaises(ValueError):
            self.mgr.install(str(bad))
        self.assertFalse((self.base / "evil.txt").exists())

    def test_sync_pack_registers_subskills_and_excludes_state(self):
        pack = self.base / "pack-src"
        _write_skill(pack, "demo-pack", "Pack root", "root body")
        _write_skill(pack / "alpha", "alpha", "Alpha skill")
        _write_skill(pack / "alpha" / "nested-skill", "not-a-skill", "too deep") if False else None
        (pack / ".git").mkdir()
        (pack / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
        (pack / ".hermes" / "state").mkdir(parents=True)
        (pack / ".hermes" / "state" / "x.json").write_text("{}", encoding="utf-8")
        result = self.mgr.sync_pack(str(pack), "demo-pack", source_label="test:pack")
        self.assertEqual(result["name"], "demo-pack")
        self.assertEqual(result["skills"], 2)
        copied = self.project / "skills" / "demo-pack"
        self.assertFalse((copied / ".git").exists())
        self.assertFalse((copied / ".hermes").exists())
        report = self.mgr.verify()
        self.assertTrue(report["ok"], report)
        rows = {row["name"]: row for row in self.mgr.list()}
        self.assertEqual(rows["alpha"]["pack"], "demo-pack")
        self.assertEqual(rows["demo-pack"]["pack"], "demo-pack")
        with self.assertRaises(ValueError):
            self.mgr.remove("alpha")
        self.assertTrue(self.mgr.remove("alpha", force=True))
        with self.assertRaises(ValueError):
            self.mgr.remove("demo-pack")
        self.assertTrue(self.mgr.remove("demo-pack", force=True))

    def test_verify_flags_missing_description_and_duplicates(self):
        bad = self.project / "skills" / "bad-skill"
        bad.mkdir(parents=True)
        (bad / "SKILL.md").write_text("---\nname: bad-skill\n---\nbody", encoding="utf-8")
        _write_skill(self.project / "skills" / "one", "dup", "A")
        _write_skill(self.project / "skills" / "two", "dup", "B")
        report = self.mgr.verify()
        self.assertFalse(report["ok"])
        issues = " ".join(item["issue"] for item in report["issues"])
        self.assertIn("missing description", issues)
        self.assertIn("duplicate skill name", issues)


class RuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def test_project_skills_root_shadows_home_and_receives_saves(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import EchoProvider

        _write_skill(self.home / "skills" / "shared-skill", "shared-skill", "from-home")
        _write_skill(self.project / "skills" / "shared-skill", "shared-skill", "from-project")
        runtime = FishRuntime(str(self.project), home=self.home,
                              config={"provider": "echo", "model": "echo"},
                              provider=EchoProvider())
        try:
            self.assertEqual(runtime.skills.get("shared-skill").description, "from-project")
            saved = runtime.skills.save("new-skill", "created by agent", "body")
            self.assertEqual(saved.parent.parent, (self.project / "skills").resolve())
            self.assertTrue((self.project / "skills" / "new-skill" / "SKILL.md").is_file())
            self.assertFalse((self.home / "skills" / "new-skill").exists())
        finally:
            runtime.mcp.close_all()

    def test_without_project_skills_dir_saves_to_home(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.providers import EchoProvider
        runtime = FishRuntime(str(self.project), home=self.home,
                              config={"provider": "echo", "model": "echo"},
                              provider=EchoProvider())
        try:
            saved = runtime.skills.save("home-skill", "desc", "body")
            self.assertEqual(saved.parent.parent.resolve(), (self.home / "skills").resolve())
        finally:
            runtime.mcp.close_all()

    def test_skillhub_library_priority_and_project_target(self):
        from fish_harness.skillhub import SkillHub
        _write_skill(self.home / "skills" / "prio-skill", "prio-skill", "home-desc")
        _write_skill(self.project / "skills" / "prio-skill", "prio-skill", "project-desc")
        hub = SkillHub(self.home, self.project)
        self.assertEqual(hub.library().get("prio-skill").description, "project-desc")
        project_hub = SkillHub(self.home, self.project, skills_root=self.project / "skills")
        record = project_hub.create_skill("hub-created", "via hub", "body")
        self.assertEqual(record["name"], "hub-created")
        self.assertTrue((self.project / "skills" / "hub-created" / "SKILL.md").is_file())
        self.assertFalse((self.home / "skills" / "hub-created").exists())


class MigratedPackTests(unittest.TestCase):
    def test_migrated_software_development_pack_is_discoverable(self):
        from fish_harness.skills import SkillLibrary
        skills_root = ROOT / "skills"
        self.assertTrue((skills_root / "software-development" / "SKILL.md").is_file())
        library = SkillLibrary([skills_root])
        root_skill = library.get("software-development")
        self.assertIsNotNone(root_skill)
        self.assertIn("workflow", root_skill.description.lower())
        for name in ("lean-disciplined-execution", "dual-review", "final-verification",
                     "claw-inspired-operator", "workflow-shared-references"):
            skill = library.get(name)
            self.assertIsNotNone(skill, f"missing migrated skill: {name}")
            self.assertTrue(skill.description.strip())
        sub = library.read_file("software-development", "lean-disciplined-execution/SKILL.md")
        self.assertIn("lean", sub.lower())

    def test_registry_verify_and_index_are_green(self):
        from fish_harness.skill_manager import ProjectSkillManager
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            manager = ProjectSkillManager(ROOT, home=pathlib.Path(tmp) / "home")
            report = manager.verify()
        self.assertTrue(report["ok"], [i for i in report["issues"] if not i["issue"].startswith("registry")][:5])
        registry = json.loads((ROOT / "skills" / "registry.json").read_text(encoding="utf-8"))
        pack = registry["packs"]["software-development"]
        self.assertIn("hermes", pack["source"])
        self.assertTrue(pack["tree_sha256"])
        self.assertGreater(pack["files"], 100)
        index_text = (ROOT / "skills" / "INDEX.md").read_text(encoding="utf-8")
        self.assertIn("lean-disciplined-execution", index_text)
        self.assertIn("Pack: software-development", index_text)
        rows = {row["name"]: row for row in manager.list()}
        self.assertEqual(rows["lean-disciplined-execution"]["pack"], "software-development")
        self.assertEqual(rows["software-development"]["pack"], "software-development")


class ManageSkillsCliTests(unittest.TestCase):
    def test_cli_create_list_verify(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            project = pathlib.Path(tmp) / "proj"
            project.mkdir()
            home = pathlib.Path(tmp) / "home"
            script = str(ROOT / "scripts" / "manage_skills.py")
            proc = subprocess.run([sys.executable, "-B", script, "--root", str(project),
                                   "--home", str(home), "create", "cli-skill",
                                   "--description", "from cli", "--body", "hello"],
                                  capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((project / "skills" / "cli-skill" / "SKILL.md").is_file())
            listing = subprocess.run([sys.executable, "-B", script, "--root", str(project),
                                      "--home", str(home), "list"],
                                     capture_output=True, text=True, timeout=60)
            self.assertIn("cli-skill", listing.stdout)
            verify = subprocess.run([sys.executable, "-B", script, "--root", str(project),
                                     "--home", str(home), "verify"],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(verify.returncode, 0, verify.stdout + verify.stderr)


if __name__ == "__main__":
    unittest.main()
