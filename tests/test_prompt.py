import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.prompt import (PromptBuilder, PromptError, default_sections,
                                 project_instructions, resolve_variables)


class PromptTests(unittest.TestCase):
    def test_variable_substitution_and_unknown_failure(self):
        self.assertEqual(resolve_variables("cwd={{cwd}} model={{model}}", {"cwd": "/x", "model": "m"}),
                         "cwd=/x model=m")
        with self.assertRaises(PromptError):
            resolve_variables("{{missing}}", {})

    def test_sections_render_in_priority_order(self):
        builder = PromptBuilder()
        builder.add("late", "L", priority=90)
        builder.add("early", "E", priority=10)
        rendered = builder.render({})
        self.assertTrue(rendered.find("E") >= 0)
        self.assertLess(rendered.find("E"), rendered.find("L"))

    def test_section_variables_resolved_at_render(self):
        builder = PromptBuilder()
        builder.add("env", "cwd={{cwd}}", priority=10)
        self.assertIn("cwd=/tmp/p", builder.render({"cwd": "/tmp/p"}))

    def test_default_sections_include_environment_memory_and_skills(self):
        sections = default_sections(cwd="/tmp/proj", model="mock-x",
                                    memory_snapshot="MEMORY-SNAP", skills_index="SKILL-IDX",
                                    project_instructions="PROJECT-RULES")
        text = "\n".join(s.content for s in sections)
        self.assertIn("/tmp/proj", text)
        self.assertIn("mock-x", text)
        self.assertIn("MEMORY-SNAP", text)
        self.assertIn("SKILL-IDX", text)
        self.assertIn("PROJECT-RULES", text)

    def test_project_instructions_layered(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = pathlib.Path(tmp)
            self.assertEqual(project_instructions(root), "")
            (root / "AGENTS.md").write_text("agents rules")
            self.assertIn("agents rules", project_instructions(root))
            (root / "FISH.md").write_text("fish rules")
            text = project_instructions(root)
            self.assertIn("fish rules", text)
            self.assertIn("agents rules", text)


if __name__ == "__main__":
    unittest.main()
