import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.hooks import HookResult, HookRunner


class HookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def test_command_hook_blocks_with_decision_json(self):
        script = self.root / "gate.py"
        script.write_text(
            "import json,sys\n"
            "payload=json.loads(sys.stdin.read())\n"
            "cmd=payload.get('args',{}).get('command','')\n"
            "if 'rm' in cmd:\n"
            "    print(json.dumps({'decision':'block','reason':'rm blocked by hook'}))\n"
            "else:\n"
            "    print(json.dumps({'decision':'continue'}))\n")
        runner = HookRunner({"hooks": [{"event": "pre_tool_use", "command": f"{sys.executable} {script}"}]},
                            cwd=self.root)
        blocked = runner.run("pre_tool_use", {"tool": "shell", "args": {"command": "rm -rf x"}})
        self.assertTrue(blocked.blocked)
        self.assertIn("rm blocked", blocked.reason)
        allowed = runner.run("pre_tool_use", {"tool": "shell", "args": {"command": "ls"}})
        self.assertFalse(allowed.blocked)

    def test_exit_code_two_blocks(self):
        script = self.root / "exit2.py"
        script.write_text("import sys\nsys.stderr.write('nope from exit2')\nsys.exit(2)\n")
        runner = HookRunner({"hooks": [{"event": "stop", "command": f"{sys.executable} {script}"}]},
                            cwd=self.root)
        result = runner.run("stop", {"text": "done"})
        self.assertTrue(result.blocked)
        self.assertIn("nope from exit2", result.reason)

    def test_hook_context_is_collected(self):
        script = self.root / "ctx.py"
        script.write_text("import json\nprint(json.dumps({'decision':'continue','context':'EXTRA-CTX'}))\n")
        runner = HookRunner({"hooks": [{"event": "session_start", "command": f"{sys.executable} {script}"}]},
                            cwd=self.root)
        result = runner.run("session_start", {})
        self.assertIn("EXTRA-CTX", result.context)

    def test_hooks_load_from_project_file(self):
        script = self.root / "h.py"
        script.write_text("import json\nprint(json.dumps({'decision':'block','reason':'project hook'}))\n")
        cfg_dir = self.root / ".fish_harness"
        cfg_dir.mkdir()
        (cfg_dir / "hooks.json").write_text(json.dumps(
            {"hooks": [{"event": "user_prompt_submit", "command": f"{sys.executable} {script}"}]}))
        runner = HookRunner({}, cwd=self.root, project_root=self.root)
        result = runner.run("user_prompt_submit", {"text": "hi"})
        self.assertTrue(result.blocked)
        self.assertIn("project hook", result.reason)

    def test_inprocess_handler_and_dispose(self):
        runner = HookRunner({}, cwd=self.root)
        handle = runner.on("pre_tool_use", lambda payload: HookResult(blocked=True, reason="local deny"))
        result = runner.run("pre_tool_use", {"tool": "shell", "args": {}})
        self.assertTrue(result.blocked)
        handle.dispose()
        self.assertFalse(runner.run("pre_tool_use", {"tool": "shell", "args": {}}).blocked)

    def test_hook_errors_do_not_crash_runner(self):
        runner = HookRunner({"hooks": [{"event": "stop", "command": "exit 1"}]}, cwd=self.root)
        result = runner.run("stop", {})
        self.assertFalse(result.blocked)
        self.assertIn("error", result.reason.lower())


if __name__ == "__main__":
    unittest.main()
