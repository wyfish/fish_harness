"""T7: settings (dotted config paths, env expansion) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import tempfile
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import settings  # type: ignore
except Exception:  # pragma: no cover - RED phase
    settings = None


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.home = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_dotted_get_set_unset(self):
        self.assertIsNotNone(settings, "settings module missing")
        settings.set_config_value(self.home, "model", "gpt-test")
        settings.set_config_value(self.home, "providers.local.base_url", "http://127.0.0.1:9/v1")
        cfg = settings.load_home_config(self.home)
        self.assertEqual(cfg["model"], "gpt-test")
        self.assertEqual(cfg["providers"]["local"]["base_url"], "http://127.0.0.1:9/v1")
        self.assertEqual(settings.config_get(self.home, "providers.local.base_url"), "http://127.0.0.1:9/v1")
        self.assertEqual(settings.config_get(self.home, "providers.missing", "fallback"), "fallback")
        self.assertTrue(settings.unset_config_value(self.home, "providers.local.base_url"))
        leftover = (settings.load_home_config(self.home).get("providers") or {}).get("local") or {}
        self.assertNotIn("base_url", leftover)
        self.assertFalse(settings.unset_config_value(self.home, "nope.nothing"))

    def test_parse_value_types(self):
        self.assertIsNotNone(settings, "settings module missing")
        self.assertEqual(settings.parse_value("true"), True)
        self.assertEqual(settings.parse_value("12"), 12)
        self.assertEqual(settings.parse_value("1.5"), 1.5)
        self.assertEqual(settings.parse_value("hello world"), "hello world")
        self.assertEqual(settings.parse_value("[1, 2]"), [1, 2])

    def test_expand_env_in_loaded_config(self):
        self.assertIsNotNone(settings, "settings module missing")
        (self.home / "config.json").write_text(json.dumps({
            "providers": {"p": {"key_env": "MY_KEY", "api_key": "${MY_KEY}"}},
            "mcp_servers": {"s": {"headers": {"Authorization": "Bearer ${env:MY_KEY}"}}},
            "literal": "${NOPE}",
        }))
        from fish_harness.config import load_config
        cfg = load_config(self.home, home=self.home, env={"MY_KEY": "sk-abc"})
        self.assertEqual(cfg["providers"]["p"]["api_key"], "sk-abc")
        self.assertEqual(cfg["mcp_servers"]["s"]["headers"]["Authorization"], "Bearer sk-abc")
        self.assertEqual(cfg["literal"], "${NOPE}")

    def test_cli_config_get_set_unset_show(self):
        self.assertIsNotNone(settings, "settings module missing")
        from fish_harness import cli
        self.assertEqual(cli.main(["config", "set", "model", "echo", "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["config", "get", "model", "--home", str(self.home)]), 0)
        self.assertEqual(out.getvalue().strip(), "echo")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["config", "show", "--home", str(self.home)]), 0)
        self.assertEqual(json.loads(out.getvalue())["model"], "echo")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["config", "path", "--home", str(self.home)]), 0)
        self.assertEqual(out.getvalue().strip(), str(self.home / "config.json"))
        self.assertEqual(cli.main(["config", "unset", "model", "--home", str(self.home)]), 0)
        self.assertNotIn("model", settings.load_home_config(self.home))


if __name__ == "__main__":
    unittest.main()
