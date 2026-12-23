import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.patch import PatchError, apply_patch


class PatchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        (self.root / "app.py").write_text("def greet():\n    return 'hi'\n\ndef other():\n    pass\n")

    def test_add_file(self):
        result = apply_patch(self.root, """*** Begin Patch
*** Add File: docs/new.txt
+hello
+world
*** End Patch
""")
        self.assertEqual(result.get("added"), ["docs/new.txt"])
        self.assertEqual((self.root / "docs/new.txt").read_text(), "hello\nworld\n")

    def test_update_with_anchor_and_context(self):
        result = apply_patch(self.root, """*** Begin Patch
*** Update File: app.py
@@ def other():
-    pass
+    return 42
*** End Patch
""")
        self.assertEqual(result.get("updated"), ["app.py"])
        self.assertIn("return 42", (self.root / "app.py").read_text())
        self.assertIn("return 'hi'", (self.root / "app.py").read_text())

    def test_update_tolerates_trailing_whitespace_drift(self):
        (self.root / "ws.txt").write_text("alpha   \nbeta\n")
        apply_patch(self.root, """*** Begin Patch
*** Update File: ws.txt
 alpha
-beta
+gamma
*** End Patch
""")
        self.assertEqual((self.root / "ws.txt").read_text().strip().splitlines(), ["alpha", "gamma"])

    def test_ambiguous_match_raises(self):
        (self.root / "dup.txt").write_text("x = 1\nx = 1\n")
        with self.assertRaises(PatchError):
            apply_patch(self.root, """*** Begin Patch
*** Update File: dup.txt
-x = 1
+x = 2
*** End Patch
""")

    def test_missing_context_raises(self):
        with self.assertRaises(PatchError):
            apply_patch(self.root, """*** Begin Patch
*** Update File: app.py
-nope
+yes
*** End Patch
""")

    def test_path_escape_is_rejected(self):
        with self.assertRaises(PatchError):
            apply_patch(self.root, """*** Begin Patch
*** Add File: ../escape.txt
+oops
*** End Patch
""")

    def test_delete_file(self):
        result = apply_patch(self.root, """*** Begin Patch
*** Delete File: app.py
*** End Patch
""")
        self.assertEqual(result.get("deleted"), ["app.py"])
        self.assertFalse((self.root / "app.py").exists())

    def test_missing_envelope_raises(self):
        with self.assertRaises(PatchError):
            apply_patch(self.root, "not a patch")


if __name__ == "__main__":
    unittest.main()
