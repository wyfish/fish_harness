"""T14: plugin system (manifest, discovery, ctx registration, unload, install, CLI) tests."""
from __future__ import annotations

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

try:
    from fish_harness import pluginsys  # type: ignore
except Exception:  # pragma: no cover - RED phase
    pluginsys = None

PLUGIN_CODE = '''\
from pathlib import Path


def register(ctx):
    def hello_tool(tc, args):
        return "hello " + str(args.get("name", "world"))

    ctx.register_tool({
        "name": "hello_tool", "description": "say hello",
        "parameters": {"type": "object", "properties": {"name": {"type": "string"}}},
        "handler": hello_tool, "toolset": "plugin",
    })

    def guard(payload):
        if payload.get("tool") == "shell" and "forbidden" in str(payload.get("args")):
            return {"decision": "block", "reason": "blocked by plugin"}
        return None

    ctx.register_hook("pre_tool_use", guard)
    ctx.register_command("hello", lambda arg="": f"plugin command: {arg}")
    ctx.register_skill("hello-skill", "skill from plugin", "Plugin skill body")

    def cleanup():
        (ctx.data_dir / "unloaded.txt").write_text("bye")

    ctx.on_unload(cleanup)
'''


def write_plugin(root: pathlib.Path, name: str = "hello", manifest: str | None = None,
                 code: str = PLUGIN_CODE) -> pathlib.Path:
    directory = root / name
    directory.mkdir(parents=True, exist_ok=True)
    if manifest is None:
        (directory / "plugin.yaml").write_text(
            "name: hello\nversion: 1.2.0\ndescription: test plugin\nkind: standalone\n"
            "provides_tools: [hello_tool]\nprovides_hooks:\n  - pre_tool_use\n")
    elif manifest.startswith("{"):
        (directory / "plugin.json").write_text(manifest)
    else:
        (directory / "plugin.yaml").write_text(manifest)
    (directory / "__init__.py").write_text(code)
    return directory


class PluginTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.project = self.base / "project"
        self.project.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def _runtime(self):
        from fish_harness.agent import FishRuntime
        from fish_harness.config import load_config
        config = load_config(self.project, home=self.home, env={})
        return FishRuntime(self.project, config=config, home=self.home, provider=None)

    def test_simple_yaml_parser(self):
        self.assertIsNotNone(pluginsys, "pluginsys module missing")
        data = pluginsys.parse_simple_yaml(
            "name: demo\nversion: 1.0\nenabled: true\nlist: [a, b]\nhooks:\n  - pre_tool_use\n")
        self.assertEqual(data["name"], "demo")
        self.assertEqual(data["enabled"], True)
        self.assertEqual(data["list"], ["a", "b"])
        self.assertEqual(data["hooks"], ["pre_tool_use"])

    def test_runtime_loads_plugin_tool_hook_skill_command_and_unloads(self):
        self.assertIsNotNone(pluginsys, "pluginsys module missing")
        write_plugin(self.home / "plugins")
        runtime = self._runtime()
        try:
            tool = runtime.registry.get("hello_tool")
            self.assertIsNotNone(tool)
            self.assertEqual(tool.handler(runtime.tool_ctx, {"name": "fish"}), "hello fish")
            self.assertEqual(runtime.plugins.commands["hello"]("x"), "plugin command: x")
            skill = runtime.skills.get("plugin:hello:hello-skill")
            self.assertIsNotNone(skill)
            self.assertIn("Plugin skill body", skill.body)
            blocked = runtime.hooks.run("pre_tool_use", {"tool": "shell", "args": {"command": "forbidden"}})
            self.assertTrue(blocked.blocked)
            allowed = runtime.hooks.run("pre_tool_use", {"tool": "shell", "args": {"command": "ls"}})
            self.assertFalse(allowed.blocked)
            self.assertTrue(runtime.plugins.unload("hello"))
            self.assertIsNone(runtime.registry.get("hello_tool"))
            self.assertIsNone(runtime.skills.get("plugin:hello:hello-skill"))
            self.assertNotIn("hello", runtime.plugins.commands)
            self.assertFalse(runtime.hooks.run("pre_tool_use",
                                               {"tool": "shell", "args": {"command": "forbidden"}}).blocked)
            unloaded = self.home / "plugin-data" / "hello" / "unloaded.txt"
            self.assertEqual(unloaded.read_text(), "bye")
        finally:
            runtime.mcp.close_all()

    def test_discover_enable_disable_and_bad_plugins(self):
        self.assertIsNotNone(pluginsys, "pluginsys module missing")
        write_plugin(self.home / "plugins")
        broken = write_plugin(self.home / "plugins", "broken", code="def not_register():\n    pass\n")
        self.assertTrue(broken.is_dir())
        manager = pluginsys.PluginManager(self.home, cwd=self.project, config={})
        discovered = manager.discover()
        self.assertIn("hello", discovered)
        self.assertIn("broken", discovered)
        records = manager.load_all()
        self.assertEqual(records["hello"]["status"], "loaded")
        self.assertEqual(records["broken"]["status"], "failed")
        self.assertIn("register", records["broken"]["error"])
        manager.disable("hello")
        self.assertFalse(manager.enabled("hello"))
        manager.enable("hello")
        self.assertTrue(manager.enabled("hello"))
        # explicit enabled whitelist
        manager2 = pluginsys.PluginManager(self.home, cwd=self.project,
                                           config={"plugins": {"enabled": ["broken"]}})
        self.assertFalse(manager2.enabled("hello"))
        self.assertTrue(manager2.enabled("broken"))

    def test_install_dir_zip_and_remove(self):
        self.assertIsNotNone(pluginsys, "pluginsys module missing")
        src = write_plugin(self.base / "src")
        manager = pluginsys.PluginManager(self.home, cwd=self.project, config={})
        record = manager.install(str(src))
        self.assertEqual(record["name"], "hello")
        self.assertTrue((self.home / "plugins" / "hello" / "plugin.yaml").is_file())
        archive = self.base / "plugin.zip"
        with zipfile.ZipFile(archive, "w") as zf:
            zf.writestr("plugin.json", json.dumps({"name": "zipped", "version": "1.0.0"}))
            zf.writestr("__init__.py", "def register(ctx):\n    pass\n")
        record = manager.install(str(archive))
        self.assertEqual(record["name"], "zipped")
        evil = self.base / "evil.zip"
        with zipfile.ZipFile(evil, "w") as zf:
            zf.writestr("../escape.txt", "bad")
        with self.assertRaises(ValueError):
            manager.install(str(evil))
        self.assertTrue(manager.remove("zipped"))
        self.assertFalse(manager.remove("zipped"))

    def test_cli_plugins_commands(self):
        self.assertIsNotNone(pluginsys, "pluginsys module missing")
        from fish_harness import cli, settings
        src = write_plugin(self.base / "src")
        base_args = ["--home", str(self.home), "--cwd", str(self.project)]
        self.assertEqual(cli.main(["plugins", "install", str(src)] + base_args), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["plugins", "list", "--json"] + base_args), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["name"], "hello")
        self.assertTrue(rows[0]["enabled"])
        self.assertEqual(cli.main(["plugins", "disable", "hello"] + base_args), 0)
        self.assertIn("hello", settings.load_home_config(self.home)["plugins"]["disabled"])
        self.assertEqual(cli.main(["plugins", "enable", "hello"] + base_args), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["plugins", "show", "hello", "--json"] + base_args), 0)
        shown = json.loads(out.getvalue())
        self.assertEqual(shown["manifest"]["version"], "1.2.0")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["plugins", "loaded", "--json"] + base_args), 0)
        loaded = json.loads(out.getvalue())
        self.assertEqual(loaded["hello"]["status"], "loaded")
        self.assertEqual(cli.main(["plugins", "remove", "hello"] + base_args), 0)


if __name__ == "__main__":
    unittest.main()
