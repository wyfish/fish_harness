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
    cjk = 0
    ascii_chars = 0
    other = 0
    for ch in text:
        code = ord(ch)
        if code < 128:
            ascii_chars += 1
        elif (0x2E80 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF
              or 0xFF00 <= code <= 0xFFEF or 0x20000 <= code <= 0x2FA1F):
            cjk += 1
        else:
            other += 1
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
             hashlib.sha256(str(prompt_text or "").encode("utf-8")).hexdigest()[:16],
             hashlib.sha256(json.dumps(tools or [], ensure_ascii=False, sort_keys=True,
                                       default=str).encode("utf-8")).hexdigest()[:16],
             str(len(history or []))]
    for message in history or []:
        content = message.get("content") if isinstance(message, dict) else getattr(message, "content", "")
        blob = json.dumps(content, ensure_ascii=False, sort_keys=True, default=str)
        parts.append(hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16])
        calls = getattr(message, "tool_calls", None) or []
        if calls:
            parts.append(hashlib.sha256(
                json.dumps(calls, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()[:16])
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


def _message_content_tokens(content, default_image_tokens: int) -> tuple[int, int]:
    """Return (text_tokens, image_tokens) for a message content value."""
    if isinstance(content, str):
        return estimate_text_tokens(content), 0
    if isinstance(content, list):
        text_tokens = 0
        image_tokens = 0
        for block in content:
            if isinstance(block, dict):
                if block.get("type") == "image":
                    image_tokens += int(block.get("tokens") or default_image_tokens)
                elif block.get("type") == "text":
                    text_tokens += estimate_text_tokens(block.get("text") or "")
                else:
                    text_tokens += estimate_dict_tokens(block)
            else:
                text_tokens += estimate_text_tokens(str(block))
        return text_tokens, image_tokens
    if content is None:
        return 0, 0
    return estimate_dict_tokens(content), 0


class ContextMeter:
    def __init__(self, config: dict | None = None):
        config = config or {}
        self.config = dict(config)
        self.context_window = int(config.get("context_window") or 128000)
        calibrations = config.get("meter_calibrations") or config.get("context_meter_calibrations") or {}
        self.calibrations = ({str(k): v for k, v in calibrations.items()}
                             if isinstance(calibrations, dict) else {})
        self.default_calibration = config.get("meter_calibration_factor")
        try:
            threshold = float(config.get("auto_compact_threshold", 0.8))
        except (TypeError, ValueError):
            threshold = 0.8
        self.threshold = max(0.01, min(1.0, threshold))

    def calibration_factor(self, model: str = "") -> float:
        value = None
        if model and model in self.calibrations:
            value = self.calibrations.get(model)
        elif self.default_calibration is not None:
            value = self.default_calibration
        if value is None:
            return 1.0
        try:
            factor = float(value)
        except (TypeError, ValueError):
            return 1.0
        if factor <= 0:
            return 1.0
        return max(0.75, min(1.33, factor))

    def measure(self, history, *, prompt_text: str = "", tools=None, usage: dict | None = None,
                provider: str = "", model: str = "", envelope: str = "",
                previous_envelope: str = "") -> dict:
        history = list(history or [])
        system_tokens = estimate_text_tokens(prompt_text)
        tool_tokens = estimate_dict_tokens(tools) if tools else 0
        default_image_tokens = int(self.config.get("image_tokens_default", 765) or 765)
        history_tokens = 0
        image_tokens = 0
        for message in history:
            content = (message.get("content") if isinstance(message, dict)
                       else getattr(message, "content", None))
            text_tokens, block_images = _message_content_tokens(content, default_image_tokens)
            calls = (message.get("tool_calls") if isinstance(message, dict)
                     else getattr(message, "tool_calls", None)) or []
            calls_tokens = estimate_dict_tokens(calls) if calls else 0
            history_tokens += text_tokens + 4 + calls_tokens
            image_tokens += block_images
        history_tokens += image_tokens
        factor = self.calibration_factor(model)
        if factor != 1.0:
            system_tokens = int(round(system_tokens * factor))
            tool_tokens = int(round(tool_tokens * factor))
            history_tokens = int(round(history_tokens * factor))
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
            delta = surface - estimate_at  # signed: shrink reduces the anchor too
            current = max(0, anchored + delta)
            source = "provider"
        elif factor != 1.0:
            source = "calibrated"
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
                       "total": system_tokens + tool_tokens + history_tokens,
                       "calibration": factor},
            envelope=current_envelope,
        ).to_dict()
