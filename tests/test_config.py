import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.config import DEFAULTS, fish_home, load_config


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.home = self.base / "home"
        self.project = self.base / "project"
        self.home.mkdir()
        self.project.mkdir()

    def test_defaults_present(self):
        cfg = load_config(self.project, home=self.home, env={})
        self.assertEqual(cfg["permission_mode"], "workspace-write")
        self.assertEqual(cfg["approval_policy"], "on-request")
        self.assertEqual(cfg["max_spawn_depth"], 3)
        self.assertEqual(cfg["provider"], "mock")

    def test_home_and_project_merge_order(self):
        write_json(self.home / "config.json", {"model": "home-model", "context_window": 9000})
        write_json(self.project / ".fish_harness" / "config.json", {"model": "project-model"})
        cfg = load_config(self.project, home=self.home, env={})
        self.assertEqual(cfg["model"], "project-model")
        self.assertEqual(cfg["context_window"], 9000)

    def test_profile_overrides_home_but_not_project(self):
        write_json(self.home / "config.json", {"model": "home-model", "max_spawn_depth": 2})
        write_json(self.home / "profiles" / "reviewer.json", {"model": "review-model"})
        cfg = load_config(self.project, profile="reviewer", home=self.home, env={})
        self.assertEqual(cfg["model"], "review-model")
        self.assertEqual(cfg["max_spawn_depth"], 2)

    def test_bundle_layers_apply_before_user_config(self):
        write_json(self.home / "bundles" / "core.json", {"provider": "bundle-provider", "context_window": 42000})
        write_json(self.home / "config.json", {"model": "m"})
        cfg = load_config(self.project, home=self.home, env={})
        self.assertEqual(cfg["provider"], "bundle-provider")
        self.assertEqual(cfg["context_window"], 42000)

    def test_env_overrides(self):
        cfg = load_config(self.project, home=self.home,
                          env={"FISH_MODEL": "env-model", "FISH_PROVIDER": "openai",
                               "FISH_PERMISSION_MODE": "read-only"})
        self.assertEqual(cfg["model"], "env-model")
        self.assertEqual(cfg["provider"], "openai")
        self.assertEqual(cfg["permission_mode"], "read-only")

    def test_fish_home_env_override(self):
        self.assertEqual(fish_home({"FISH_HARNESS_HOME": str(self.base / "h2")}), str(self.base / "h2"))
        self.assertTrue(fish_home({}).endswith(".fish_harness"))

    def test_invalid_json_is_ignored_with_warning(self):
        (self.home / "config.json").write_text("{broken")
        cfg = load_config(self.project, home=self.home, env={})
        self.assertEqual(cfg["model"], DEFAULTS["model"])


if __name__ == "__main__":
    unittest.main()
