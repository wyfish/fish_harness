"""Agent loop: condition-driven turn/step execution over a Thread.

Synthesizes Codex's condition-driven single loop, Claude Code's
gather/act/verify cycle (driven by tool calls) and Hermes' cache-stable
system prompt. Ops are drained from the Thread submission queue; every step
may inject steering, auto-compact and run hooks.
"""
from __future__ import annotations

from .compaction import compact, estimate_tokens, should_compact
from .context import ContextPolicy, staged_compact
from .types import Compact, Interrupt, Shutdown, Steer, UserInput

DEFAULT_CONFIG = {
    "model": "mock",
    "context_window": 128000,
    "auto_compact_threshold": 0.8,
    "max_steps": 50,
    "toolsets": None,
    "denied_tools": None,
}


class AgentLoop:
    def __init__(self, kernel, provider, pipeline, tool_ctx, prompt_builder,
                 config=None, hooks=None, variables=None, compaction_provider=None, **kwargs):
        self.kernel = kernel
        self.provider = provider
        self.pipeline = pipeline
        self.tool_ctx = tool_ctx
        self.prompt_builder = prompt_builder
        self.config = dict(DEFAULT_CONFIG)
        if config:
            self.config.update(config)
        self.hooks = hooks
        self.variables = variables or {}
        self.compaction_provider = compaction_provider

    # -- engine entry -----------------------------------------------------
    def __call__(self, thread):
        try:
            while True:
                op = thread.next_op()
                if op is None:
                    break
                if isinstance(op, Shutdown):
                    thread.emit_event("thread_stopped")
                    break
                if isinstance(op, UserInput):
                    self.run_turn(thread, op.text)
                elif isinstance(op, Steer):
                    thread.emit_event("steering_queued", text=op.text)
                elif isinstance(op, Interrupt):
                    thread.clear_interrupt()
                    thread.emit_event("turn_aborted", reason="interrupt")
                elif isinstance(op, Compact):
                    self.do_compact(thread, op.instructions)
                thread.mark_idle()
        finally:
            thread.mark_idle()

    # -- turn -------------------------------------------------------------
    def run_turn(self, thread, text: str):
        if self.hooks is not None:
            prompt_result = self.hooks.run("user_prompt_submit", {"text": text,
                                                                  "session_id": thread.session_id})
            if getattr(prompt_result, "blocked", False):
                thread.emit_event("turn_aborted", reason="user_prompt_blocked")
                return
        thread.emit_event("turn_started")
        thread.emit_event("user_message", text=text)
        steps = 0
        max_steps = int(self.config.get("max_steps", 50))
        max_compactions = max(0, int(self.config.get("max_compactions_per_turn", 1)))
        compactions = 0
        while True:
            steps += 1
            if steps > max_steps:
                thread.emit_event("turn_aborted", reason="max_steps")
                return
            if thread.interrupted:
                thread.clear_interrupt()
                thread.emit_event("turn_aborted", reason="interrupt")
                return
            for steer_text in thread.take_steering():
                thread.emit_event("user_message", text=steer_text)
            if compactions < max_compactions and self._maybe_auto_compact(thread):
                compactions += 1

            messages = self.build_messages(thread)
            schemas = self.pipeline.registry.schemas(
                toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
            thread.emit_event("step_started", step=steps)
            try:
                response = self.provider.complete(messages, schemas, model=self.config.get("model"))
            except Exception as exc:
                thread.emit_event("error", message=f"{type(exc).__name__}: {exc}")
                thread.emit_event("turn_aborted", reason="provider_error")
                return

            calls = list(getattr(response, "tool_calls", None) or [])
            thread.emit_event(
                "assistant_message", text=getattr(response, "text", "") or "",
                tool_calls=[{"id": c.id, "name": c.name, "arguments": c.arguments} for c in calls])
            if not calls:
                reason = "completed"
                if self.hooks is not None:
                    result = self.hooks.run("stop", {"text": getattr(response, "text", "") or "",
                                                     "session_id": thread.session_id})
                    if getattr(result, "blocked", False):
                        reason = "stop_hook"
                thread.emit_event("turn_completed", stop_reason=reason)
                return

            outcomes = self.pipeline.run_round(self.tool_ctx, calls)
            for outcome in outcomes:
                thread.emit_event("tool_result", tool_call_id=outcome.tool_call_id,
                                  name=outcome.name, content=outcome.content,
                                  is_error=outcome.is_error)
            if thread.interrupted:
                thread.clear_interrupt()
                thread.emit_event("turn_aborted", reason="interrupt")
                return

    def build_messages(self, thread) -> list[dict]:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        system = self.prompt_builder.render(self.variables)
        messages = [{"role": "system", "content": system}]
        messages.extend(message.to_dict() for message in history)
        return messages

    # -- compaction -------------------------------------------------------
    def _maybe_auto_compact(self, thread) -> bool:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        tokens = estimate_tokens(history) + len(self.prompt_builder.render(self.variables)) // 4
        if should_compact(tokens, int(self.config.get("context_window", 0)),
                          float(self.config.get("auto_compact_threshold", 0.8))):
            self.do_compact(thread)
            return True
        return False

    def do_compact(self, thread, instructions: str = ""):
        if self.hooks is not None:
            self.hooks.run("pre_compact", {"session_id": thread.session_id})
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        provider = self.compaction_provider if self.compaction_provider is not None else self.provider
        if self.config.get("context_engine") == "staged":
            policy = ContextPolicy.from_config(self.config)
            outcome = staged_compact(history, provider=provider, policy=policy, instructions=instructions)
            summary = outcome.summary or "No prior context."
            event = thread.emit_event(
                "compaction", summary=summary, engine="staged",
                tail=[message.to_dict() for message in outcome.tail],
                summarized_messages=outcome.summarized_messages,
                pruned_tool_results=outcome.pruned_tool_results,
                tokens_before=outcome.tokens_before, tokens_after=outcome.tokens_after,
                merged_previous=outcome.merged_previous, instructions=instructions)
            if self.hooks is not None:
                self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary,
                                                "tokens_before": outcome.tokens_before,
                                                "tokens_after": outcome.tokens_after})
            return event
        result = compact(history, provider=provider, keep_recent=0, instructions=instructions)
        summary = result.summary or "No prior context."
        event = thread.emit_event("compaction", summary=summary,
                                  summarized_messages=result.summarized_messages,
                                  pruned_tool_results=result.pruned_tool_results)
        if self.hooks is not None:
            self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary})
        return event
