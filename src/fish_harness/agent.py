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
from .goals import GoalStore
from .planner import PlanStore
from .hooks import HookRunner
from .kernel import Context
from .learning import (LearningJournal, SkillCurator, SkillLedger, validate_skill)
from .loop import AgentLoop
from .mcp import McpManager
from .memory import MemoryStore
from .permissions import PermissionEngine
from .prompt import (PromptBuilder, default_sections, git_status_snapshot,
                     project_instructions)
from .providers import make_provider
from .repomap import build_repo_map
from .session import SessionStore
from .skills import SkillLibrary
from .subagents import SubagentManager
from .thread import Thread
from .tools import ToolContext, ToolDenied, ToolPipeline, ToolRegistry
from .types import UserInput


def defaults_context_engine() -> str:
    try:
        from .config import DEFAULTS
        return str(DEFAULTS.get("context_engine", "staged"))
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        return "staged"


class RuntimePromptBuilder:
    """Prompt builder that can be rebuilt from disk at compaction boundaries.

    Sections (project instructions, skills index, memory snapshot, git status,
    repo map) are cached between rebuilds for prompt-cache stability; ``render``
    reads the persistent goal ledger fresh so goal updates show up immediately.
    ``rebuild`` refreshes every section and (by default) reloads memory from disk.
    """

    def __init__(self, runtime, session_id: str | None = None):
        self.runtime = runtime
        self.session_id = session_id
        self._builder = PromptBuilder()
        self._memory_snapshot = ""
        self._state_cache: dict[str, dict] = {}
        self.rebuild(refresh_memory=False)

    def rebuild(self, refresh_memory: bool = True) -> None:
        rt = self.runtime
        if refresh_memory and rt.config.get("memory_refresh_on_compact", True):
            try:
                rt.memory.refresh()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        self._memory_snapshot = rt.memory.snapshot()
        builder = PromptBuilder()
        if rt.persona:
            builder.add("persona", rt.persona, 5)
        git_status = ""
        if rt.config.get("include_git_status", True):
            git_status = git_status_snapshot(rt.cwd)
        repo_map = ""
        try:
            map_tokens = int(rt.config.get("repo_map_tokens", 0) or 0)
        except (TypeError, ValueError):
            map_tokens = 0
        if map_tokens > 0:
            repo_map = build_repo_map(rt.cwd, budget_tokens=map_tokens)
        sections = default_sections(
            cwd=str(rt.cwd), model=str(rt.config.get("model", "")),
            memory_snapshot=self._memory_snapshot,
            skills_index=rt.skills.index_text(),
            project_instructions=project_instructions(rt.cwd),
            git_status=git_status, repo_map=repo_map)
        if (rt.config.get("section_budgets") or rt.config.get("sections_total_budget_chars")):
            try:
                from .context_sections import apply_section_budgets
                pairs = [(section.name, section.content) for section in sections]
                budgeted = apply_section_budgets(pairs, rt.config)
                texts = {row["name"]: row["text"] for row in budgeted.get("sections") or []}
                for section in sections:
                    if section.name in texts:
                        section.content = texts[section.name]
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        for section in sections:
            builder.add(section.name, section.content, section.priority,
                        resolve=getattr(section, "resolve", True))
        self._builder = builder

    def _read_state_cached(self, name: str, session_id: str) -> str:
        """Read goal/plan text, memoized by file mtime+size to keep prompt stable."""
        store = self.runtime.goal_store if name == "goal" else self.runtime.plan_store
        try:
            path = store.path(session_id)
            stat = path.stat()
            sig = (stat.st_mtime_ns, stat.st_size)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            sig = None
        cache = self._state_cache.setdefault(name, {})
        if cache.get("session") == session_id and cache.get("sig") == sig:
            return cache.get("text", "")
        try:
            text = store.read(session_id) or ""
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            text = ""
        cache.update({"session": session_id, "sig": sig, "text": text})
        return text

    def render(self, variables: dict) -> str:
        text = self._builder.render(variables or {})
        try:
            cap = int(self.runtime.config.get("injected_plan_max_chars", 4000) or 4000)
        except (TypeError, ValueError):
            cap = 4000
        remaining = max(0, cap)
        session_id = self.session_id or "default"
        goal_text = self._read_state_cached("goal", session_id)
        if goal_text:
            if len(goal_text) > remaining:
                goal_text = goal_text[:remaining] + "\n...[truncated]"
            remaining = max(0, remaining - len(goal_text))
            text = (text + "\n\n## Persistent goal and tasks (kept across compaction)\n"
                    + goal_text)
        plan_text = self._read_state_cached("plan", session_id)
        if plan_text and remaining > 0:
            if len(plan_text) > remaining:
                plan_text = plan_text[:remaining] + "\n...[truncated]"
            text = (text + "\n\n## Structured plan (status/dependencies, kept across compaction)\n"
                    + plan_text)
        return text


class FishRuntime:
    def __init__(self, cwd=".", config=None, home=None, provider=None, approval_handler=None,
                 agent=None):
        self.cwd = Path(cwd).resolve()
        self.config = config if config is not None else load_config(self.cwd, home=home, env=os.environ)
        self.home = Path(home) if home is not None else Path(self.config.get("home") or fish_home())
        self.home.mkdir(parents=True, exist_ok=True)
        self.config.setdefault("home", str(self.home))
        self.config.setdefault("spill_tool_outputs", True)
        self.config.setdefault("artifact_threshold_chars", 8000)
        self.config.setdefault("artifact_head_chars", 1500)
        self.config.setdefault("artifact_dir", str(self.home / "artifacts" / "adhoc"))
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
        from .trust import is_project_trusted
        allow_project_hooks = bool(self.config.get("trust_project_hooks")
                                   or is_project_trusted(self.home, self.cwd))
        self.hooks = HookRunner(self.config, cwd=self.cwd, project_root=self.cwd,
                                allow_project_hooks=allow_project_hooks)
        self.memory = MemoryStore(
            self.home, self.config.get("memory_budgets"),
            workspace=(str(self.agent_spec.get("workspace") or "") if self.agent_spec else "")
            or __import__("hashlib").sha1(str(self.cwd).encode("utf-8")).hexdigest()[:12],
            agent=str(agent or ""))
        self.goal_store = GoalStore(self.home)
        self.plan_store = PlanStore(self.home)
        allowed_skills = None
        if self.agent_spec is not None and self.agent_spec.get("skills") is not None:
            allowed_skills = set(self.agent_spec["skills"] or [])
        self._plugin_skills: dict = {}
        # Project skills (`<cwd>/skills`, then legacy `.fish_harness/skills`)
        # shadow user skills; created skills save into `<cwd>/skills` when it
        # exists, otherwise the user library.
        project_skills = self.cwd / "skills"
        self.skills = SkillLibrary(
            [project_skills, self.cwd / ".fish_harness" / "skills", self.home / "skills"],
            allowed=allowed_skills, extra=self._plugin_skills,
            user_root=self.home / "skills",
            save_root=project_skills if project_skills.is_dir() else None)
        context_engine = self.config.get("context_engine", defaults_context_engine())
        self.config.setdefault("context_engine", context_engine)
        self.ledger = SkillLedger(self.home)
        self.learning = LearningJournal(self.home)
        curator_cfg = self.config.get("curator") or {}
        self.curator = SkillCurator(
            self.home, self.skills, self.ledger,
            stale_after_days=int(curator_cfg.get("stale_after_days", 14)),
            archive_after_days=int(curator_cfg.get("archive_after_days", 30)),
            interval_hours=int(curator_cfg.get("interval_hours", 168)))
        self._learning_state = {}
        self._learning_lock = threading.Lock()
        from .mcp_logs import McpLogStore
        self.mcp = McpManager(self.config, cwd=str(self.cwd), log_store=McpLogStore(self.home),
                              home=self.home)
        self._mcp_ready = False
        self._mcp_lock = threading.Lock()
        self.depth = 0
        self.session_id = None
        self._provider = provider
        self.provider_factory = (lambda: provider) if provider is not None else (lambda: make_provider(self.config))
        self.thread = None
        self._register_hook_middleware()
        self._register_extensions()
        self.kernel.on("thread/event", self._observe_event)
        from .pluginsys import PluginManager
        self.plugins = PluginManager(self.home, cwd=str(self.cwd), config=self.config,
                                     registry=self.registry, hooks=self.hooks,
                                     skill_library=self.skills)
        self.plugins.load_all()
        if self.agent_spec is not None:
            from .agents import filter_plugin_tools, filter_registry
            filter_plugin_tools(self.registry, self.agent_spec, self.plugins.loaded)
            filter_registry(self.registry, self.agent_spec)

    def ensure_mcp_ready(self) -> None:
        """Start configured MCP servers and register their tools lazily."""
        if self._mcp_ready:
            return
        with self._mcp_lock:
            if self._mcp_ready:
                return
            if self.config.get("mcp_servers"):
                self.mcp.register_tools(self.registry)
            self._mcp_ready = True

    def _observe_event(self, event=None) -> None:
        """Track turn outcomes into the learning journal and age skills."""
        if event is None:
            return
        etype = getattr(event, "type", None)
        data = getattr(event, "data", None) or {}
        key = self.session_id or "unknown"
        with self._learning_lock:
            state = self._learning_state.setdefault(key, {})
            if etype == "turn_started":
                state.clear()
                state.update({"prompt": "", "tools": [], "errors": 0, "active": True})
                return
            if not state.get("active"):
                return
            if etype == "user_message":
                text = str(data.get("text") or "")
                if text:
                    state["prompt"] = (state["prompt"] + "\n" + text).strip()[:2000]
            elif etype == "tool_result":
                name = data.get("name")
                if name:
                    state.setdefault("tools", []).append(str(name))
                if data.get("is_error"):
                    state["errors"] = int(state.get("errors", 0)) + 1
            elif etype in ("turn_completed", "turn_aborted"):
                state["active"] = False
                outcome = "completed" if etype == "turn_completed" else "aborted"
                summary = data.get("stop_reason") or data.get("reason")
                tools = list(state.get("tools") or [])
                prompt = state.get("prompt") or ""
                errors = int(state.get("errors", 0))
                state.clear()
                try:
                    self.learning.record_turn(key, prompt, outcome=outcome, tools_used=tools,
                                              errors=errors, summary=summary)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
                try:
                    if self.ledger.all():
                        self.curator.maybe_run()
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass

    def context_report(self, session_id: str | None = None) -> dict:
        from .context import ContextPolicy, context_report as build_context_report
        from .prompt import default_sections

        policy = ContextPolicy.from_config(self.config)
        history = []
        last_compaction = None
        log_events = []
        if session_id:
            try:
                log = self.sessions.open(session_id)
                history = log.messages()
                log_events = list(log.events)
                for event in reversed(log.events):
                    if event.type == "compaction":
                        last_compaction = dict(event.data)
                        break
            except (KeyError, ValueError, OSError):
                history = []
        git_status = (git_status_snapshot(self.cwd)
                      if self.config.get("include_git_status", True) else "")
        repo_map = ""
        try:
            map_tokens = int(self.config.get("repo_map_tokens", 0) or 0)
        except (TypeError, ValueError):
            map_tokens = 0
        if map_tokens > 0:
            repo_map = build_repo_map(self.cwd, budget_tokens=map_tokens)
        goal_text = self.goal_store.read(session_id or "default") if session_id else ""
        sections = default_sections(
            cwd=str(self.cwd), model=str(self.config.get("model", "")),
            memory_snapshot=self.memory.snapshot(), skills_index=self.skills.index_text(),
            project_instructions=project_instructions(self.cwd),
            git_status=git_status, repo_map=repo_map, goal=goal_text)
        pairs = []
        if self.persona:
            pairs.append(("persona", self.persona))
        pairs.extend((section.name, section.content) for section in sections)
        usage_snapshot = {"source": "estimate"}
        if session_id:
            try:
                from .context_accounting import ContextUsageStore
                store = ContextUsageStore(Path(self.home) / "context_usage")
                usage_snapshot = store.load(session_id).snapshot()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        tool_schemas = []
        try:
            tool_schemas = self.registry.schemas(
                toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            tool_schemas = []
        report = build_context_report(
            history, sections=pairs, skills_index=self.skills.index_text(),
            memory_snapshot=self.memory.snapshot(), policy=policy,
            last_compaction=last_compaction, tools=tool_schemas, usage=usage_snapshot,
            events=log_events)
        try:
            from .context_ledger import ContextFactLedger
            ledger = None
            if session_id:
                ledger_path = Path(self.home) / "context_ledgers" / f"{session_id}.json"
                try:
                    if ledger_path.is_file():
                        ledger = ContextFactLedger.from_dict(
                            json.loads(ledger_path.read_text(encoding="utf-8")))
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    ledger = None
            if ledger is None:
                ledger = ContextFactLedger()
                ledger.ingest(history)
            if log_events:
                try:
                    ledger.prune_unverified(log_events)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
            report["fact_ledger"] = ledger.to_dict()
            last_summary = (last_compaction or {}).get("summary") if last_compaction else None
            report["drift_report"] = ledger.drift_report(last_summary)
            if session_id and self.config.get("context_index_enabled", True):
                try:
                    from .context_index import ContextIndex
                    with ContextIndex(self.home) as index:
                        index.sync_session(session_id, ledger=ledger)
                        report["context_index"] = {
                            "metrics": index.metrics(session_id),
                            "timeline": index.timeline(session_id)[-5:],
                        }
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
        report["session_id"] = session_id
        return report

    def _notify_subagent(self, payload: dict, thread=None) -> None:
        target = thread if thread is not None else getattr(self, "thread", None)
        if target is not None:
            try:
                target.emit_event("subagent_result", **payload)
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
        try:
            job_id = str(payload.get("id") or payload.get("subagent_id")
                         or payload.get("session_id") or "")
            if job_id:
                from .subagents import SubagentManager
                SubagentManager(self).mark_delivered(job_id)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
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
            runtime = self

            def memory_handler(tc, args):
                result = memory.apply(args["target"], args.get("operations") or [],
                                      session_id=runtime.session_id or "")
                return json.dumps({"target": result["target"], "current_chars": result["current_chars"],
                                   "limit": result["limit"], "entries": result["entries"]},
                                  ensure_ascii=False)

            self.registry.register({
                "name": "memory", "toolset": "agent",
                "description": ("Manage bounded persistent memory (target: memory|user|workspace|agent; "
                                "actions add/patch/remove; optional ttl_days/source per operation)."),
                "parameters": {"type": "object", "required": ["target", "operations"], "properties": {
                    "target": {"type": "string", "enum": ["memory", "user", "workspace", "agent"]},
                    "operations": {"type": "array", "items": {"type": "object", "properties": {
                        "action": {"type": "string"}, "content": {"type": "string"},
                        "old_text": {"type": "string"}, "ttl_days": {"type": "number"},
                        "source": {"type": "string"}}}}}},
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

            runtime = self

            def skill_view(tc, args):
                skill = skills.get(args["name"])
                if skill is None:
                    raise KeyError(f"unknown skill: {args['name']}")
                try:
                    runtime.ledger.record_use(str(args["name"]), session_id=runtime.session_id)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass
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
            runtime = self

            def skill_manage(tc, args):
                action = args.get("action")
                name = str(args.get("name") or "")
                if action in ("create", "update"):
                    existing = skills.get(name)
                    description = args.get("description")
                    if description is None:
                        description = existing.description if existing is not None else ""
                    body = args.get("body")
                    if body is None:
                        body = existing.body if existing is not None else ""
                    problems = validate_skill(name, description, body)
                    if problems:
                        raise ValueError("skill standards violated: " + "; ".join(problems))
                    related = list(args.get("related_skills") or [])
                    entry = runtime.ledger.get(name) or {}
                    version = str(args.get("version") or entry.get("version") or "0.1.0")
                    extra = {"version": version, "author": "fish_harness",
                             "created_by": "agent",
                             "related_skills": ", ".join(str(item) for item in related)}
                    path = skills.save(name, description, body, extra=extra)
                    try:
                        runtime.ledger.record_save(
                            name, description, created_by="agent",
                            session_id=runtime.session_id, related_skills=related, version=version)
                    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                        pass
                    return json.dumps({"saved": str(path), "name": name, "version": version},
                                      ensure_ascii=False)
                if action == "delete":
                    return "deleted" if skills.delete(name) else "not found"
                raise ValueError(f"unknown action: {action}")

            self.registry.register({
                "name": "skill_manage", "toolset": "agent",
                "description": ("Create, update or delete a skill (SKILL.md). Description must be one "
                                "sentence <= 60 chars ending with a period; body is markdown."),
                "parameters": {"type": "object", "required": ["action", "name"], "properties": {
                    "action": {"type": "string"}, "name": {"type": "string"},
                    "description": {"type": "string"}, "body": {"type": "string"},
                    "version": {"type": "string"},
                    "related_skills": {"type": "array", "items": {"type": "string"}}}},
                "handler": skill_manage})

        if want("session_search"):
            runtime = self

            def session_search(tc, args):
                from .conversations import ConversationIndex

                index = ConversationIndex(runtime.home, runtime.sessions)
                query = str(args.get("query") or "").strip()
                sid = args.get("session_id")
                try:
                    limit = max(1, min(50, int(args.get("limit") or 10)))
                except (TypeError, ValueError):
                    limit = 10
                if args.get("archived"):
                    from .context_retention import search_archives
                    rows = search_archives(runtime.home / "artifacts", query,
                                           session_id=str(sid) if sid else None,
                                           limit=limit)
                    return json.dumps({"archived": True, "query": query,
                                       "hits": rows, "total": len(rows)},
                                      ensure_ascii=False)
                if sid:
                    log = runtime.sessions.open(str(sid))
                    role_filter = str(args.get("role_filter") or "").strip().lower()
                    if role_filter == "all":
                        allowed = {"user", "assistant", "tool"}
                    elif role_filter:
                        allowed = {item.strip() for item in role_filter.split(",") if item.strip()}
                    else:
                        allowed = {"user", "assistant"}
                    detail = str(args.get("detail") or "summary").strip().lower()
                    full = detail == "full"
                    rows = []
                    for event in log.events:
                        if event.type == "user_message":
                            role, content = "user", str(event.data.get("text") or "")
                            name = ""
                            call_id = ""
                        elif event.type == "assistant_message":
                            role, content = "assistant", str(event.data.get("text") or "")
                            name = ""
                            call_id = ""
                        elif event.type == "tool_result":
                            role, content = "tool", str(event.data.get("content") or "")
                            name = str(event.data.get("name") or "")
                            call_id = str(event.data.get("tool_call_id") or "")
                        else:
                            continue
                        if role not in allowed:
                            continue
                        if query and query.lower() not in content.lower():
                            continue
                        row = {"role": role, "seq": event.seq,
                               "content": content if full else content[:400]}
                        if role == "tool":
                            row["name"] = name
                            row["tool_call_id"] = call_id
                        rows.append(row)
                    if query:
                        return json.dumps({"session_id": str(sid), "query": query,
                                           "messages": rows[:limit], "total": len(rows)},
                                          ensure_ascii=False)
                    return json.dumps({"session_id": str(sid), "messages": rows[-limit:],
                                       "total": len(rows)}, ensure_ascii=False)
                if query:
                    return json.dumps({"query": query, "hits": index.search(query, limit=limit)},
                                      ensure_ascii=False)
                sessions = index.list(include_archived=True)[:limit]
                return json.dumps({"sessions": [
                    {"id": row.get("id"), "title": row.get("title"),
                     "updated_at": row.get("updated_at"), "message_count": row.get("message_count")}
                    for row in sessions]}, ensure_ascii=False)

            self.registry.register({
                "name": "session_search", "toolset": "agent", "read_only": True,
                "description": ("Search past conversations and read session history: with `query` "
                                "search across sessions; with `session_id` read or filter one session; "
                                "with neither list recent sessions."),
                "parameters": {"type": "object", "properties": {
                    "query": {"type": "string"}, "session_id": {"type": "string"},
                    "role_filter": {"type": "string"},
                    "detail": {"type": "string"},
                    "archived": {"type": "boolean"},
                    "limit": {"type": "integer"}}},
                "handler": session_search})

        if want("goal"):
            store = self.goal_store
            runtime = self

            def goal_handler(tc, args):
                action = str(args.get("action") or "show")
                text = str(args.get("text") or "")
                sid = runtime.session_id or "default"
                if action == "set":
                    state = store.set_goal(sid, text)
                elif action == "add":
                    state = store.add_task(sid, text)
                elif action == "done":
                    if not store.complete_task(sid, text):
                        raise ValueError(f"task not found: {text}")
                    state = store.state(sid)
                elif action == "show":
                    state = store.state(sid)
                else:
                    raise ValueError(f"unknown goal action: {action}")
                return json.dumps(state, ensure_ascii=False)

            self.registry.register({
                "name": "goal", "toolset": "agent",
                "description": ("Persistent per-session goal and task checklist (actions: set / add / "
                                "done / show). Survives context compaction; keep long tasks on it."),
                "parameters": {"type": "object", "properties": {
                    "action": {"type": "string", "enum": ["set", "add", "done", "show"]},
                    "text": {"type": "string"}}},
                "handler": goal_handler})

        if want("plan"):
            plans = self.plan_store
            runtime = self

            def plan_handler(tc, args):
                action = str(args.get("action") or "show").strip().lower()
                sid = runtime.session_id or "default"
                if action == "show":
                    state = plans.state(sid)
                elif action == "goal":
                    state = plans.set_goal(sid, str(args.get("title") or args.get("goal") or ""))
                elif action == "add":
                    deps = args.get("depends_on")
                    if isinstance(deps, str):
                        deps = [item.strip() for item in deps.split(",") if item.strip()]
                    state = plans.add(
                        sid, str(args.get("title") or ""), owner=str(args.get("owner") or ""),
                        depends_on=deps, acceptance=str(args.get("acceptance") or ""),
                        priority=int(args.get("priority") or 0))
                elif action == "done":
                    state = plans.complete(sid, str(args.get("id") or ""),
                                           verification=str(args.get("verification") or ""))
                elif action in ("start", "block", "update"):
                    status = args.get("status")
                    if action == "start":
                        status = "in_progress"
                    elif action == "block":
                        status = "blocked"
                    fields = {"status": status, "owner": args.get("owner"),
                              "acceptance": args.get("acceptance"),
                              "depends_on": args.get("depends_on"),
                              "priority": args.get("priority"), "title": args.get("title")}
                    fields = {key: value for key, value in fields.items()
                              if value is not None and value != ""}
                    if not fields:
                        raise ValueError("update requires at least one field")
                    state = plans.update(sid, str(args.get("id") or ""), **fields)
                else:
                    raise ValueError(f"unknown plan action: {action}")
                return json.dumps(state, ensure_ascii=False)

            self.registry.register({
                "name": "plan", "toolset": "agent",
                "description": ("Structured per-session task plan with ids, statuses, owners, "
                                "acceptance criteria and depends_on DAG. Actions: show / goal / "
                                "add / start / block / done / update. Incomplete dependencies "
                                "block start/done."),
                "parameters": {"type": "object", "required": ["action"], "properties": {
                    "action": {"type": "string",
                               "enum": ["show", "goal", "add", "start", "block", "done", "update"]},
                    "id": {"type": "string"}, "title": {"type": "string"},
                    "owner": {"type": "string"}, "acceptance": {"type": "string"},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "priority": {"type": "integer"}, "status": {"type": "string"},
                    "verification": {"type": "string"}}},
                "handler": plan_handler})

        if want("agent_bus"):
            runtime = self

            def agent_bus_handler(tc, args):
                from .collab import CollabStore
                store = CollabStore(runtime.home)
                action = str(args.get("action") or "board").strip().lower()
                identity = str(runtime.agent_name or "parent")
                requested_identity = str(args.get("to") or "").strip()
                if action == "post":
                    row = store.post(str(args.get("board") or "general"),
                                     str(args.get("text") or ""), author=identity)
                    return json.dumps({"posted": row}, ensure_ascii=False)
                if action == "board":
                    return json.dumps({"board": store.board(str(args.get("board") or "general"),
                                                            limit=int(args.get("limit") or 50))},
                                      ensure_ascii=False)
                if action == "send":
                    row = store.send(str(args.get("to") or ""), str(args.get("text") or ""),
                                     sender=identity)
                    return json.dumps({"sent": row}, ensure_ascii=False)
                if action == "inbox":
                    if requested_identity and requested_identity not in (identity, "all", "*"):
                        raise ValueError("agent_bus inbox can only be read for your own identity")
                    rows = store.inbox(identity,
                                       mark_read=(not bool(args.get("include_read")))
                                                  and bool(args.get("mark_read", True)),
                                       include_read=bool(args.get("include_read", False)),
                                       limit=int(args.get("limit") or 50))
                    return json.dumps({"inbox": rows}, ensure_ascii=False)
                raise ValueError(f"unknown agent_bus action: {action}")

            self.registry.register({
                "name": "agent_bus", "toolset": "agent",
                "description": ("Shared blackboard and peer inbox for parent/subagents "
                                "(actions: post / board / send / inbox)."),
                "parameters": {"type": "object", "required": ["action"], "properties": {
                    "action": {"type": "string", "enum": ["post", "board", "send", "inbox"]},
                    "board": {"type": "string"}, "text": {"type": "string"},
                    "to": {"type": "string"}, "limit": {"type": "integer"},
                    "include_read": {"type": "boolean"}}},
                "handler": agent_bus_handler})

        if want("connector_request"):
            runtime = self

            def connector_handler(tc, args):
                from .connector_tools import connector_request
                return connector_request(runtime, args)

            self.registry.register({
                "name": "connector_request", "toolset": "agent",
                "description": ("Call a configured connector endpoint with the stored account "
                                "token (connection alias/slug, method, relative path, query, body)."),
                "parameters": {"type": "object", "required": ["connection"], "properties": {
                    "connection": {"type": "string"},
                    "method": {"type": "string", "enum": ["GET", "POST", "PUT", "PATCH", "DELETE"]},
                    "path": {"type": "string"}, "query": {"type": "object"},
                    "body": {"type": "object"}}},
                "handler": connector_handler})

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
                            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError) as exc:
                                rt._notify_subagent({"status": "failed",
                                                     "error": f"{type(exc).__name__}: {exc}"},
                                                    thread=parent)
                                return
                            rt._notify_subagent(dict(res.to_dict(), subagent_id=res.id),
                                                thread=parent)

                        threading.Thread(target=_watch, name="fish-subagent-watch", daemon=True).start()
                    return json.dumps([{"status": "spawned"} for _ in results])
                return json.dumps([r.to_dict() for r in results], ensure_ascii=False)

            self.registry.register({
                "name": "delegate_task", "toolset": "agent",
                "description": "Spawn isolated subagents; each returns only its final summary.",
                "parameters": {"type": "object", "required": ["tasks"], "properties": {
                    "tasks": {"type": "array", "items": {"type": "object", "required": ["goal"],
                              "properties": {"goal": {"type": "string"}, "context": {"type": "string"},
                                             "role": {"type": "string"}, "tools": {"type": "array"},
                                             "timeout": {"type": "number"},
                                             "fork": {"type": "boolean"},
                                             "isolation": {"type": "string",
                                                           "enum": ["", "worktree"]},
                                             "require_structured": {"type": "boolean"}}}},
                    "background": {"type": "boolean"}}},
                "handler": delegate_handler})

    def clone(self, registry, kernel, depth, tool_names=None):
        new = copy.copy(self)
        new.kernel = kernel
        new.registry = registry
        new.depth = depth
        new.session_id = None
        new.thread = None
        new._fact_ledger = None
        new._summary_router_obj = None
        new._learning_state = {}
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
        self.config["artifact_dir"] = str(self.home / "artifacts" / session.session_id)
        builder = RuntimePromptBuilder(self, session_id=session.session_id)
        thread_ctx = ToolContext(cwd=self.cwd, kernel=self.kernel, permissions=self.permissions,
                                 config=self.config, approve=self.tool_ctx.approve, thread=None)
        thread_pipeline = ToolPipeline(self.kernel, self.registry, thread_ctx)
        loop = AgentLoop(self.kernel, provider or self.provider_factory(), thread_pipeline,
                         thread_ctx, builder, config=self.config, hooks=self.hooks,
                         variables={"cwd": str(self.cwd), "model": model},
                         before_turn=self.ensure_mcp_ready)
        thread = Thread(self.kernel, log=session, engine=loop, cwd=str(self.cwd))

        def _before_turn_with_mcp_events() -> None:
            self.ensure_mcp_ready()
            emitted = getattr(thread, "_mcp_errors_emitted", None)
            if emitted is None:
                emitted = set()
                try:
                    setattr(thread, "_mcp_errors_emitted", emitted)
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    return
            for server, message in sorted(getattr(self.mcp, "errors", {}).items()):
                key = (server, str(message))
                if key in emitted:
                    continue
                emitted.add(key)
                try:
                    thread.emit_event("mcp_error", server=server, message=str(message)[:400])
                except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                    pass

        loop.before_turn = _before_turn_with_mcp_events
        thread_ctx.thread = thread
        self.thread = thread
        self.tool_ctx.thread = thread
        try:
            from .subagents import SubagentManager
            SubagentManager(self).deliver_pending_results(thread, session.session_id)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass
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
        idle = self.thread.wait_idle(timeout=timeout)
        self.events.extend(self.thread.drain_events())
        if not idle:
            raise TimeoutError(f"agent turn did not finish within {timeout}s")
        if self.thread.log is None:
            return ""
        return self.thread.log.last_assistant_text()

    def close(self) -> None:
        try:
            self.thread.stop(timeout=3)
        finally:
            try:
                self.runtime.mcp.close_all()
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
                pass
