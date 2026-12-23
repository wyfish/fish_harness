import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.permissions import ApprovalGate, Guardian, PermissionEngine, Verdict
from fish_harness.sandbox import SandboxPolicy, build_sandbox_command, seatbelt_profile


class PermissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)

    def engine(self, mode="workspace-write", rules=None, approval_policy="on-request"):
        return PermissionEngine(mode=mode, root=self.root, rules=rules or [], approval_policy=approval_policy)

    def test_read_only_denies_writes_and_shell(self):
        eng = self.engine("read-only")
        self.assertEqual(eng.decide("read_file", {"path": "a.txt"}).action, "allow")
        self.assertEqual(eng.decide("write_file", {"path": "a.txt"}, mutating=True).action, "deny")
        self.assertEqual(eng.decide("shell", {"command": "ls"}).action, "deny")

    def test_workspace_write_allows_inside_and_blocks_escape(self):
        eng = self.engine("workspace-write")
        self.assertEqual(eng.decide("write_file", {"path": "sub/a.txt"}, mutating=True).action, "allow")
        self.assertEqual(eng.decide("write_file", {"path": "../outside.txt"}, mutating=True).action, "deny")
        self.assertEqual(eng.decide("read_file", {"path": "a.txt"}).action, "allow")

    def test_dangerous_shell_commands_ask(self):
        eng = self.engine("workspace-write")
        self.assertEqual(eng.decide("shell", {"command": "ls -la"}).action, "allow")
        self.assertEqual(eng.decide("shell", {"command": "rm -rf build"}).action, "ask")
        self.assertEqual(eng.decide("shell", {"command": "sudo rm file"}).action, "ask")
        self.assertEqual(eng.decide("shell", {"command": "git push origin main"}).action, "ask")
        self.assertEqual(eng.decide("shell", {"command": "curl https://x.test"}).action, "ask")

    def test_rule_precedence_deny_over_ask_over_allow(self):
        rules = [
            {"action": "allow", "tool": "shell", "pattern": "git *"},
            {"action": "ask", "tool": "shell", "pattern": "git push*"},
            {"action": "deny", "tool": "shell", "pattern": "git push --force*"},
        ]
        eng = self.engine(rules=rules)
        self.assertEqual(eng.decide("shell", {"command": "git status"}).action, "allow")
        self.assertEqual(eng.decide("shell", {"command": "git push origin"}).action, "ask")
        self.assertEqual(eng.decide("shell", {"command": "git push --force origin"}).action, "deny")

    def test_sensitive_paths_are_denied(self):
        eng = self.engine("danger-full-access")
        self.assertEqual(eng.decide("write_file", {"path": str(pathlib.Path.home() / ".ssh" / "authorized_keys")},
                                    mutating=True).action, "deny")
        self.assertEqual(eng.decide("read_file", {"path": str(pathlib.Path.home() / ".ssh" / "id_rsa")}).action, "deny")

    def test_danger_full_access_allows_normal(self):
        eng = self.engine("danger-full-access")
        self.assertEqual(eng.decide("shell", {"command": "rm -rf build"}).action, "allow")

    def test_guardian_flags_risky_and_fails_closed(self):
        guardian = Guardian()
        self.assertEqual(guardian.review("shell", {"command": "rm -rf /"}).action, "deny")
        self.assertEqual(guardian.review("shell", {"command": "ls"}).action, "allow")
        self.assertEqual(guardian.review("unknown_tool", {}).action, "deny")

    def test_auto_policy_uses_guardian_for_ask(self):
        eng = self.engine(approval_policy="auto")
        self.assertEqual(eng.decide("shell", {"command": "rm -rf build"}).action, "deny")

    def test_approval_gate_allows_when_approved(self):
        gate = ApprovalGate(handler=lambda request: True)
        verdict = gate.check("shell", {"command": "rm -rf build"}, Verdict("ask", "dangerous", "default"))
        self.assertTrue(verdict.allowed)
        gate2 = ApprovalGate(handler=None)
        verdict2 = gate2.check("shell", {"command": "rm -rf build"}, Verdict("ask", "dangerous", "default"))
        self.assertFalse(verdict2.allowed)


class SandboxTests(unittest.TestCase):
    def test_seatbelt_profile_contains_deny_default_and_workspace_write(self):
        policy = SandboxPolicy(writable=["/tmp/ws"], readable=["/usr", "/tmp/ws"], allow_network=False)
        profile = seatbelt_profile(policy)
        self.assertIn("(deny default)", profile)
        self.assertIn("(allow process-exec*)", profile)
        self.assertIn("(subpath \"/tmp/ws\")", profile)
        self.assertNotIn("network*", profile)

    def test_network_only_when_allowed(self):
        policy = SandboxPolicy(writable=["/tmp/ws"], readable=["/usr"], allow_network=True)
        self.assertIn("(allow network*)", seatbelt_profile(policy))
        policy_off = SandboxPolicy(writable=["/tmp/ws"], readable=["/usr"], allow_network=False)
        self.assertNotIn("(allow network*)", seatbelt_profile(policy_off))

    def test_build_sandbox_command_reports_enforcement(self):
        from fish_harness.sandbox import sandbox_available
        policy = SandboxPolicy(writable=["/tmp/ws"], readable=["/usr"], allow_network=False)
        argv, enforced = build_sandbox_command(["echo", "hi"], policy, "/tmp/ws")
        self.assertTrue(argv)
        if sys.platform == "darwin":
            self.assertEqual(enforced, "/usr/bin/sandbox-exec" in argv[0])
        else:
            # Linux uses bubblewrap when installed; other platforms degrade.
            self.assertEqual(enforced, bool(sandbox_available()))


if __name__ == "__main__":
    unittest.main()
