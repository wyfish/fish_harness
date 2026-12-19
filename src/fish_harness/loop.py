"""Agent loop: condition-driven turn/step execution over a Thread.

Synthesizes Codex's condition-driven single loop, Claude Code's
gather/act/verify cycle (driven by tool calls) and Hermes' cache-stable
system prompt. Ops are drained from the Thread submission queue; every step
may inject steering, auto-compact and run hooks.

r5 additions: context warnings, manual/staged compaction with focus
instructions and compact_instructions, thrash guard, provider context-overflow
recovery compaction, and prompt rebuild at compaction boundaries.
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

_OVERFLOW_MARKERS = (
    "context length", "context_length", "maximum context", "context window",
    "too many tokens", "token limit", "tokens exceed", "context size",
    "prompt is too long", "input is too long", "reduce the length", "exceeds the context",
)


def is_context_overflow(text: str) -> bool:
    lowered = str(text or "").lower()
    return any(marker in lowered for marker in _OVERFLOW_MARKERS)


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
        self._last_compaction_thrashed = False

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
                    self.do_compact(thread, op.instructions, force=bool(getattr(op, "force", False)))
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
        max_overflow_retries = max(0, int(self.config.get("overflow_recovery_retries", 1)))
        compactions = 0
        overflow_retries = 0
        self._last_compaction_thrashed = False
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
            if (compactions < max_compactions and not self._last_compaction_thrashed
                    and self._maybe_auto_compact(thread)):
                compactions += 1
            self._check_context_warning(thread)

            messages = self.build_messages(thread)
            schemas = self.pipeline.registry.schemas(
                toolsets=self.config.get("toolsets"), denied=self.config.get("denied_tools"))
            thread.emit_event("step_started", step=steps)
            try:
                if self.config.get("stream_responses") and hasattr(self.provider, "complete_stream"):
                    def _on_delta(delta):
                        if delta:
                            thread.emit_event("assistant_delta", text=str(delta))

                    def _on_reasoning(delta):
                        if delta:
                            thread.emit_event("reasoning_delta", text=str(delta))

                    response = self.provider.complete_stream(
                        messages, schemas, model=self.config.get("model"),
                        on_delta=_on_delta, on_reasoning=_on_reasoning)
                else:
                    response = self.provider.complete(messages, schemas, model=self.config.get("model"))
            except Exception as exc:
                error_text = f"{type(exc).__name__}: {exc}"
                if (self.config.get("context_engine") == "staged"
                        and overflow_retries < max_overflow_retries
                        and is_context_overflow(error_text)):
                    overflow_retries += 1
                    thread.emit_event("context_overflow_recovery", error=error_text[:300])
                    self.do_compact(thread, instructions="provider reported context overflow; "
                                                         "compact aggressively")
                    continue
                thread.emit_event("error", message=error_text)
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

    def _current_tokens(self, thread) -> int:
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        return estimate_tokens(history) + len(self.prompt_builder.render(self.variables)) // 4

    def _check_context_warning(self, thread) -> None:
        thresholds = self.config.get("context_warning_thresholds") or []
        if not thresholds:
            return
        window = ContextPolicy.from_config(self.config).context_window
        if window <= 0:
            return
        tokens = self._current_tokens(thread)
        ratio = tokens / window
        hit = getattr(thread, "_context_warning_hits", None)
        if hit is None:
            hit = set()
            try:
                setattr(thread, "_context_warning_hits", hit)
            except Exception:
                return
        for threshold in thresholds:
            try:
                value = float(threshold)
            except (TypeError, ValueError):
                continue
            if ratio >= value and value not in hit:
                hit.add(value)
                thread.emit_event("context_warning", threshold=value, ratio=round(ratio, 4),
                                  tokens=tokens, context_window=window)

    # -- compaction -------------------------------------------------------
    def _maybe_auto_compact(self, thread) -> bool:
        window = ContextPolicy.from_config(self.config).context_window
        tokens = self._current_tokens(thread)
        if should_compact(tokens, window, float(self.config.get("auto_compact_threshold", 0.8))):
            self.do_compact(thread)
            return True
        return False

    def _merged_instructions(self, instructions: str) -> str:
        base = str(instructions or "").strip()
        configured = str(self.config.get("compact_instructions") or "").strip()
        if configured and configured not in base:
            return (base + "\n" if base else "") + configured
        return base

    def do_compact(self, thread, instructions: str = "", force: bool = False):
        instructions = self._merged_instructions(instructions)
        if self.hooks is not None:
            self.hooks.run("pre_compact", {"session_id": thread.session_id})
        history = thread.log.messages() if getattr(thread, "log", None) is not None else []
        provider = self.compaction_provider if self.compaction_provider is not None else self.provider
        if self.config.get("context_engine") == "staged":
            policy = ContextPolicy.from_config(self.config)
            tail_override = None
            if force:
                before = estimate_tokens(history)
                ratio = float(self.config.get("compact_force_tail_ratio", 0.3) or 0.3)
                tail_override = max(32, int(before * ratio))
            outcome = staged_compact(history, provider=provider, policy=policy,
                                     instructions=instructions, tail_override_tokens=tail_override)
            summary = outcome.summary or "No prior context."
            reduction = (1.0 - (outcome.tokens_after / outcome.tokens_before)
                         if outcome.tokens_before else 0.0)
            min_reduction = float(self.config.get("compaction_min_reduction",
                                                  policy.min_reduction))
            thrashed = bool(outcome.boundary and outcome.tokens_before > 0
                            and reduction < min_reduction)
            self._last_compaction_thrashed = thrashed
            event = thread.emit_event(
                "compaction", summary=summary, engine="staged",
                tail=[message.to_dict() for message in outcome.tail],
                summarized_messages=outcome.summarized_messages,
                pruned_tool_results=outcome.pruned_tool_results,
                tokens_before=outcome.tokens_before, tokens_after=outcome.tokens_after,
                merged_previous=outcome.merged_previous, instructions=instructions,
                forgotten_seqs=list(outcome.forgotten_seqs),
                reduction=round(reduction, 4), thrashed=thrashed)
            if thrashed:
                thread.emit_event("compaction_thrashed", reason="insufficient_reduction",
                                  tokens_before=outcome.tokens_before,
                                  tokens_after=outcome.tokens_after,
                                  reduction=round(reduction, 4))
            if hasattr(self.prompt_builder, "rebuild"):
                try:
                    self.prompt_builder.rebuild()
                except Exception:
                    pass
            if self.hooks is not None:
                self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary,
                                                "tokens_before": outcome.tokens_before,
                                                "tokens_after": outcome.tokens_after})
            return event
        result = compact(history, provider=provider, keep_recent=0, instructions=instructions)
        summary = result.summary or "No prior context."
        event = thread.emit_event("compaction", summary=summary,
                                  summarized_messages=result.summarized_messages,
                                  pruned_tool_results=result.pruned_tool_results,
                                  instructions=instructions)
        if hasattr(self.prompt_builder, "rebuild"):
            try:
                self.prompt_builder.rebuild()
            except Exception:
                pass
        if self.hooks is not None:
            self.hooks.run("post_compact", {"session_id": thread.session_id, "summary": summary})
        return event
