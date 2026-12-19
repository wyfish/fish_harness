"""Unified context measurement (Phase 2).

One deterministic meter prices system prompt, tool schemas and history blocks;
provider-reported usage is reused only for the same request envelope, with a
positive growth delta since the measurement anchor.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field


def estimate_text_tokens(text: str) -> int:
    """Deterministic heuristic: ASCII ~4 chars/token; CJK ~1.8 chars/token."""
    text = str(text or "")
    if not text:
        return 0
    cjk = sum(1 for ch in text if ord(ch) >= 0x2E80)
    ascii_chars = len(text) - cjk
    other = max(0, len(text) - cjk - ascii_chars)
    tokens = ascii_chars / 4.0 + cjk / 1.8 + other / 3.0
    return max(1, int(math.ceil(tokens)))


def image_blocks_tokens(history, default_image_tokens: int = 765) -> int:
    total = 0
    for message in history or []:
        content = (message.get("content") if isinstance(message, dict)
                   else getattr(message, "content", None))
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") == "image":
                    total += int(block.get("tokens") or default_image_tokens)
    return total


def estimate_dict_tokens(value) -> int:
    try:
        return estimate_text_tokens(json.dumps(value, ensure_ascii=False, sort_keys=True))
    except (TypeError, ValueError):
        return estimate_text_tokens(str(value))


@dataclass
class Measurement:
    current_tokens: int
    surface_tokens: int
    context_window: int
    threshold_tokens: int
    remaining_tokens: int
    ratio: float
    source: str = "estimate"
    breakdown: dict = field(default_factory=dict)
    envelope: str = ""

    def to_dict(self) -> dict:
        return {
            "current_tokens": self.current_tokens,
            "surface_tokens": self.surface_tokens,
            "context_window": self.context_window,
            "threshold_tokens": self.threshold_tokens,
            "remaining_tokens": self.remaining_tokens,
            "ratio": self.ratio,
            "source": self.source,
            "breakdown": dict(self.breakdown),
            "envelope": self.envelope,
        }


def envelope_fingerprint(provider: str = "", model: str = "", prompt_text: str = "",
                         tools=None, history=None) -> str:
    parts = [str(provider or ""), str(model or ""),
             str(estimate_text_tokens(prompt_text)),
             str(estimate_dict_tokens(tools or [])),
             str(len(history or []))]
    for message in history or []:
        content = getattr(message, "content", "")
        parts.append(str(len(content or "")))
        calls = getattr(message, "tool_calls", None) or []
        if calls:
            parts.append(str(len(calls)))
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


class ContextMeter:
    def __init__(self, config: dict | None = None):
        config = config or {}
        self.config = dict(config)
        self.context_window = int(config.get("context_window") or 128000)
        try:
            threshold = float(config.get("auto_compact_threshold", 0.8))
        except (TypeError, ValueError):
            threshold = 0.8
        self.threshold = max(0.01, min(1.0, threshold))

    def measure(self, history, *, prompt_text: str = "", tools=None, usage: dict | None = None,
                provider: str = "", model: str = "", envelope: str = "",
                previous_envelope: str = "") -> dict:
        history = list(history or [])
        system_tokens = estimate_text_tokens(prompt_text)
        tool_tokens = estimate_dict_tokens(tools) if tools else 0
        history_tokens = sum(estimate_text_tokens(
                                 getattr(m, "content", "") if not isinstance(
                                     getattr(m, "content", None), list) else "")
                             + 4 + estimate_dict_tokens(getattr(m, "tool_calls", None) or [])
                             for m in history)
        image_tokens = image_blocks_tokens(
            history, int(self.config.get("image_tokens_default", 765) or 765))
        history_tokens += image_tokens
        surface = system_tokens + tool_tokens + history_tokens
        current_envelope = envelope or envelope_fingerprint(
            provider, model, prompt_text, tools, history)
        usage = usage if isinstance(usage, dict) else {}
        source = "estimate"
        current = surface
        if (str(usage.get("source") or "") == "provider"
                and int(usage.get("prompt_tokens") or 0) > 0
                and (not previous_envelope or previous_envelope == current_envelope)):
            anchored = int(usage.get("prompt_tokens") or 0)
            estimate_at = int(usage.get("estimate_at_response") or 0)
            delta = max(0, surface - estimate_at)
            current = anchored + delta
            source = "provider"
        window = self.context_window
        threshold_tokens = int(window * self.threshold)
        return Measurement(
            current_tokens=int(current),
            surface_tokens=int(surface),
            context_window=window,
            threshold_tokens=threshold_tokens,
            remaining_tokens=max(0, int(window - current)),
            ratio=round(current / window, 4) if window else 0.0,
            source=source,
            breakdown={"system": system_tokens, "tools": tool_tokens,
                       "history": history_tokens, "images": image_tokens,
                       "total": system_tokens + tool_tokens + history_tokens},
            envelope=current_envelope,
        ).to_dict()
