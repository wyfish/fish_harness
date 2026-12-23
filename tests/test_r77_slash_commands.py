"""r77: shared slash-command registry, CLI REPL parity and desktop parity."""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DESKTOP_SRC = ROOT / "apps" / "desktop" / "src"
sys.path.insert(0, str(SRC))

SHARED = ["/help", "/new", "/compact", "/title", "/fork", "/skills", "/model",
          "/reasoning", "/status", "/usage", "/export"]


class SlashRegistryTests(unittest.TestCase):
    def test_registry_lists_shared_and_surface_specific_commands(self):
        from fish_harness import commands

        cli_names = [item.name for item in commands.for_surface("cli")]
        desktop_names = [item.name for item in commands.for_surface("desktop")]
        for name in SHARED:
            self.assertIn(name, cli_names)
            self.assertIn(name, desktop_names)
        self.assertIn("/quit", cli_names)
        self.assertNotIn("/quit", desktop_names)
        self.assertIn("/side", desktop_names)
        self.assertNotIn("/side", cli_names)

    def test_aliases_and_parse(self):
        from fish_harness import commands

        self.assertEqual(commands.resolve("/reset").name, "/new")
        self.assertEqual(commands.resolve("/branch").name, "/fork")
        self.assertEqual(commands.resolve("/exit").name, "/quit")
        self.assertEqual(commands.resolve("/q", surface="cli").name, "/quit")
        self.assertIsNone(commands.resolve("/q", surface="desktop"))
        self.assertIsNone(commands.resolve("plain text"))
        command, arg = commands.parse("/compact focus on auth", surface="cli")
        self.assertEqual(command.name, "/compact")
        self.assertEqual(arg, "focus on auth")
        command, arg = commands.parse("/side", surface="cli")
        self.assertIsNone(command)

    def test_help_text_respects_surface(self):
        from fish_harness import commands

        cli_help = commands.help_text("cli")
        desktop_help = commands.help_text("desktop")
        for name in SHARED:
            self.assertIn(name, cli_help)
            self.assertIn(name, desktop_help)
        self.assertIn("/quit", cli_help)
        self.assertIn("/side", desktop_help)
        self.assertNotIn("/quit", desktop_help)
        self.assertNotIn("/side", cli_help)


class CommandsApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def test_commands_endpoint_returns_registry(self):
        from fish_harness import desktop_api

        status, payload = desktop_api.dispatch(self.console, "GET", "/commands", {"surface": ["desktop"]}, {})
        self.assertEqual(status, 200, payload)
        names = [item["name"] for item in payload["commands"]]
        for name in SHARED + ["/side"]:
            self.assertIn(name, names)
        self.assertNotIn("/quit", names)
        self.assertIn("xhigh", payload["reasoning_levels"])

        status, payload = desktop_api.dispatch(self.console, "GET", "/commands", {"surface": ["cli"]}, {})
        self.assertEqual(status, 200, payload)
        names = [item["name"] for item in payload["commands"]]
        self.assertIn("/quit", names)
        self.assertNotIn("/side", names)

        status, _ = desktop_api.dispatch(self.console, "POST", "/commands", {}, {})
        self.assertEqual(status, 405)
        status, error = desktop_api.dispatch(self.console, "GET", "/commands", {"surface": ["bogus"]}, {})
        self.assertEqual(status, 400)
        self.assertIn("unknown surface", error["error"])


class CliReplSlashTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.root = base / "project"
        self.home = base / "home"
        self.root.mkdir()
        self.home.mkdir()
        skill_dir = self.home / "skills" / "demo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "---\nname: demo\ndescription: Demo skill\n---\nBODY\n", encoding="utf-8")

    def test_repl_commands(self):
        script = "\n".join([
            "/help", "/status", "/title My Title", "/title", "/skills", "/model",
            "/model echo-2", "/reasoning low", "/reasoning", "/usage",
            "/export", "/fork", "/new", "/quit",
        ]) + "\n"
        env = dict(os.environ, PYTHONPATH=str(SRC), FISH_HARNESS_HOME=str(self.home))
        result = subprocess.run(
            [sys.executable, "-m", "fish_harness.cli", "repl", "--provider", "echo", "--cwd", str(self.root)],
            cwd=self.root, env=env, input=script, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=120)
        out = result.stdout or ""
        err = result.stderr or ""
        self.assertEqual(result.returncode, 0, err + out)
        for name in SHARED + ["/quit"]:
            self.assertIn(name, out)
        self.assertIn("title -> My Title", out)
        self.assertIn("demo: Demo skill", out)
        self.assertIn("model -> echo-2", out)
        self.assertIn("reasoning -> low", out)
        self.assertIn("context:", out)
        self.assertIn("forked session", out)
        self.assertIn("new session", out)
        exported = list(self.root.glob("*.md"))
        self.assertTrue(exported, "export should write a markdown file into cwd")
        self.assertIn("# My Title", exported[0].read_text(encoding="utf-8"))

    def test_repl_unknown_slash_is_sent_as_message(self):
        env = dict(os.environ, PYTHONPATH=str(SRC), FISH_HARNESS_HOME=str(self.home))
        result = subprocess.run(
            [sys.executable, "-m", "fish_harness.cli", "repl", "--provider", "echo", "--cwd", str(self.root)],
            cwd=self.root, env=env, input="/nope hello\n/quit\n", capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("echo: /nope hello", result.stdout)

    def test_repl_invalid_reasoning_level(self):
        env = dict(os.environ, PYTHONPATH=str(SRC), FISH_HARNESS_HOME=str(self.home))
        result = subprocess.run(
            [sys.executable, "-m", "fish_harness.cli", "repl", "--provider", "echo", "--cwd", str(self.root)],
            cwd=self.root, env=env, input="/reasoning turbo\n/quit\n", capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("invalid reasoning level", result.stdout)

    def test_repl_compact_reports_reason_when_not_run(self):
        env = dict(os.environ, PYTHONPATH=str(SRC), FISH_HARNESS_HOME=str(self.home))
        result = subprocess.run(
            [sys.executable, "-m", "fish_harness.cli", "repl", "--provider", "echo", "--cwd", str(self.root)],
            cwd=self.root, env=env, input="/compact focus\n/quit\n", capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("compaction not run:", result.stdout)


class ReplLiveSettingsTests(unittest.TestCase):
    """Slash /model and /reasoning must reach the running thread, not just the outer config."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        base = pathlib.Path(self.tmp.name)
        self.root = base / "project"
        self.home = base / "home"
        self.root.mkdir()
        self.home.mkdir()

    def _agent(self):
        from fish_harness import cli
        from fish_harness.agent import FishAgent
        from fish_harness.providers import OpenAICompatProvider

        args = types.SimpleNamespace(cwd=str(self.root), home=str(self.home), profile=None,
                                     provider="echo", model=None, permission_mode=None, agent=None)
        config, cwd, home = cli._resolve(args)
        provider = OpenAICompatProvider(base_url="http://127.0.0.1:9", api_key="k",
                                        model="m1", reasoning_effort="")
        agent = FishAgent.create(cwd=cwd, config=config, home=home, provider=provider)
        return cli, agent, config, home

    def test_model_command_updates_live_engine_config_and_variables(self):
        from fish_harness import commands

        cli, agent, config, home = self._agent()
        try:
            command, arg = commands.parse("/model m2", surface="cli")
            agent, _ = cli._run_repl_command(agent, command, arg, home, config)
            self.assertEqual(agent.thread.engine.config["model"], "m2")
            self.assertEqual(agent.thread.engine.variables["model"], "m2")
            self.assertEqual(config["model"], "m2")
        finally:
            agent.close()

    def test_reasoning_command_updates_live_provider_and_engine(self):
        from fish_harness import commands

        cli, agent, config, home = self._agent()
        try:
            command, arg = commands.parse("/reasoning low", surface="cli")
            agent, _ = cli._run_repl_command(agent, command, arg, home, config)
            self.assertEqual(agent.thread.engine.config["reasoning_effort"], "low")
            self.assertEqual(agent.thread.engine.provider.reasoning_effort, "low")
            command, arg = commands.parse("/reasoning default", surface="cli")
            agent, _ = cli._run_repl_command(agent, command, arg, home, config)
            self.assertEqual(agent.thread.engine.config["reasoning_effort"], "")
            self.assertEqual(agent.thread.engine.provider.reasoning_effort, "")
        finally:
            agent.close()


class DesktopSlashSourceTests(unittest.TestCase):
    def test_slash_module_and_chat_wiring(self):
        slash = (DESKTOP_SRC / "slash.ts").read_text(encoding="utf-8")
        chat = (DESKTOP_SRC / "Chat.tsx").read_text(encoding="utf-8")
        api = (DESKTOP_SRC / "api.ts").read_text(encoding="utf-8")
        self.assertIn("export function parseSlash", slash)
        self.assertIn("export function filterCommands", slash)
        self.assertIn("export function formatHelp", slash)
        self.assertIn("commands(surface", api)
        self.assertIn("parseSlash(", chat)
        self.assertIn("api.commands()", chat)
        self.assertIn("reasoning_levels", chat)
        for name in SHARED + ["/side"]:
            self.assertIn(f"'{name}'", chat, f"Chat.tsx missing handler for {name}")
        self.assertNotIn("'/quit'", chat)
        self.assertIn("slash-menu", chat)


if __name__ == "__main__":
    unittest.main()
