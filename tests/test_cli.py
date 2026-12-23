import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def run_cli(args, cwd, home):
    env = dict(os.environ, PYTHONPATH=str(SRC), FISH_HARNESS_HOME=str(home))
    return subprocess.run([sys.executable, "-m", "fish_harness.cli", *args],
                          cwd=cwd, env=env, capture_output=True, text=True, timeout=60)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.root = self.base / "project"
        self.home = self.base / "home"
        self.root.mkdir()
        self.home.mkdir()
        (self.root / "hello.txt").write_text("hello\n")

    def test_run_with_echo_provider(self):
        result = run_cli(["run", "ping", "--provider", "echo", "--cwd", str(self.root)], self.root, self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("echo: ping", result.stdout)

    def test_exec_jsonl_events(self):
        result = run_cli(["exec", "ping", "--provider", "echo", "--cwd", str(self.root)], self.root, self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        events = [json.loads(line) for line in result.stdout.splitlines() if line.strip().startswith("{")]
        types = [e.get("type") for e in events]
        self.assertIn("assistant_message", types)
        self.assertIn("turn_completed", types)

    def test_doctor_reports_environment(self):
        result = run_cli(["doctor"], self.root, self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("fish_harness", result.stdout)
        self.assertIn("permission_mode", result.stdout)

    def test_sessions_list_after_run(self):
        run_cli(["run", "one", "--provider", "echo", "--cwd", str(self.root)], self.root, self.home)
        result = run_cli(["sessions", "list"], self.root, self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip())

    def test_skills_list(self):
        skill_dir = self.home / "skills" / "demo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("---\nname: demo\ndescription: Demo skill\n---\nBODY\n")
        result = run_cli(["skills", "list"], self.root, self.home)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("demo", result.stdout)
        self.assertNotIn("BODY", result.stdout)


if __name__ == "__main__":
    unittest.main()
