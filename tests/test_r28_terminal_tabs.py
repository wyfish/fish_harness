"""r28: multi-terminal tabs (independent persistent PTY sessions in the workspace terminal panel)."""
from __future__ import annotations

import pathlib
import sys
import tempfile
import time
import types
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
DESKTOP = ROOT / "desktop"


def _guarded(fn):
    def wrapper(self):
        try:
            fn(self)
        except AssertionError:
            raise
        except Exception as exc:
            self.fail(f"{type(exc).__name__}: {exc}")

    wrapper.__name__ = fn.__name__
    return wrapper


@unittest.skipIf(sys.platform == "win32", "PTY terminals require POSIX")
class MultiTerminalAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work),
                                             config={"provider": "echo", "model": "echo"})
        from fish_harness import desktop_api
        manager = getattr(desktop_api, "_TERMINALS", None)
        if manager is not None:
            self.addCleanup(manager.close_all)

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    def _poll_until(self, tid, cursor, marker, timeout=6.0):
        collected = ""
        deadline = time.time() + timeout
        while time.time() < deadline:
            code, snap = self.call("GET", f"/terminals/{tid}", query={"since": str(cursor)})
            self.assertEqual(code, 200, snap)
            collected += snap.get("output") or ""
            cursor = snap.get("cursor") or cursor
            if marker in collected:
                return collected, cursor, snap
            time.sleep(0.05)
        self.fail(f"marker {marker!r} not observed; collected={collected[:300]!r}")

    @_guarded
    def test_two_terminals_are_independent_and_can_be_closed_individually(self):
        code, a = self.call("POST", "/terminals", {"shell": "/bin/sh", "cols": 80, "rows": 20})
        self.assertEqual(code, 201, a)
        code, b = self.call("POST", "/terminals", {"shell": "/bin/sh", "cols": 100, "rows": 30})
        self.assertEqual(code, 201, b)
        a_id, b_id = a["id"], b["id"]
        self.assertNotEqual(a_id, b_id)

        code, listing = self.call("GET", "/terminals")
        self.assertEqual(code, 200)
        ids = {item["id"] for item in listing["terminals"]}
        self.assertEqual(ids, {a_id, b_id})
        self.assertTrue(all(item["alive"] for item in listing["terminals"]))

        # Independent inputs and incremental outputs.
        code, ok = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo R28_ALPHA\n"})
        self.assertEqual(code, 200)
        code, ok = self.call("POST", f"/terminals/{b_id}/input", {"text": "echo R28_BETA\n"})
        self.assertEqual(code, 200)
        out_a, cur_a, _ = self._poll_until(a_id, a.get("cursor") or 0, "R28_ALPHA")
        out_b, cur_b, _ = self._poll_until(b_id, b.get("cursor") or 0, "R28_BETA")
        self.assertIn("R28_ALPHA", out_a)
        self.assertNotIn("R28_BETA", out_a)
        self.assertIn("R28_BETA", out_b)
        self.assertNotIn("R28_ALPHA", out_b)

        # Resume incremental polling for each tab using its own cursor.
        code, ok = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo R28_SECOND\n"})
        self.assertEqual(code, 200)
        extra_a, cur_a, _ = self._poll_until(a_id, cur_a, "R28_SECOND")
        self.assertNotIn("R28_ALPHA", extra_a)
        code, snap_b = self.call("GET", f"/terminals/{b_id}", query={"since": str(cur_b)})
        self.assertEqual(code, 200)
        self.assertEqual(snap_b.get("output") or "", "")

        # Resize only affects the targeted terminal.
        code, resized = self.call("POST", f"/terminals/{b_id}/resize", {"cols": 132, "rows": 42})
        self.assertEqual(code, 200)
        self.assertTrue(resized["ok"])
        code, snap_a = self.call("GET", f"/terminals/{a_id}")
        code2, snap_b = self.call("GET", f"/terminals/{b_id}")
        self.assertEqual((code, code2), (200, 200))
        self.assertEqual((snap_a["cols"], snap_a["rows"]), (80, 20))
        self.assertEqual((snap_b["cols"], snap_b["rows"]), (132, 42))

        # Close one tab; the other keeps running.
        code, closed = self.call("DELETE", f"/terminals/{a_id}")
        self.assertEqual(code, 200)
        self.assertTrue(closed["ok"])
        code, listing = self.call("GET", "/terminals")
        self.assertEqual([item["id"] for item in listing["terminals"]], [b_id])
        self.assertTrue(listing["terminals"][0]["alive"])
        code, error = self.call("POST", f"/terminals/{a_id}/input", {"text": "echo late\n"})
        self.assertEqual(code, 404)
        code, ok = self.call("POST", f"/terminals/{b_id}/input", {"text": "echo R28_BETA_TWO\n"})
        self.assertEqual(code, 200)
        out_b2, _, _ = self._poll_until(b_id, cur_b, "R28_BETA_TWO")
        self.assertIn("R28_BETA_TWO", out_b2)

        code, closed = self.call("POST", f"/terminals/{b_id}/close", {})
        self.assertEqual(code, 200)
        code, listing = self.call("GET", "/terminals")
        self.assertEqual(listing["terminals"], [])


class MultiTerminalSourceTests(unittest.TestCase):
    def setUp(self):
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.panel = (DESKTOP / "WorkspacePanelViews.swift").read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
