import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fish_harness.providers import EchoProvider, MockProvider
from fish_harness.skills import SkillLibrary
from fish_harness.types import ToolCall

def _load(module, *names):
    """Import a fish_harness module lazily so missing features fail as assertions."""
    import importlib
    try:
        mod = importlib.import_module(f"fish_harness.{module}")
    except ImportError as exc:
        raise AssertionError(f"fish_harness.{module} missing: {exc}")
    values = tuple(getattr(mod, name, None) for name in names)
    return values[0] if len(names) == 1 else values


def _now(offset_days=0):
    return datetime.now(timezone.utc) - timedelta(days=offset_days)


class SkillStandardsTests(unittest.TestCase):
    def test_validate_skill_standards(self):
        validate_skill = _load("learning", "validate_skill")

        self.assertEqual(validate_skill("release-checklist", "Run the release checklist.", "Steps\n1. test"), [])
        problems = validate_skill("Bad Name", "Comprehensive powerful tool without period", "")
        joined = " ".join(problems).lower()
        self.assertIn("name", joined)
        self.assertIn("60", joined)
        self.assertIn("period", joined)
        self.assertIn("marketing", joined)
        self.assertIn("body", joined)
        too_long = "A" * 61 + "."
        self.assertTrue(any("60" in p for p in validate_skill("ok-name", too_long, "body")))
        multi = validate_skill("ok-name", "First line.\nSecond line.", "body")
        self.assertTrue(any("single" in p.lower() for p in multi))

    def test_learn_prompt_follows_authoring_standards(self):
        build_learn_prompt = _load("learning", "build_learn_prompt")

        prompt = build_learn_prompt("deploy fish_harness desktop", sources=["docs/DESIGN.md", "scripts/build.sh"],
                                    existing_skills=["release-checklist"])
        self.assertIn("deploy fish_harness desktop", prompt)
        self.assertIn("docs/DESIGN.md", prompt)
        self.assertIn("skill_manage", prompt)
        self.assertIn("60", prompt)
        self.assertIn("release-checklist", prompt)
        self.assertIn("references/", prompt)


class SkillLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()

    def test_ledger_records_usage_save_and_persists(self):
        SkillLedger = _load("learning", "SkillLedger")

        ledger = SkillLedger(self.home)
        ledger.record_save("demo-skill", "Demo skill description.", created_by="agent",
                           session_id="s-1", related_skills=["other"], now=_now(1))
        entry = ledger.get("demo-skill")
        self.assertEqual(entry["created_by"], "agent")
        self.assertEqual(entry["source_session"], "s-1")
        self.assertEqual(entry["related_skills"], ["other"])
        self.assertEqual(entry["state"], "active")
        self.assertFalse(entry["pinned"])

        ledger.record_use("demo-skill", session_id="s-2", now=_now(0))
        ledger.record_use("demo-skill", session_id="s-3", now=_now(0))
        entry = ledger.get("demo-skill")
        self.assertEqual(entry["views"], 2)
        self.assertTrue(ledger.pin("demo-skill", True)["pinned"])
        self.assertTrue((self.home / "skills" / ".usage.json").is_file())

        reloaded = SkillLedger(self.home)
        self.assertEqual(reloaded.get("demo-skill")["views"], 2)
        self.assertTrue(reloaded.get("demo-skill")["pinned"])
        self.assertIn("demo-skill", reloaded.all())


class CuratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.library = SkillLibrary([self.home / "skills"])
        for name, desc in (("old-skill", "Stale helper workflow."),
                           ("ancient-skill", "Very old archived workflow."),
                           ("fresh-skill", "Fresh active workflow."),
                           ("pinned-skill", "Pinned important workflow.")):
            self.library.save(name, desc, "body of " + name)

    def _ledger(self):
        SkillLedger = _load("learning", "SkillLedger")
        return SkillLedger(self.home)

    def test_curator_lifecycle_moves_archives_and_never_deletes(self):
        SkillCurator = _load("learning", "SkillCurator")

        ledger = self._ledger()
        ledger.record_save("old-skill", "Stale helper workflow.", created_by="agent",
                           now=_now(20), last_used=_now(20))
        ledger.record_save("ancient-skill", "Very old archived workflow.", created_by="learn",
                           now=_now(45), last_used=_now(45))
        ledger.record_save("fresh-skill", "Fresh active workflow.", created_by="agent", now=_now(1),
                           last_used=_now(1))
        ledger.record_save("pinned-skill", "Pinned important workflow.", created_by="agent",
                           now=_now(60), last_used=_now(60))
        ledger.pin("pinned-skill", True)

        curator = SkillCurator(self.home, self.library, ledger, stale_after_days=14,
                               archive_after_days=30, interval_hours=24, min_idle_hours=0)
        result = curator.apply_transitions(now=datetime.now(timezone.utc))
        self.assertIn("old-skill", result["stale"])
        self.assertIn("ancient-skill", result["archived"])
        self.assertNotIn("fresh-skill", result["stale"])
        self.assertEqual(ledger.get("old-skill")["state"], "stale")
        self.assertEqual(ledger.get("ancient-skill")["state"], "archived")
        self.assertEqual(ledger.get("pinned-skill")["state"], "active")
        self.assertNotIn("ancient-skill", [s["name"] for s in self.library.list()])
        archive = self.home / "skills" / ".archive" / "ancient-skill" / "SKILL.md"
        self.assertTrue(archive.is_file(), "archived skill must be recoverable, never deleted")
        self.assertTrue(ledger.get("ancient-skill").get("archive_path"))

        # maybe_run persists scheduler state and is not due again right away
        first = curator.maybe_run(now=datetime.now(timezone.utc))
        self.assertTrue(first["ran"])
        second = curator.maybe_run(now=datetime.now(timezone.utc))
        self.assertFalse(second["ran"])
        later = curator.maybe_run(now=datetime.now(timezone.utc) + timedelta(hours=48))
        self.assertTrue(later["ran"])

    def test_curator_duplicate_proposals(self):
        SkillCurator = _load("learning", "SkillCurator")

        self.library.save("release-a", "Run the release checklist for desktop builds.", "a")
        self.library.save("release-b", "Run the release checklist for desktop release.", "b")
        ledger = self._ledger()
        for name in ("release-a", "release-b"):
            entry = ledger.record_save(name, self.library.get(name).description,
                                       created_by="agent", now=_now(1), last_used=_now(1))
        ledger.record_save("release-a", "Run the release checklist for desktop builds.", created_by="agent")
        ledger.record_save("release-b", "Run the release checklist for desktop release.", created_by="agent")
        curator = SkillCurator(self.home, self.library, ledger)
        proposals = curator.proposals()
        pairs = [set(p["skills"]) for p in proposals]
        self.assertTrue(any({"release-a", "release-b"} == pair for pair in pairs))
        curator.save_proposals(proposals)
        saved = json.loads((self.home / "skills" / ".curator_proposals.json").read_text())
        self.assertTrue(saved)

    def test_merge_skills_archives_secondary_and_links_related(self):
        merge_skills = _load("learning", "merge_skills")

        self.library.save("main-skill", "Main workflow description.", "main body")
        self.library.save("extra-skill", "Extra workflow description.", "extra body content")
        ledger = self._ledger()
        ledger.record_save("main-skill", "Main workflow description.", created_by="agent")
        ledger.record_save("extra-skill", "Extra workflow description.", created_by="agent")
        result = merge_skills(self.library, ledger, "main-skill", "extra-skill")
        merged = self.library.get("main-skill")
        self.assertIsNotNone(merged)
        self.assertIn("main body", merged.body)
        self.assertIn("extra body content", merged.body)
        self.assertIn("Merged from extra-skill", merged.body)
        self.assertIsNone(self.library.get("extra-skill"))
        self.assertEqual(ledger.get("extra-skill")["state"], "archived")
        self.assertEqual(ledger.get("main-skill")["related_skills"], ["extra-skill"])
        self.assertTrue(result["archived_to"])
        self.assertIn("extra-skill", result["primary"])


class LearningJournalTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.home = pathlib.Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.library = SkillLibrary([self.home / "skills"])

    def _ledger(self):
        SkillLedger = _load("learning", "SkillLedger")
        return SkillLedger(self.home)

    def test_journal_records_turns_builds_candidates_and_accepts(self):
        LearningJournal = _load("learning", "LearningJournal")

        journal = LearningJournal(self.home)
        tools = ["read_file", "grep", "apply_patch", "shell"]
        for i in range(2):
            journal.record_turn(f"session-{i}", f"fix the flaky build step {i}", outcome="completed",
                                tools_used=tools, files_touched=["src/build.py", "tests/test_build.py"],
                                errors=0, now=_now(2 - i))
        events = journal.events()
        self.assertEqual(len(events), 2)
        candidates = journal.candidates(min_repeats=2, min_tools=3)
        self.assertEqual(len(candidates), 1)
        candidate = candidates[0]
        self.assertEqual(candidate["count"], 2)
        self.assertEqual(candidate["status"], "pending")
        self.assertTrue(candidate["suggested_name"].startswith("learned-"))

        ledger = self._ledger()
        accepted = journal.accept(candidate["id"], self.library, ledger)
        skill = self.library.get(accepted["skill"])
        self.assertIsNotNone(skill)
        self.assertIn("src/build.py", skill.body)
        self.assertIn("read_file", skill.body)
        self.assertEqual(ledger.get(accepted["skill"])["created_by"], "learned")
        self.assertEqual([c["id"] for c in journal.candidates(min_repeats=2, min_tools=3)
                          if c["status"] == "pending"], [])

    def test_journal_dismiss_and_persistence(self):
        LearningJournal = _load("learning", "LearningJournal")

        journal = LearningJournal(self.home)
        for i in range(2):
            journal.record_turn(f"s-{i}", f"task {i}", outcome="completed",
                                tools_used=["a", "b", "c"], files_touched=["x.py"])
        candidate = journal.candidates()[0]
        self.assertTrue(journal.dismiss(candidate["id"]))
        again = LearningJournal(self.home)
        self.assertFalse(any(c["status"] == "pending" for c in again.candidates()))
        self.assertTrue((self.home / "learning" / "events.jsonl").is_file())

    def test_learning_graph_contains_skill_memory_nodes_and_edges(self):
        LearningJournal = _load("learning", "LearningJournal")
        from fish_harness.memory import MemoryStore

        self.library.save("deploy-checklist", "Deploy checklist for releases.", "steps")
        ledger = self._ledger()
        ledger.record_save("deploy-checklist", "Deploy checklist for releases.", created_by="learned",
                           related_skills=["other-skill"])
        memory = MemoryStore(self.home)
        memory.apply("memory", [{"action": "add", "content": "Run deploy checklist for releases"}])
        journal = LearningJournal(self.home)
        graph = journal.graph(ledger=ledger, library=self.library, memory_store=memory)
        node_ids = [n["id"] for n in graph["nodes"]]
        self.assertTrue(any("deploy-checklist" in nid for nid in node_ids))
        self.assertTrue(any(n["type"] == "memory" for n in graph["nodes"]))
        edge_pairs = {(e["source"], e["target"]) for e in graph["edges"]}
        self.assertTrue(any("other-skill" in target for _, target in edge_pairs))
        self.assertTrue(any("memory" in source and "deploy-checklist" in target for source, target in edge_pairs)
                        or any("deploy-checklist" in source and "memory" in target for source, target in edge_pairs))


class RuntimeLearningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "proj"
        self.project.mkdir()

    def _runtime(self, provider=None):
        from fish_harness.agent import FishRuntime
        return FishRuntime(cwd=str(self.project), home=self.home,
                           config={"provider": "echo", "model": "echo", "skills": {},
                                   "plugins": {"enabled": [], "disabled": []}},
                           provider=provider or EchoProvider())

    def test_skill_manage_validates_records_usage_and_provenance(self):
        SkillLedger = _load("learning", "SkillLedger")

        runtime = self._runtime()
        bad = runtime.pipeline.run(runtime.tool_ctx, ToolCall(
            "c1", "skill_manage", {"action": "create", "name": "bad-skill",
                                   "description": "A comprehensive tool", "body": "do"}))
        self.assertTrue(bad.is_error)
        self.assertIn("standards", bad.content.lower())

        good = runtime.pipeline.run(runtime.tool_ctx, ToolCall(
            "c2", "skill_manage", {"action": "create", "name": "good-skill",
                                   "description": "Does the good thing.", "body": "# Good\nSteps.",
                                   "related_skills": ["other"]}))
        self.assertFalse(good.is_error, good.content)
        save_path = self.home / "skills" / "good-skill" / "SKILL.md"
        self.assertTrue(save_path.is_file())
        text = save_path.read_text()
        self.assertIn("author: fish_harness", text)
        self.assertIn("version: 0.1.0", text)

        ledger = SkillLedger(self.home)
        entry = ledger.get("good-skill")
        self.assertEqual(entry["created_by"], "agent")
        self.assertEqual(entry["related_skills"], ["other"])

        view = runtime.pipeline.run(runtime.tool_ctx, ToolCall("c3", "skill_view", {"name": "good-skill"}))
        self.assertFalse(view.is_error, view.content)
        self.assertEqual(SkillLedger(self.home).get("good-skill")["views"], 1)

    def test_learn_with_agent_creates_skill_via_tool_call(self):
        from fish_harness.agent import FishAgent
        SkillLedger, learn_with_agent = _load("learning", "SkillLedger", "learn_with_agent")

        provider = MockProvider([
            {"text": "", "tool_calls": [ToolCall("c1", "skill_manage", {
                "action": "create", "name": "demo-learned",
                "description": "Demo skill created from a learn turn.", "body": "# Demo\n1. Step."})]},
            {"text": "saved demo-learned"},
        ])
        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 config={"provider": "echo", "model": "echo", "skills": {},
                                         "plugins": {"enabled": [], "disabled": []}},
                                 provider=provider)
        try:
            reply = learn_with_agent(agent, "demo topic", sources=["docs/demo.md"],
                                     existing_skills=["release-checklist"])
        finally:
            agent.close()
        self.assertIn("saved demo-learned", reply)
        self.assertTrue((self.home / "skills" / "demo-learned" / "SKILL.md").is_file())
        self.assertEqual(SkillLedger(self.home).get("demo-learned")["created_by"], "agent")

    def test_runtime_records_learning_journal_on_turn_completion(self):
        from fish_harness.agent import FishAgent
        LearningJournal = _load("learning", "LearningJournal")

        provider = MockProvider([
            {"text": "", "tool_calls": [ToolCall("c1", "grep", {"pattern": "x", "path": "."}),
                                        ToolCall("c2", "glob", {"pattern": "*"}),
                                        ToolCall("c3", "read_file", {"path": "missing.txt"})]},
            {"text": "done"},
        ])
        (self.project / "a.txt").write_text("x\n")
        agent = FishAgent.create(cwd=str(self.project), home=self.home,
                                 config={"provider": "echo", "model": "echo", "skills": {},
                                         "plugins": {"enabled": [], "disabled": []}},
                                 provider=provider)
        try:
            agent.run("inspect the project files")
        finally:
            agent.close()
        events = LearningJournal(self.home).events()
        self.assertTrue(events, "turn completion must be recorded in learning journal")
        self.assertEqual(events[-1]["session_id"], agent.thread.session_id)
        self.assertIn("inspect", events[-1]["user_text"].lower())
        self.assertIn("grep", events[-1]["tools_used"])


class LearningCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.project = self.root / "proj"
        self.project.mkdir()

    def _run(self, argv):
        from fish_harness import cli
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                rc = cli.main(argv)
            except SystemExit as exc:
                raise AssertionError(f"cli exited early: {exc}")
        return rc, out.getvalue()

    def test_cli_learn_dry_run(self):
        rc, out = self._run(["learn", "how to release the desktop app",
                             "--from", "docs/DESIGN.md", "--dry-run",
                             "--home", str(self.home), "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        self.assertIn("skill_manage", out)
        self.assertIn("how to release the desktop app", out)
        self.assertIn("docs/DESIGN.md", out)

    def test_cli_context_json(self):
        rc, out = self._run(["context", "--json", "--home", str(self.home), "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertIn("policy", payload)
        self.assertIn("skills_index_chars", payload)
        self.assertIn("memory_snapshot_chars", payload)

    def test_cli_learning_and_skills_state(self):
        LearningJournal = _load("learning", "LearningJournal")

        journal = LearningJournal(self.home)
        for i in range(2):
            journal.record_turn(f"s-{i}", f"build step {i}", outcome="completed",
                                tools_used=["read_file", "grep", "apply_patch"],
                                files_touched=["src/build.py"])
        rc, out = self._run(["learning", "list", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        candidates = json.loads(out)
        self.assertEqual(len(candidates), 1)

        rc, out = self._run(["learning", "graph", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        graph = json.loads(out)
        self.assertIn("nodes", graph)
        self.assertIn("edges", graph)

        rc, out = self._run(["learning", "accept", candidates[0]["id"], "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        accepted = json.loads(out)
        self.assertTrue((self.home / "skills" / accepted["skill"] / "SKILL.md").is_file())

        rc, out = self._run(["skills", "state", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        state = json.loads(out)
        self.assertIn(accepted["skill"], state)

        rc, out = self._run(["skills", "curator", "--force", "--json", "--home", str(self.home),
                             "--cwd", str(self.project)])
        self.assertEqual(rc, 0)
        result = json.loads(out)
        self.assertIn("stale", result)
        self.assertIn("archived", result)


if __name__ == "__main__":
    unittest.main()
