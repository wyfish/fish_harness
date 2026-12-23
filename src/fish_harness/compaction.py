"""Context compaction: prune old tool outputs, summarize older history.

Emits a ``compaction`` record so the session log stays the single truth
(DeepSeek/Hermes two-stage compaction, Claude Code ``compact_boundary``).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class CompactionResult:
    summary: str = ""
    kept: list = field(default_factory=list)
    pruned_tool_results: int = 0
    summarized_messages: int = 0
    boundary: bool = False


def estimate_tokens(messages) -> int:
    """Deterministic token estimate (CJK-aware, includes tool-call arguments)."""
    try:
        from .context_meter import estimate_text_tokens as _est
    except Exception:  # pragma: no cover - defensive
        def _est(text):
            return max(1, len(str(text or "")) // 4)
    total = 0
    for message in messages:
        total += max(1, _est(message.content)) + 4
        for call in message.tool_calls:
            total += _est(json.dumps(call.arguments, ensure_ascii=False) + call.name)
        if isinstance(getattr(message, "content", None), list):
            for block in message.content:
                if isinstance(block, dict) and block.get("type") == "image":
                    total += 765
    return total


def should_compact(tokens: int, context_window: int, threshold: float = 0.8) -> bool:
    if not context_window or context_window <= 0:
        return False
    return tokens >= context_window * threshold


def compact(messages, provider=None, keep_recent: int = 4, instructions: str = "") -> CompactionResult:
    messages = list(messages)
    if keep_recent <= 0:
        older, kept = messages, []
    else:
        if len(messages) <= keep_recent:
            return CompactionResult("", messages, 0, 0, False)
        older, kept = messages[:-keep_recent], messages[-keep_recent:]
    if not older:
        return CompactionResult("", kept, 0, 0, False)

    rendered, pruned = [], 0
    for message in older:
        content = message.content
        if message.role == "tool" and len(content) > 200:
            content = "[pruned tool output]"
            pruned += 1
        if message.role == "assistant" and message.tool_calls:
            calls = ", ".join(f"{c.name}({json.dumps(c.arguments, ensure_ascii=False)})"
                              for c in message.tool_calls)
            rendered.append(f"assistant -> {calls} {content}".strip())
        else:
            rendered.append(f"{message.role}: {content}")
    transcript = "\n".join(rendered)

    summary = ""
    if provider is not None:
        try:
            response = provider.complete([
                {"role": "system", "content": "Summarize the conversation so far. Keep decisions, "
                                              "facts, file paths, and open tasks. Be concise."},
                {"role": "user", "content": transcript[:24000]},
            ], [])
            summary = (getattr(response, "text", "") or "").strip()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            summary = ""
    if not summary:
        summary = "Summary of earlier conversation:\n" + transcript[:2000]
    if instructions:
        summary = f"{summary}\n[{instructions}]"
    return CompactionResult(summary=summary, kept=list(kept), pruned_tool_results=pruned,
                            summarized_messages=len(older), boundary=True)
