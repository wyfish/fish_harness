#!/usr/bin/env python3
"""Real git-clone installation/upgrade regressions; never touches live runtime."""
import ast
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

PACK = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.environ.get("HERMES_AGENT_DIR", str(Path.home() / ".hermes/hermes-agent"))).resolve()
MANIFEST = json.loads((PACK / "patches/l15-patch-manifest.json").read_text())
BASELINE = MANIFEST["baseline_commit"]
CURRENT_BASELINE = MANIFEST["current_baseline_commit"]
SCRATCH = Path(os.environ.get("L15_TEST_SCRATCH", str(Path.home() / ".hermes/cache/scratch"))).resolve()
RESULTS = []


def run(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True)


def write_sensitive_stat(stat):
    # Reads may update access time; preserve identity and write-sensitive metadata.
    return (stat.st_dev, stat.st_ino, stat.st_mode, stat.st_uid, stat.st_gid,
            stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


class WriteSensitiveStat(unittest.TestCase):
    def fixture(self, **changes):
        fields = dict(st_dev=1, st_ino=2, st_mode=0o100644, st_uid=3,
                      st_gid=4, st_size=5, st_mtime_ns=6, st_ctime_ns=7,
                      st_atime=8, st_atime_ns=9)
        fields.update(changes)
        return SimpleNamespace(**fields)

    def test_atime_only_change_is_not_a_write(self):
        before = self.fixture()
        after = self.fixture(st_atime=10, st_atime_ns=11)
        self.assertNotEqual(before, after)
        self.assertEqual(write_sensitive_stat(before), write_sensitive_stat(after))

    def test_each_write_sensitive_field_is_preserved(self):
        before = self.fixture()
        for field in ("st_dev", "st_ino", "st_mode", "st_uid", "st_gid",
                      "st_size", "st_mtime_ns", "st_ctime_ns"):
            with self.subTest(field=field):
                after = self.fixture(**{field: getattr(before, field) + 1})
                self.assertNotEqual(write_sensitive_stat(before), write_sensitive_stat(after))


class PatchUpgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="l15-upgrade-", dir=SCRATCH)
        self.repo = Path(self.tmp.name) / "runtime"
        # Only a local Git object database supplies fixtures; no fetch/network.
        self.assertTrue(RUNTIME.is_dir(), "local runtime Git repository required")
        result = run("git", "clone", "-q", "--local", "--shared", "--no-checkout", str(RUNTIME), str(self.repo))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.addCleanup(self.tmp.cleanup)
        result = run("git", "checkout", "-q", BASELINE, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.target = self.repo / "model_tools.py"
        self.baseline = self.target.read_bytes()
        self.assert_state(self.baseline, "clean")
        for name, expected in MANIFEST["patches"].items():
            self.assertEqual(hashlib.sha256((PACK / "patches" / name).read_bytes()).hexdigest(), expected)
        result = run("git", "apply", str(PACK / "patches/hermes-l15-guard.patch"), cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.previous_current = self.target.read_bytes()
        self.assert_state(self.previous_current, "previous_current")
        self.current_clean = subprocess.check_output(
            ("git", "-C", str(self.repo), "show", f"{CURRENT_BASELINE}:model_tools.py")
        )
        self.assert_state(self.current_clean, "current_clean")
        # Reconstruct the approved postimage from the pinned commit and shipped
        # patch. Live worktree bytes are tested only as untrusted drift below.
        self.current_fixture = Path(self.tmp.name) / "current-fixture"
        self.current_fixture.mkdir()
        fixture_target = self.current_fixture / "model_tools.py"
        fixture_target.write_bytes(self.current_clean)
        result = run("git", "apply", str(PACK / "patches/hermes-l15-current-guard.patch"), cwd=self.current_fixture)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.current = fixture_target.read_bytes()
        self.assert_state(self.current, "current")
        self.old_bytes = self.old()
        self.assert_state(self.old_bytes, "old")
        self.target.write_bytes(self.baseline)

    def assert_state(self, data, state):
        self.assertEqual(hashlib.sha256(data).hexdigest(), MANIFEST["states"][state])

    def tearDown(self):
        self.tmp.cleanup()

    def old(self):
        # Reconstruct the exact supported legacy preimage in the real clone;
        # no machine-local backup dependency in the shipped regression test.
        self.target.write_bytes(self.previous_current)
        result = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-schema2-upgrade.patch"), cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        return self.target.read_bytes()

    def apply(self, scenario):
        before = self.target.read_bytes()
        result = run("bash", str(PACK / "patches/apply-l15-patches.sh"), str(self.repo))
        after = self.target.read_bytes()
        RESULTS.append({"scenario": scenario, "exit": result.returncode,
                        "stdout": result.stdout, "stderr": result.stderr,
                        "before_sha256": hashlib.sha256(before).hexdigest(),
                        "after_sha256": hashlib.sha256(after).hexdigest(),
                        "equals_approved_current": after == self.current})
        return result, before, after

    def assert_schema2(self):
        tree = ast.parse(self.target.read_text())
        names = {"_lane_event_signable_payload", "_lane_event_signature_valid", "_check_lane_event_token"}
        namespace = {}
        code = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names], type_ignores=[])
        exec(compile(code, str(self.target), "exec"), namespace)
        legacy = self.repo / "legacy.json"
        legacy.write_text('{"version":"1.1"}')
        result = namespace["_check_lane_event_token"](legacy, self.repo, b"secret")
        self.assertEqual(result["blocked_by"], "lane_event_legacy")
        self.assertFalse(namespace["_lane_event_signature_valid"]({"version": "1.1"}, b"secret"))

    def test_clean(self):
        result, before, after = self.apply("clean")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, self.current)
        self.assert_schema2()
        reverse_live = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-live-upgrade.patch"), cwd=self.repo)
        self.assertEqual(reverse_live.returncode, 0, reverse_live.stderr)
        self.assertEqual(self.target.read_bytes(), self.previous_current)
        reverse_guard = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-guard.patch"), cwd=self.repo)
        self.assertEqual(reverse_guard.returncode, 0, reverse_guard.stderr)
        self.assertEqual(self.target.read_bytes(), self.baseline)

    def test_old_guard_upgrades_and_is_reversible(self):
        old = self.old()
        self.assertNotEqual(old, self.current)
        manifest = json.loads((PACK / "patches/l15-patch-manifest.json").read_text())
        self.assertEqual(hashlib.sha256(old).hexdigest(), manifest["states"]["old"])
        # Preservation: upgrading changes only the three token functions;
        # every other byte (including user's root/profile enforcement) is equal.
        names = set(manifest["schema2_functions"])
        def without_token_functions(data):
            lines = data.decode().splitlines(keepends=True)
            nodes = [n for n in ast.parse(data.decode()).body if isinstance(n, ast.FunctionDef) and n.name in names]
            for node in sorted(nodes, key=lambda n: n.lineno, reverse=True):
                del lines[node.lineno - 1:node.end_lineno]
            return "".join(lines)
        self.assertEqual(without_token_functions(old), without_token_functions(self.previous_current))
        result, before, after = self.apply("old")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, self.current)
        self.assert_schema2()
        reverse_live = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-live-upgrade.patch"), cwd=self.repo)
        self.assertEqual(reverse_live.returncode, 0, reverse_live.stderr)
        self.assertEqual(self.target.read_bytes(), self.previous_current)
        reverse_schema = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-schema2-upgrade.patch"), cwd=self.repo)
        self.assertEqual(reverse_schema.returncode, 0, reverse_schema.stderr)
        self.assertEqual(self.target.read_bytes(), old)

    def test_current_is_byte_idempotent(self):
        self.target.write_bytes(self.current)
        result, before, after = self.apply("current")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, before)
        self.assert_schema2()

    def test_current_upstream_baseline_installs_and_is_reversible(self):
        result = run("git", "checkout", "-q", CURRENT_BASELINE, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_state(self.target.read_bytes(), "current_clean")
        result, before, after = self.apply("current-upstream-baseline")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("state=current_clean", result.stdout)
        self.assertEqual(before, self.current_clean)
        self.assertEqual(after, self.current)
        reverse = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-current-guard.patch"), cwd=self.repo)
        self.assertEqual(reverse.returncode, 0, reverse.stderr)
        self.assertEqual(self.target.read_bytes(), self.current_clean)

    def test_clean_upstream_drift_is_refused_since_guard_moved_to_plugin(self):
        """Upstream split model_tools.py (c81362cc59), so the historical patch chain can no
        longer install onto origin/main: the file is a 20-line compatibility shim now. The
        guard ships as the l15-workflow-guard plugin, and the installer's only correct
        behaviour on current upstream is a fail-closed refusal that writes nothing.
        See patches/README.md (status: superseded)."""
        result = run("git", "checkout", "-q", "--detach", "refs/remotes/origin/main", cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        upstream = self.target.read_bytes()
        self.assertNotEqual(hashlib.sha256(upstream).hexdigest(), MANIFEST["states"]["current_clean"])
        result, before, after = self.apply("clean-upstream-drift-refused")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("patch does not apply", result.stdout + result.stderr)
        self.assertEqual(before, upstream)
        self.assertEqual(after, before)

    def test_clean_upstream_with_local_model_tools_edit_still_fails_closed(self):
        result = run("git", "checkout", "-q", "--detach", "refs/remotes/origin/main", cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.target.write_bytes(self.target.read_bytes() + b"\n# local edit must be preserved\n")
        before = self.target.read_bytes()
        result, _, after = self.apply("upstream-local-edit")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("unknown model_tools.py preimage", result.stderr)
        self.assertEqual(after, before)

    def test_approved_postimage_upgrades_exact_previous_postimage(self):
        self.target.write_bytes(self.previous_current)
        result, before, after = self.apply("approved-postimage")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, self.current)
        self.assertNotEqual(before, after)
        reverse = run("git", "apply", "--reverse", str(PACK / "patches/hermes-l15-live-upgrade.patch"), cwd=self.repo)
        self.assertEqual(reverse.returncode, 0, reverse.stderr)
        self.assertEqual(self.target.read_bytes(), self.previous_current)

    def test_live_drift_failclosed_without_writes(self):
        # Live bytes are solely an untrusted input, never the expected output.
        live_target = RUNTIME / "model_tools.py"
        live = live_target.read_bytes()
        live_stat = live_target.stat()
        if hashlib.sha256(live).hexdigest() in MANIFEST["states"].values():
            self.skipTest("live runtime has an approved state; no live drift to probe")
        self.target.write_bytes(live)
        before_stat = self.target.stat()
        before_paths = {p.relative_to(self.repo) for p in self.repo.rglob("*")}
        result, before, after = self.apply("live-drift")
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("unknown model_tools.py preimage", result.stderr)
        self.assertEqual(after, before)
        self.assertEqual(write_sensitive_stat(self.target.stat()), write_sensitive_stat(before_stat))
        self.assertEqual({p.relative_to(self.repo) for p in self.repo.rglob("*")}, before_paths)
        self.assertEqual(live_target.read_bytes(), live)
        self.assertEqual(write_sensitive_stat(live_target.stat()), write_sensitive_stat(live_stat))

    def test_unknown_custom_failclosed_without_writes(self):
        for state in ("clean", "old", "previous_current", "current_clean", "current"):
            self.target.write_bytes(self.baseline)
            if state == "old":
                self.old()
            elif state == "previous_current":
                self.target.write_bytes(self.previous_current)
            elif state == "current_clean":
                self.target.write_bytes(self.current_clean)
            elif state == "current":
                self.target.write_bytes(self.current)
            self.target.write_bytes(self.target.read_bytes() + b"\n# unknown local custom edit; must not be consumed\n")
            result, before, after = self.apply("unknown-" + state)
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(after, before)
            self.assertFalse((self.repo / "model_tools.py.rej").exists())


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(PatchUpgrade)
    suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(WriteSensitiveStat))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if os.environ.get("L15_UPGRADE_RESULTS"):
        Path(os.environ["L15_UPGRADE_RESULTS"]).write_text(json.dumps({"passed": result.wasSuccessful(), "tests": result.testsRun, "results": RESULTS}, indent=2))
    raise SystemExit(not result.wasSuccessful())
