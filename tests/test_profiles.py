"""T8: profiles (each profile is an isolated home directory) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import tempfile
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import profiles  # type: ignore
except Exception:  # pragma: no cover - RED phase
    profiles = None


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_create_list_use_isolated_home(self):
        self.assertIsNotNone(profiles, "profiles module missing")
        manager = profiles.ProfileManager(self.base)
        self.assertEqual(manager.list(), ["default"])
        home = manager.create("work")
        self.assertTrue(home.is_dir())
        for sub in ("sessions", "skills", "plugins", "cron", "agents", "gateway", "memories"):
            self.assertTrue((home / sub).is_dir(), sub)
        self.assertEqual(manager.list(), ["default", "work"])
        manager.use("work")
        self.assertEqual(manager.current(), "work")
        resolved, name = profiles.resolve_home(self.base, env={})
        self.assertEqual(name, "work")
        self.assertEqual(resolved, home)

    def test_resolve_precedence(self):
        self.assertIsNotNone(profiles, "profiles module missing")
        manager = profiles.ProfileManager(self.base)
        manager.create("work")
        manager.create("other")
        manager.use("work")
        self.assertEqual(profiles.resolve_home(self.base, profile="other", env={})[1], "other")
        self.assertEqual(profiles.resolve_home(self.base, env={"FISH_PROFILE": "other"})[1], "other")
        self.assertEqual(profiles.resolve_home(self.base, env={})[1], "work")
        with self.assertRaises(KeyError):
            profiles.resolve_home(self.base, profile="ghost", env={})

    def test_create_validation_and_clone(self):
        self.assertIsNotNone(profiles, "profiles module missing")
        manager = profiles.ProfileManager(self.base)
        with self.assertRaises(ValueError):
            manager.create("Bad Name!")
        with self.assertRaises(ValueError):
            manager.create("default")
        (self.base / "config.json").write_text(json.dumps({"model": "cloned-model"}))
        manager.create("work")
        with self.assertRaises(FileExistsError):
            manager.create("work")
        manager.create("clone1", clone=True)
        self.assertEqual(json.loads((self.base / "profiles/clone1/config.json").read_text())["model"],
                         "cloned-model")
        info = manager.show("clone1")
        self.assertEqual(info["name"], "clone1")
        self.assertTrue(info["exists"])
        self.assertEqual(info["home"], str(self.base / "profiles/clone1"))

    def test_delete_rules(self):
        self.assertIsNotNone(profiles, "profiles module missing")
        manager = profiles.ProfileManager(self.base)
        manager.create("work")
        manager.use("work")
        with self.assertRaises(ValueError):
            manager.delete("default")
        with self.assertRaises(ValueError):
            manager.delete("work")
        manager.use("default")
        self.assertTrue(manager.delete("work"))
        self.assertFalse((self.base / "profiles/work").exists())

    def test_cli_profile_commands_and_isolation(self):
        self.assertIsNotNone(profiles, "profiles module missing")
        from fish_harness import cli, settings
        with mock.patch.dict("os.environ", {"FISH_PROFILE": ""}, clear=False):
            self.assertEqual(cli.main(["profile", "create", "work", "--home", str(self.base)]), 0)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["profile", "list", "--home", str(self.base)]), 0)
            self.assertIn("work", out.getvalue())
            self.assertEqual(cli.main(["profile", "use", "work", "--home", str(self.base)]), 0)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(cli.main(["profile", "current", "--home", str(self.base)]), 0)
            self.assertEqual(out.getvalue().strip(), "work")
            # writes scoped by --profile land in the profile home, not the base home
            self.assertEqual(cli.main(["config", "set", "model", "echo-model",
                                       "--profile", "work", "--home", str(self.base)]), 0)
            self.assertEqual(settings.load_home_config(self.base / "profiles/work")["model"], "echo-model")
            self.assertNotIn("model", settings.load_home_config(self.base))


if __name__ == "__main__":
    unittest.main()
