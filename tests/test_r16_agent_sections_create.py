"""r16: Hermes-style agent sections (分区) and create-agent dialog/flow."""
from __future__ import annotations

import pathlib
import sys
import tempfile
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


class AgentSectionStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.home = pathlib.Path(self._tmp.name) / "home"
        self.home.mkdir()

    @_guarded
    def test_sections_crud_order_persistence_and_delete_moves_members(self):
        from fish_harness.agents import AgentStore

        store = AgentStore(self.home)
        self.assertEqual(store.list_sections(), [])
        clients = store.create_section("客户")
        dev = store.create_section("开发")
        self.assertEqual([s["name"] for s in store.list_sections()], ["客户", "开发"])
        renamed = store.rename_section(clients["id"], "重点客户")
        self.assertEqual(renamed["name"], "重点客户")

        store.create("alice")
        store.create("bob")
        store.move_agent_to_section("alice", clients["id"])
        store.move_agent_to_section("bob", dev["id"])
        self.assertEqual(store.get("alice")["section_id"], clients["id"])
        self.assertEqual(store.get("bob")["section_id"], dev["id"])

        # Reorder and persist across a fresh store instance.
        moved = store.move_section(dev["id"], -1)
        self.assertEqual([s["name"] for s in moved], ["开发", "重点客户"])
        reopened = AgentStore(self.home)
        self.assertEqual([s["name"] for s in reopened.list_sections()], ["开发", "重点客户"])

        result = reopened.delete_section(clients["id"])
        self.assertEqual(result["deleted"], clients["id"])
        self.assertEqual(result["moved"], 1)
        self.assertIsNone(reopened.get("alice")["section_id"])
        self.assertEqual(reopened.get("bob")["section_id"], dev["id"])
        self.assertEqual([s["name"] for s in reopened.list_sections()], ["开发"])
        reopened.move_agent_to_section("bob", "")
        self.assertIsNone(reopened.get("bob")["section_id"])

    @_guarded
    def test_section_validation_and_new_agent_fields(self):
        from fish_harness.agents import AgentStore

        store = AgentStore(self.home)
        with self.assertRaises(ValueError):
            store.create_section("   ")
        with self.assertRaises(ValueError):
            store.create_section("x" * 41)
        with self.assertRaises(KeyError):
            store.rename_section("missing", "x")
        with self.assertRaises(KeyError):
            store.move_section("missing", 1)
        with self.assertRaises(KeyError):
            store.delete_section("missing")
        with self.assertRaises(KeyError):
            store.move_agent_to_section("missing", None)
        with self.assertRaises(ValueError):
            store.create("test")

        section = store.create_section("客户")
        spec = store.create(
            "inbox-triage", display_name="收件箱分诊", description="triage",
            persona="You triage inbox.", avatar_color="purple",
            skills=["alpha"], toolsets=["file", "mcp"],
            mcp_servers=["alpha"], plugins=["p1"], section_id=section["id"])
        self.assertEqual(spec["display_name"], "收件箱分诊")
        self.assertEqual(spec["avatar_color"], "purple")
        self.assertEqual(spec["mcp_servers"], ["alpha"])
        self.assertEqual(spec["plugins"], ["p1"])
        self.assertEqual(spec["section_id"], section["id"])
        loaded = store.get("inbox-triage")
        self.assertEqual(loaded["display_name"], "收件箱分诊")
        with self.assertRaises(KeyError):
            store.create("bad-section", section_id="nope")
        with self.assertRaises(KeyError):
            store.update("inbox-triage", section_id="nope")

        store.update("inbox-triage", mcp_servers=None, plugins=None, display_name=None)
        cleared = store.get("inbox-triage")
        self.assertIsNone(cleared["mcp_servers"])
        self.assertIsNone(cleared["plugins"])
        self.assertIsNone(cleared["display_name"])


class AgentSectionAPITests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        base = pathlib.Path(self._tmp.name)
        self.home = base / "home"
        self.work = base / "work"
        self.home.mkdir()
        self.work.mkdir()
        self.console = types.SimpleNamespace(home=str(self.home), cwd=str(self.work), config={})

    def call(self, method, path, body=None, query=None):
        from fish_harness import desktop_api
        return desktop_api.dispatch(self.console, method, path, query or {}, body or {})

    @_guarded
    def test_sections_api_and_agent_assignment(self):
        status, first = self.call("POST", "/agents/sections", {"name": "客户"})
        self.assertEqual(status, 201)
        status, second = self.call("POST", "/agents/sections", {"name": "开发"})
        self.assertEqual(status, 201)
        status, listing = self.call("GET", "/agents/sections")
        self.assertEqual(status, 200)
        self.assertEqual([s["name"] for s in listing["sections"]], ["客户", "开发"])
        status, renamed = self.call("PUT", f"/agents/sections/{first['id']}", {"name": "重点客户"})
        self.assertEqual(status, 200)
        self.assertEqual(renamed["name"], "重点客户")
        status, reordered = self.call("POST", f"/agents/sections/{second['id']}/move", {"delta": -1})
        self.assertEqual(status, 200)
        self.assertEqual([s["name"] for s in reordered["sections"]], ["开发", "重点客户"])

        status, agent = self.call("POST", "/agents", {"name": "alice", "display_name": "爱丽丝",
                                                       "provider": "echo", "model": "echo"})
        self.assertEqual(status, 201)
        self.assertEqual(agent["display_name"], "爱丽丝")
        status, moved = self.call("POST", "/agents/alice/section", {"section_id": first["id"]})
        self.assertEqual(status, 200)
        self.assertEqual(moved["section_id"], first["id"])
        status, listing = self.call("GET", "/agents")
        self.assertEqual(status, 200)
        self.assertEqual([a["section_id"] for a in listing if a["name"] == "alice"], [first["id"]])
        status, deleted = self.call("DELETE", f"/agents/sections/{first['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(deleted["moved"], 1)
        status, detail = self.call("GET", "/agents/alice")
        self.assertEqual(status, 200)
        self.assertIsNone(detail["section_id"])
        status, payload = self.call("POST", "/agents/sections", {"name": ""})
        self.assertEqual(status, 400)
        status, payload = self.call("POST", "/agents", {"name": "root"})
        self.assertEqual(status, 400)

    @_guarded
    def test_create_agent_accepts_hermes_fields_and_update_clears(self):
        status, spec = self.call("POST", "/agents", {
            "name": "inbox-triage", "display_name": "收件箱分诊",
            "description": "triage", "persona": "You triage.",
            "avatar_color": "teal", "skills": ["alpha"], "toolsets": ["file", "mcp"],
            "mcp_servers": ["alpha"], "plugins": ["p1"], "permission_mode": "read-only",
        })
        self.assertEqual(status, 201)
        self.assertEqual(spec["avatar_color"], "teal")
        self.assertEqual(spec["mcp_servers"], ["alpha"])
        self.assertEqual(spec["plugins"], ["p1"])
        status, updated = self.call("PUT", "/agents/inbox-triage", {
            "display_name": "新名称", "mcp_servers": None, "plugins": None, "avatar_color": "blue",
        })
        self.assertEqual(status, 200)
        self.assertEqual(updated["display_name"], "新名称")
        self.assertEqual(updated["avatar_color"], "blue")
        self.assertIsNone(updated["mcp_servers"])
        self.assertIsNone(updated["plugins"])


class AgentCapabilityFilterTests(unittest.TestCase):
    @_guarded
    def test_mcp_server_and_plugin_filters(self):
        from fish_harness.agents import filter_plugin_tools, filter_registry
        from fish_harness.tools import Tool, ToolRegistry

        registry = ToolRegistry()
        for name in ("read_file", "mcp__alpha__search", "mcp__beta__run", "plugin_tool_a", "plugin_tool_b"):
            registry.register(Tool(name=name))
        removed = filter_registry(registry, {"toolsets": ["file", "mcp"], "mcp_servers": ["alpha"]})
        self.assertIn("mcp__beta__run", removed)
        self.assertIn("mcp__alpha__search", registry.names())
        self.assertIn("read_file", registry.names())
        self.assertNotIn("mcp__beta__run", registry.names())

        registry2 = ToolRegistry()
        for name in ("mcp__alpha__search", "mcp__beta__run"):
            registry2.register(Tool(name=name))
        filter_registry(registry2, {"toolsets": ["mcp"], "mcp_servers": []})
        self.assertEqual(registry2.names(), [])
        registry3 = ToolRegistry()
        for name in ("mcp__alpha__search", "mcp__beta__run"):
            registry3.register(Tool(name=name))
        filter_registry(registry3, {"toolsets": ["mcp"], "mcp_servers": None})
        self.assertEqual(registry3.names(), ["mcp__alpha__search", "mcp__beta__run"])

        registry4 = ToolRegistry()
        for name in ("plugin_tool_a", "plugin_tool_b", "read_file"):
            registry4.register(Tool(name=name))
        loaded = {"p1": {"tools": ["plugin_tool_a"]}, "p2": {"tools": ["plugin_tool_b"]}}
        removed = filter_plugin_tools(registry4, {"plugins": ["p1"]}, loaded)
        self.assertEqual(removed, ["plugin_tool_b"])
        self.assertEqual(set(registry4.names()), {"plugin_tool_a", "read_file"})
        registry5 = ToolRegistry()
        registry5.register(Tool(name="plugin_tool_a"))
        self.assertEqual(filter_plugin_tools(registry5, {"plugins": None}, loaded), [])
        self.assertIn("plugin_tool_a", registry5.names())


class AgentCreateAndSectionsUITests(unittest.TestCase):
    def setUp(self):
        self.views = (DESKTOP / "Views.swift").read_text(encoding="utf-8")
        self.editor = (DESKTOP / "AgentsEditor.swift").read_text(encoding="utf-8")
        self.models = (DESKTOP / "Models.swift").read_text(encoding="utf-8")
        self.client = (DESKTOP / "APIClient.swift").read_text(encoding="utf-8")
        self.app = (DESKTOP / "FishHarnessApp.swift").read_text(encoding="utf-8")
        self.build = (ROOT / "scripts" / "build_desktop_app.sh").read_text(encoding="utf-8")
if __name__ == "__main__":
    unittest.main()
