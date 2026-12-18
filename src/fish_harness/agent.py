"""Agent runtime assembly + FishAgent facade.

FishRuntime wires the kernel, session store, built-in tools, permissions,
hooks, memory, skills, subagents, MCP and the agent loop into one object; the
kernel-level waterfall middlewares enforce hooks around every tool call.
"""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path

from .builtin_tools import register_builtin_tools
from .config import fish_home, load_config
from .hooks import HookRunner
from .kernel import Context
from .loop import AgentLoop
from .mcp import McpManager
from .memory import MemoryStore
from .permissions import PermissionEngine
from .prompt import PromptBuilder, default_sections, project_instructions
from .providers import make_provider
from .session import SessionStore
from .skills import SkillLibrary
from .subagents import SubagentManager
from .thread import Thread
from .tools import ToolContext, ToolDenied, ToolPipeline, ToolRegistry
from .types import UserInput


class FishRuntime:
    def __init__(self, cwd=".", config=None, home=None, provider=None, approval_handler=None,
                 agent=None):
        self.cwd = Path(cwd).resolve()
        self.config = config if config is not None else load_config(self.cwd, home=home, env=os.environ)
        self.home = Path(home) if home is not None else Path(self.config.get("home") or fish_home())
        self.home.mkdir(parents=True, exist_ok=True)
        self.agent_name = agent or None
        self.agent_spec = None
        self.persona = ""
        if agent:
            from .agents import AgentStore, apply_agent_to_config
            from .workspaces import WorkspaceStore
            store = AgentStore(self.home)
            self.agent_spec = store.require(agent)
            self.config = apply_agent_to_config(self.config, self.agent_spec)
            self.persona = store.persona(agent)
            if self.agent_spec.get("workspace"):
                workspace = WorkspaceStore(self.home).get(self.agent_spec["workspace"])
                if workspace is not None:
                    self.cwd = Path(workspace["primary_path"]).resolve()
        self.kernel = Context()
        self.sessions = SessionStore(self.home / "sessions")
        self.registry = ToolRegistry()
        register_builtin_tools(self.registry, root=self.cwd)
        self.permissions = PermissionEngine(
            mode=self.config.get("permission_mode", "workspace-write"),
            root=self.cwd,
            rules=self.config.get("rules") or [],
            approval_policy=self.config.get("approval_policy", "on-request"),
        )
        self.tool_ctx = ToolContext(cwd=self.cwd, kernel=self.kernel, permissions=self.permissions,
                                    config=self.config, approve=approval_handler)
        self.pipeline = ToolPipeline(self.kernel, self.registry, self.tool_ctx)
        self.hooks = HookRunner(self.config, cwd=self.cwd, project_root=self.cwd)
        self.memory = MemoryStore(self.home, self.config.get("memory_budgets"))
        allowed_skills = None
        if self.agent_spec is not None and self.agent_spec.get("skills") is not None:
            allowed_skills = set(self.agent_spec["skills"] or [])
        self._plugin_skills: dict = {}
        self.skills = SkillLibrary([self.home / "skills", self.cwd / ".fish_harness" / "skills"],
                                   allowed=allowed_skills, extra=self._plugin_skills)
        self.mcp = McpManager(self.config, cwd=str(self.cwd))
        self.depth = 0
        self.session_id = None
        self._provider = provider
        self.provider_factory = (lambda: provider) if provider is not None else (lambda: make_provider(self.config))
        self.thread = None
        self._register_hook_middleware()
        self._register_extensions()
        if self.config.get("mcp_servers"):
            self.mcp.register_tools(self.registry)
        from .pluginsys import PluginManager
        self.plugins = PluginManager(self.home, cwd=str(self.cwd), config=self.config,
                                     registry=self.registry, hooks=self.hooks,
                                     skill_library=self.skills)
        self.plugins.load_all()
        if self.agent_spec is not None:
            from .agents import filter_registry
            filter_registry(self.registry, self.agent_spec)

    def _notify_subagent(self, payload: dict, thread=None) -> None:
        target = thread if thread is not None else getattr(self, "thread", None)
        if target is not None:
            try:
                target.emit_event("subagent_result", **payload)
            except Exception:
                pass

    # -- hooks around tool calls ------------------------------------------
    def _register_hook_middleware(self):
        def pre_tool_use(value, nxt, tool=None, tool_ctx=None):
            result = self.hooks.run("pre_tool_use", {"tool": tool, "args": value})
            if result.blocked:
                raise ToolDenied(result.reason or "blocked by pre_tool_use hook")
            out = nxt()
            if result.modified_args and isinstance(out, dict):
                out = {**out, **result.modified_args}
            return out

        def post_tool_use(value, nxt, tool=None, tool_ctx=None, is_error=False):
            out = nxt()
            self.hooks.run("post_tool_use", {"tool": tool, "content": out, "is_error": is_error})
            return out

        self.kernel.on("tools/pre-execute", pre_tool_use)
        self.kernel.on("tools/post-execute", post_tool_use)

    # -- extension tools (memory, skills, delegation) ----------------------
    def _register_extensions(self, allowed=None):
        def want(name: str) -> bool:
            return allowed is None or name in allowed

        if want("memory"):
            memory = self.memory

            def memory_handler(tc, args):
                result = memory.apply(args["target"], args.get("operations") or [])
                return json.dumps({"target": result["target"], "current_chars": result["current_chars"],
                                   "limit": result["limit"], "entries": result["entries"]},
                                  ensure_ascii=False)

            self.registry.register({
                "name": "memory", "toolset": "agent",
                "description": "Manage bounded persistent memory (target: memory|user; actions add/patch/remove).",
                "parameters": {"type": "object", "required": ["target", "operations"], "properties": {
                    "target": {"type": "string", "enum": ["memory", "user"]},
                    "operations": {"type": "array", "items": {"type": "object", "properties": {
                        "action": {"type": "string"}, "content": {"type": "string"},
                        "old_text": {"type": "string"}}}}}},
                "handler": memory_handler})

        if want("skills_list"):
            skills = self.skills
            self.registry.register({
                "name": "skills_list", "toolset": "agent", "read_only": True,
                "description": "List available skills (name + description).",
                "parameters": {"type": "object", "properties": {}},
                "handler": lambda tc, args: json.dumps(skills.list(), ensure_ascii=False)})

        if want("skill_view"):
            skills = self.skills

            def skill_view(tc, args):
                skill = skills.get(args["name"])
                if skill is None:
                    raise KeyError(f"unknown skill: {args['name']}")
                if args.get("file"):
                    return skills.read_file(args["name"], args["file"])
                return skill.body

            self.registry.register({
                "name": "skill_view", "toolset": "agent", "read_only": True,
                "description": "Load a skill body or one of its linked reference files.",
                "parameters": {"type": "object", "required": ["name"], "properties": {
                    "name": {"type": "string"}, "file": {"type": "string"}}},
                "handler": skill_view})

        if want("skill_manage"):
            skills = self.skills

            def skill_manage(tc, args):
                action = args.get("action")
                if action in ("create", "update"):
                    path = skills.save(args["name"], args.get("description", ""), args.get("body", ""))
                    return f"saved {path}"
                if action == "delete":
                    return "deleted" if skills.delete(args["name"]) else "not found"
                raise ValueError(f"unknown action: {action}")

            self.registry.register({
                "name": "skill_manage", "toolset": "agent",
                "description": "Create, update or delete a skill (SKILL.md).",
                "parameters": {"type": "object", "required": ["action", "name"], "properties": {
                    "action": {"type": "string"}, "name": {"type": "string"},
                    "description": {"type": "string"}, "body": {"type": "string"}}},
                "handler": skill_manage})

        max_depth = int(self.config.get("max_spawn_depth", 3))
        if want("delegate_task") and self.depth < max_depth:
            runtime = self

            def delegate_handler(tc, args):
                manager = SubagentManager(runtime)
                tasks = args.get("tasks") or []
                background = bool(args.get("background"))
                results = manager.delegate(tasks, parent_session_id=runtime.session_id, background=background)
                if background:
                    parent_thread = getattr(tc, "thread", None) or getattr(runtime, "thread", None)
                    for handle in results:
                        def _watch(h=handle, rt=runtime, parent=parent_thread):
                            try:
                                res = h.result(timeout=3600)
                            except Exception as exc:
                                rt._notify_subagent({"status": "failed",
                                                     "error": f"{type(exc).__name__}: {exc}"},
                                                    thread=parent)
                                return
                            rt._notify_subagent({"subagent_id": res.id, "status": res.status,
                                                 "summary": res.summary,
                                                 "session_id": res.session_id}, thread=parent)

                        threading.Thread(target=_watch, name="fish-subagent-watch", daemon=True).start()
                    return json.dumps([{"status": "spawned"} for _ in results])
                return json.dumps([{"id": r.id, "status": r.status, "summary": r.summary}
                                   for r in results], ensure_ascii=False)

            self.registry.register({
                "name": "delegate_task", "toolset": "agent",
                "description": "Spawn isolated subagents; each returns only its final summary.",
                "parameters": {"type": "object", "required": ["tasks"], "properties": {
                    "tasks": {"type": "array", "items": {"type": "object", "required": ["goal"],
                              "properties": {"goal": {"type": "string"}, "context": {"type": "string"},
                                             "role": {"type": "string"}, "tools": {"type": "array"}}}},
                    "background": {"type": "boolean"}}},
                "handler": delegate_handler})

    def clone(self, registry, kernel, depth, tool_names=None):
        new = copy.copy(self)
        new.kernel = kernel
        new.registry = registry
        new.depth = depth
        new.tool_ctx = ToolContext(cwd=self.cwd, kernel=kernel, permissions=self.permissions,
                                   config=self.config, approve=self.tool_ctx.approve,
                                   thread=self.tool_ctx.thread)
        new.pipeline = ToolPipeline(kernel, registry, new.tool_ctx)
        new._register_extensions(allowed=tool_names)
        return new

    # -- threads ----------------------------------------------------------
    def create_thread(self, session=None, provider=None):
        model = self.config.get("model", "mock")
        if session is None:
            session = self.sessions.create(cwd=str(self.cwd), model=model)
        self.session_id = session.session_id
        builder = PromptBuilder()
        if self.persona:
            builder.add("persona", self.persona, 5)
        sections = default_sections(
            cwd=str(self.cwd), model=model,
            memory_snapshot=self.memory.snapshot(),
            skills_index=self.skills.index_text(),
            project_instructions=project_instructions(self.cwd),
        )
        for section in sections:
            builder.add(section.name, section.content, section.priority)
        thread_ctx = ToolContext(cwd=self.cwd, kernel=self.kernel, permissions=self.permissions,
                                 config=self.config, approve=self.tool_ctx.approve, thread=None)
        thread_pipeline = ToolPipeline(self.kernel, self.registry, thread_ctx)
        loop = AgentLoop(self.kernel, provider or self.provider_factory(), thread_pipeline,
                         thread_ctx, builder, config=self.config, hooks=self.hooks,
                         variables={"cwd": str(self.cwd), "model": model})
        thread = Thread(self.kernel, log=session, engine=loop, cwd=str(self.cwd))
        thread_ctx.thread = thread
        self.thread = thread
        self.tool_ctx.thread = thread
        self.hooks.run("session_start", {"session_id": session.session_id, "cwd": str(self.cwd)})
        return thread


class FishAgent:
    def __init__(self, runtime: FishRuntime, thread: Thread):
        self.runtime = runtime
        self.thread = thread
        self.events = []

    @classmethod
    def create(cls, cwd=".", config=None, home=None, provider=None, approval_handler=None,
               session=None, start=True, agent=None):
        runtime = FishRuntime(cwd, config, home, provider=provider, approval_handler=approval_handler,
                              agent=agent)
        thread = runtime.create_thread(session=session)
        agent = cls(runtime, thread)
        if start:
            thread.start()
        return agent

    def run(self, text: str, timeout: float = 60.0) -> str:
        self.thread.submit(UserInput(text))
        self.thread.wait_idle(timeout=timeout)
        self.events.extend(self.thread.drain_events())
        if self.thread.log is None:
            return ""
        return self.thread.log.last_assistant_text()

    def close(self) -> None:
        try:
            self.thread.stop(timeout=3)
        finally:
            try:
                self.runtime.mcp.close_all()
            except Exception:
                pass
