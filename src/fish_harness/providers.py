"""Model providers: scripted mock, echo, and OpenAI-compatible HTTP."""
from __future__ import annotations

import json
import os
import urllib.request
from dataclasses import dataclass, field

from .types import ToolCall


@dataclass
class ProviderResponse:
    text: str = ""
    tool_calls: list = field(default_factory=list)
    usage: dict = field(default_factory=dict)
    finish_reason: str = ""


def _coerce(item) -> ProviderResponse:
    if item is None:
        return ProviderResponse()
    if isinstance(item, ProviderResponse):
        return item
    if isinstance(item, dict):
        return ProviderResponse(text=item.get("text", "") or "",
                                tool_calls=list(item.get("tool_calls") or []),
                                usage=dict(item.get("usage") or {}),
                                finish_reason=str(item.get("finish_reason") or ""))
    raise TypeError(f"unsupported mock script item: {type(item)!r}")


class MockProvider:
    supports_images = False
    max_images = 0
    supports_native_compaction = False
    """Deterministic offline provider: list of responses or a callable script."""

    def __init__(self, script=None):
        self.script = script if script is not None else []
        self._index = 0
        self.calls: list[dict] = []

    @property
    def exhausted(self) -> bool:
        return not callable(self.script) and self._index >= len(self.script)

    def complete(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        self.calls.append({"messages": messages, "tools": tools, "model": model})
        if callable(self.script):
            return _coerce(self.script(messages, tools))
        if self._index >= len(self.script):
            raise RuntimeError("MockProvider script exhausted")
        item = self.script[self._index]
        self._index += 1
        return _coerce(item)

    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None,
                        cancel_event=None) -> ProviderResponse:
        response = self.complete(messages, tools, model=model, cancel_event=cancel_event)
        if on_delta and response.text:
            step = max(1, len(response.text) // 4)
            for i in range(0, len(response.text), step):
                on_delta(response.text[i:i + step])
        return response


class EchoProvider:
    supports_images = False
    max_images = 0
    supports_native_compaction = False
    """Smoke-test provider: echoes the last user message."""

    def complete(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        last = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                last = message.get("content", "")
                break
        return ProviderResponse(text=f"echo: {last}")

    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None,
                        cancel_event=None) -> ProviderResponse:
        response = self.complete(messages, tools, model=model, cancel_event=cancel_event)
        if on_delta and response.text:
            step = max(1, len(response.text) // 4)
            for i in range(0, len(response.text), step):
                on_delta(response.text[i:i + step])
        return response


class OpenAICompatProvider:
    supports_images = False
    max_images = 0
    supports_native_compaction = False
    """Minimal OpenAI-compatible /chat/completions client (stdlib only)."""

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: int = 120,
                 reasoning_effort: str = "", native_compaction: bool = False,
                 native_compaction_threshold: int | None = None, api_mode: str = ""):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.reasoning_effort = str(reasoning_effort or "")
        self.native_compaction = bool(native_compaction)
        self.native_compaction_threshold = (int(native_compaction_threshold)
                                            if native_compaction_threshold else None)
        self.api_mode = str(api_mode or "")
        self.supports_native_compaction = bool(native_compaction)

    def _apply_native_compaction(self, payload: dict) -> dict:
        if self.native_compaction and self.native_compaction_threshold:
            payload["context_management"] = [{
                "type": "compaction",
                "compact_threshold": int(self.native_compaction_threshold),
            }]
        return payload

    def complete(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        payload = {"model": model or self.model, "messages": messages}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if tools:
            payload["tools"] = to_openai_tools(tools)
        self._apply_native_compaction(payload)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        choice = (data.get("choices") or [{}])[0] or {}
        message = choice.get("message") or {}
        finish_reason = str(choice.get("finish_reason") or "")
        calls = []
        for item in message.get("tool_calls") or []:
            fn = item.get("function") or {}
            raw = fn.get("arguments", "{}")
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else (raw or {})
            except ValueError:
                arguments = {}
            calls.append(ToolCall(item.get("id", ""), fn.get("name", ""), arguments))
        return ProviderResponse(text=message.get("content") or "", tool_calls=calls,
                                usage=dict(data.get("usage") or {}),
                                finish_reason=finish_reason)

    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None,
                        cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        payload = {"model": model or self.model, "messages": messages, "stream": True}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if tools:
            payload["tools"] = to_openai_tools(tools)
        self._apply_native_compaction(payload)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        calls_by_index: dict = {}
        usage: dict = {}
        emitted = False
        finish_reason = ""
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                for raw_line in response:
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError("request cancelled")
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except ValueError:
                        continue
                    if isinstance(chunk.get("usage"), dict) and chunk.get("usage"):
                        usage = dict(chunk["usage"])
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    if choices[0].get("finish_reason"):
                        finish_reason = str(choices[0].get("finish_reason"))
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        text_parts.append(str(content))
                        emitted = True
                        if on_delta:
                            on_delta(str(content))
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                    if reasoning:
                        reasoning_parts.append(str(reasoning))
                        emitted = True
                        if on_reasoning:
                            on_reasoning(str(reasoning))
                    for item in delta.get("tool_calls") or []:
                        emitted = True
                        idx = item.get("index")
                        if idx is None:
                            # Some OpenAI-compatible gateways omit index: continuation
                            # fragments belong to the most recent slot.
                            idx = max(calls_by_index) if calls_by_index else 0
                        slot = calls_by_index.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                        if item.get("id"):
                            slot["id"] = str(item["id"])
                        fn = item.get("function") or {}
                        if fn.get("name"):
                            slot["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            slot["arguments"] += str(fn["arguments"])
        except Exception:
            if not emitted:
                return self.complete(messages, tools, model=model, cancel_event=cancel_event)
            raise
        calls = []
        for idx in sorted(calls_by_index):
            slot = calls_by_index[idx]
            if not slot["name"]:
                continue
            raw = slot["arguments"] or "{}"
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else (raw or {})
            except ValueError:
                arguments = {"raw": raw}
            calls.append(ToolCall(slot["id"] or f"call_{idx}", slot["name"], arguments))
        text = "".join(text_parts)
        if reasoning_parts:
            # Keep reasoning visible to callers through usage metadata without changing message text.
            usage = {**usage, "reasoning_chars": len("".join(reasoning_parts))}
        return ProviderResponse(text=text, tool_calls=calls, usage=usage,
                                finish_reason=finish_reason)


def to_openai_tools(schemas: list[dict]) -> list[dict]:
    return [{"type": "function",
             "function": {"name": s.get("name", ""),
                          "description": s.get("description", ""),
                          "parameters": s.get("parameters", {"type": "object", "properties": {}})}}
            for s in schemas]


def build_single_provider(config: dict, env=None):
    """Build one concrete provider (mock/echo/custom/openai-compatible)."""
    from . import models

    kind = str(config.get("provider", "mock"))
    if kind == "mock":
        return MockProvider(config.get("mock_script", []))
    if kind == "echo":
        return EchoProvider()
    spec = models.resolve_provider(config, env=env)
    effort = str(config.get("reasoning_effort") or "")
    native_enabled = bool(config.get("native_compaction", False))
    native_threshold = config.get("native_compaction_threshold")
    provider = OpenAICompatProvider(
        spec.base_url, spec.api_key, spec.model, spec.timeout,
        reasoning_effort=effort, native_compaction=native_enabled,
        native_compaction_threshold=(int(native_threshold) if native_threshold else None),
        api_mode=str(getattr(spec, "api_mode", "") or config.get("api_mode") or ""))
    provider.supports_images = bool(config.get("provider_supports_images", False))
    try:
        provider.max_images = int(config.get("provider_max_images", 0) or 0)
    except (TypeError, ValueError):
        provider.max_images = 0
    return provider


def make_provider(config: dict):
    from . import models

    chain = (config or {}).get("fallback_providers") or []
    if chain:
        return models.build_provider_chain(config)
    return build_single_provider(config)
