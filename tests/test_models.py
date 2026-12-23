"""T7: model/provider resolution and fallback chain tests."""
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
    from fish_harness import models  # type: ignore
except Exception:  # pragma: no cover - RED phase
    models = None


class ModelTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.home = pathlib.Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_resolve_mock_and_echo(self):
        self.assertIsNotNone(models, "models module missing")
        spec = models.resolve_provider({"provider": "mock", "model": "m1"})
        self.assertEqual((spec.kind, spec.name, spec.model), ("mock", "mock", "m1"))
        spec = models.resolve_provider({"provider": "echo", "model": "e"})
        self.assertEqual(spec.kind, "echo")

    def test_resolve_custom_provider_with_key_env(self):
        self.assertIsNotNone(models, "models module missing")
        cfg = {
            "provider": "custom:local", "model": "qwen",
            "providers": {"local": {"base_url": "http://127.0.0.1:9/v1", "key_env": "LOCAL_KEY",
                                    "default_model": "qwen-default", "models": ["qwen", "qwen-default"],
                                    "api_mode": "chat_completions"}},
        }
        spec = models.resolve_provider(cfg, env={"LOCAL_KEY": "sk-test"})
        self.assertEqual(spec.name, "local")
        self.assertEqual(spec.kind, "openai-compatible")
        self.assertEqual(spec.base_url, "http://127.0.0.1:9/v1")
        self.assertEqual(spec.api_key, "sk-test")
        self.assertEqual(spec.model, "qwen")
        self.assertEqual(spec.api_mode, "chat_completions")

    def test_custom_provider_default_model_fallback(self):
        self.assertIsNotNone(models, "models module missing")
        cfg = {"provider": "custom:local", "model": "",
               "providers": {"local": {"base_url": "http://x/v1", "key_env": "K",
                                       "default_model": "m-default"}}}
        spec = models.resolve_provider(cfg, env={})
        self.assertEqual(spec.model, "m-default")

    def test_named_provider_and_unknown(self):
        self.assertIsNotNone(models, "models module missing")
        cfg = {"provider": "local", "model": None,
               "providers": {"local": {"base_url": "http://x/v1", "model": "mm"}}}
        self.assertEqual(models.resolve_provider(cfg, env={}).base_url, "http://x/v1")
        with self.assertRaises(ValueError):
            models.resolve_provider({"provider": "does-not-exist", "model": "x"}, env={})

    def test_fallback_chain_switches_on_error(self):
        self.assertIsNotNone(models, "models module missing")
        cfg = {"provider": "mock", "model": "m", "mock_script": [],
               "fallback_providers": [{"provider": "echo", "model": "e"}]}
        chain = models.build_provider_chain(cfg, env={})
        response = chain.complete([{"role": "user", "content": "hi"}], [])
        self.assertEqual(response.text, "echo: hi")
        self.assertEqual(chain.used_index, 1)
        self.assertEqual(len(chain.errors), 1)

    def test_provider_config_from_make_provider_with_fallback(self):
        self.assertIsNotNone(models, "models module missing")
        from fish_harness.providers import make_provider
        provider = make_provider({"provider": "mock", "model": "m", "mock_script": [],
                                  "fallback_providers": [{"provider": "echo"}]})
        self.assertEqual(provider.complete([{"role": "user", "content": "yo"}], []).text, "echo: yo")

    def test_cli_model_and_provider_commands(self):
        self.assertIsNotNone(models, "models module missing")
        from fish_harness import cli
        self.assertEqual(cli.main(["model", "set", "echo-model", "--provider", "echo",
                                   "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["model", "show", "--home", str(self.home)]), 0)
        shown = json.loads(out.getvalue())
        self.assertEqual((shown["model"], shown["provider"]), ("echo-model", "echo"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["model", "list", "--home", str(self.home)]), 0)
        self.assertIn("echo-model", out.getvalue())
        self.assertEqual(cli.main(["provider", "add", "local", "--base-url", "http://x/v1",
                                   "--key-env", "K", "--default-model", "m1",
                                   "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["provider", "list", "--home", str(self.home)]), 0)
        data = json.loads(out.getvalue())
        self.assertEqual(data["providers"]["local"]["default_model"], "m1")
        self.assertEqual(cli.main(["provider", "remove", "local", "--home", str(self.home)]), 0)
        with self.assertRaises(SystemExit):
            cli.main(["provider", "remove", "local", "--home", str(self.home)])


if __name__ == "__main__":
    unittest.main()
