"""r13: rename Hermes Market -> 技能与插件, list installed plugins+skills, git install."""
from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"


def make_git_repo(path: pathlib.Path, files: dict[str, str]) -> str:
    path.mkdir(parents=True, exist_ok=True)
    for rel, content in files.items():
        target = path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=path, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=path, check=True)
    subprocess.run(["git", "add", "."], cwd=path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=path, check=True)
    return "file://" + str(path)


class GitInstallTests(unittest.TestCase):
    def _guarded(self, fn):
        try:
            fn()
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    def test_git_source_detection(self):
        def body():
            from fish_harness.git_source import is_git_source

            self.assertTrue(is_git_source("git+https://example.com/a/b.git"))
            self.assertTrue(is_git_source("https://github.com/owner/repo"))
            self.assertTrue(is_git_source("https://github.com/owner/repo.git"))
            self.assertTrue(is_git_source("git@github.com:owner/repo.git"))
            self.assertTrue(is_git_source("file:///tmp/repo"))
            self.assertTrue(is_git_source("https://github.com/owner/repo#v2"))
            self.assertFalse(is_git_source("https://example.com/SKILL.md"))

        self._guarded(body)

    def test_install_skill_from_git_repo_and_update(self):
        def body():
            from fish_harness.skillhub import SkillHub

            with tempfile.TemporaryDirectory() as tmp:
                base = pathlib.Path(tmp)
                home = base / "home"
                project = base / "project"
                project.mkdir()
                url = make_git_repo(base / "skillrepo", {
                    "SKILL.md": "---\nname: git-skill\ndescription: from git\nversion: 1.0.0\n---\n\nBody\n",
                    "references/a.md": "ref",
                })
                hub = SkillHub(home, project)
                rec = hub.install(url)
                self.assertEqual(rec["name"], "git-skill")
                self.assertTrue((home / "skills" / "git-skill" / "SKILL.md").is_file())
                self.assertFalse((home / "skills" / "git-skill" / ".git").exists())
                self.assertEqual(rec["source"], url)
                updated = hub.update("git-skill")
                self.assertTrue(updated)

        self._guarded(body)

    def test_install_plugin_from_git_repo(self):
        def body():
            from fish_harness.pluginsys import PluginManager

            with tempfile.TemporaryDirectory() as tmp:
                base = pathlib.Path(tmp)
                home = base / "home"
                url = make_git_repo(base / "pluginrepo", {
                    "plugin.yaml": "name: git-plugin\nversion: 1.0.0\ndescription: demo\nkind: standalone\n",
                    "__init__.py": "def register(ctx):\n    pass\n",
                })
                manager = PluginManager(home, cwd=str(base), config={})
                rec = manager.install(url)
                self.assertEqual(rec["name"], "git-plugin")
                self.assertIn("git-plugin", manager.discover())
                self.assertFalse((home / "plugins" / "git-plugin" / ".git").exists())

        self._guarded(body)

    def test_desktop_api_git_install_skill_and_plugin(self):
        def body():
            from fish_harness import desktop_api

            with tempfile.TemporaryDirectory() as tmp:
                base = pathlib.Path(tmp)
                home = base / "home"
                work = base / "work"
                work.mkdir()
                skill_url = make_git_repo(base / "skillsrc", {
                    "SKILL.md": "---\nname: api-git-skill\ndescription: api git\nversion: 1.0.0\n---\n\nBody\n",
                })
                plugin_url = make_git_repo(base / "pluginsrc", {
                    "plugin.yaml": "name: api-git-plugin\nversion: 1.0.0\ndescription: demo\nkind: standalone\n",
                    "__init__.py": "def register(ctx):\n    pass\n",
                })
                console = types.SimpleNamespace(home=str(home), cwd=str(work), config={})
                status, payload = desktop_api.dispatch(
                    console, "POST", "/skills/install", {}, {"source": skill_url})
                self.assertEqual(status, 201)
                self.assertEqual(payload["name"], "api-git-skill")
                status2, payload2 = desktop_api.dispatch(
                    console, "POST", "/plugins/install", {}, {"source": plugin_url})
                self.assertEqual(status2, 201)
                self.assertEqual(payload2["name"], "api-git-plugin")

        self._guarded(body)


class SkillsPluginsPageTests(unittest.TestCase):
    def setUp(self):
        self.pages = (DESKTOP / "HermesPages.swift").read_text(encoding="utf-8")
        self.shell = (DESKTOP / "ShellViews.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.all_swift = "\n".join(p.read_text(encoding="utf-8") for p in sorted(DESKTOP.glob("*.swift")))
        if "// MARK: - 技能与插件" in self.pages:
            market = self.pages[self.pages.index("// MARK: - 技能与插件"):]
            self.market = market[:market.index("// MARK: - 资源库")]
        else:
            self.market = self.pages

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_renamed_to_skills_and_plugins_everywhere(self):
        self.assertNotIn("Hermes 市场", self.all_swift)
        self.assertIn('case .market: return "技能与插件"', self.app)
        self.assertIn('case .market: return "技能与插件"', self.shell)
        self.assertIn('PageHeader("技能与插件"', self.market)
        self.assertIn('title: "技能与插件"', self.shell)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_lists_installed_skills_and_plugins_together(self):
        self.assertIn("已安装技能", self.market)
        self.assertIn("已安装插件", self.market)
        self.assertIn("ForEach(filteredSkills)", self.market)
        self.assertIn("ForEach(filteredPlugins)", self.market)
        self.assertIn('model.skills.filter { $0.source == nil || $0.source == "installed" }', self.market)
        self.assertIn("尚未安装技能", self.market)
        self.assertIn("尚未安装插件", self.market)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_git_install_skill_plugin_and_local_install_controls(self):
        for needle in [
            "从 Git 安装技能", "从 Git 安装插件",
            "从文件夹安装技能…", "从 zip 安装技能…",
            "从文件夹安装插件…", "从 zip 安装插件…",
            "Git 仓库地址", "搜索技能与插件",
            "installSkillSource", "installPluginSource",
        ]:
            self.assertIn(needle, self.market, f"missing control: {needle}")
        self.assertIn("client.installSkill(source:", self.market)
        self.assertIn("client.installPlugin(source:", self.market)

    @unittest.skip("r57: legacy Swift desktop retired; Electron migration covers this UI")
    def test_no_market_tabs_language_remains(self):
        self.assertNotIn('tabButton("插件"', self.market)
        self.assertNotIn('tabButton("技能"', self.market)
        self.assertNotIn("Hermes 市场", self.pages)


if __name__ == "__main__":
    unittest.main()
