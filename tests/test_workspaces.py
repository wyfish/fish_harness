"""T9: workspaces / partitions (sqlite) tests."""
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
    from fish_harness import workspaces  # type: ignore
except Exception:  # pragma: no cover - RED phase
    workspaces = None


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.base = pathlib.Path(self._tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        self.area = self.base / "area"
        self.area.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def test_create_list_get_and_resolve_longest_prefix(self):
        self.assertIsNotNone(workspaces, "workspaces module missing")
        store = workspaces.WorkspaceStore(self.home)
        p1 = self.area / "alpha"
        p2 = self.area / "alpha" / "sub"
        p1.mkdir(); p2.mkdir()
        ws = store.create("Alpha Project", str(p1), description="d", color="#fff")
        self.assertEqual(ws["slug"], "alpha-project")
        self.assertEqual(store.resolve_path(str(p1 / "x.txt"))["id"], ws["id"])
        store.add_folder(ws["id"], str(self.area))
        self.assertEqual(store.resolve_path(str(self.area / "other.txt"))["id"], ws["id"])
        nested = store.create("Nested", str(p2))
        self.assertEqual(store.resolve_path(str(p2 / "deep" / "f.py"))["id"], nested["id"])
        self.assertEqual(store.resolve_path(str(self.area / "alpha" / "z"))["id"], ws["id"])
        self.assertIsNone(store.resolve_path("/nonexistent/path/elsewhere"))

    def test_partitions_active_archive_delete(self):
        self.assertIsNotNone(workspaces, "workspaces module missing")
        store = workspaces.WorkspaceStore(self.home)
        a = self.area / "one"; b = self.area / "two"
        a.mkdir(); b.mkdir()
        ws = store.create("one", str(a))
        store.add_folder(ws["id"], str(b))
        parts = store.partitions(ws["id"])
        self.assertEqual({p["role"] for p in parts}, {"primary", "folder"})
        self.assertEqual(len(parts), 2)
        store.set_active(ws["id"])
        self.assertEqual(store.get_active()["id"], ws["id"])
        store.archive(ws["id"], True)
        self.assertIsNone(store.get_active())
        self.assertIsNone(store.resolve_path(str(a / "f")))
        self.assertEqual(store.list(), [])
        self.assertEqual(len(store.list(include_archived=True)), 1)
        self.assertTrue(store.delete(ws["id"]))
        self.assertEqual(store.list(include_archived=True), [])
        with self.assertRaises(KeyError):
            store.require("ghost")

    def test_cli_workspace_commands(self):
        self.assertIsNotNone(workspaces, "workspaces module missing")
        from fish_harness import cli
        a = self.area / "cli-ws"; a.mkdir()
        b = self.area / "cli-extra"; b.mkdir()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["workspace", "add", "cli-ws", "--path", str(a),
                                       "--home", str(self.home)]), 0)
        ws_id = out.getvalue().strip().splitlines()[-1].strip()
        self.assertEqual(cli.main(["workspace", "use", "cli-ws", "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["workspace", "list", "--json", "--home", str(self.home)]), 0)
        rows = json.loads(out.getvalue())
        self.assertEqual(rows[0]["slug"], "cli-ws")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["workspace", "current", "--json", "--home", str(self.home)]), 0)
        self.assertEqual(json.loads(out.getvalue())["id"], ws_id)
        self.assertEqual(cli.main(["workspace", "folder-add", "cli-ws", str(b),
                                   "--home", str(self.home)]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["workspace", "show", "cli-ws", "--json",
                                       "--home", str(self.home)]), 0)
        shown = json.loads(out.getvalue())
        self.assertEqual(len(shown["folders"]), 1)
        self.assertEqual(cli.main(["workspace", "remove", "cli-ws", "--home", str(self.home)]), 0)


if __name__ == "__main__":
    unittest.main()
