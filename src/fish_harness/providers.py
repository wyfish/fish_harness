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


def _coerce(item) -> ProviderResponse:
    if item is None:
        return ProviderResponse()
    if isinstance(item, ProviderResponse):
        return item
    if isinstance(item, dict):
        return ProviderResponse(text=item.get("text", "") or "",
                                tool_calls=list(item.get("tool_calls") or []),
                                usage=dict(item.get("usage") or {}))
    raise TypeError(f"unsupported mock script item: {type(item)!r}")


class MockProvider:
    """Deterministic offline provider: list of responses or a callable script."""

    def __init__(self, script=None):
        self.script = script if script is not None else []
        self._index = 0
        self.calls: list[dict] = []

    @property
    def exhausted(self) -> bool:
        return not callable(self.script) and self._index >= len(self.script)

    def complete(self, messages, tools, model=None) -> ProviderResponse:
        self.calls.append({"messages": messages, "tools": tools, "model": model})
        if callable(self.script):
            return _coerce(self.script(messages, tools))
        if self._index >= len(self.script):
            raise RuntimeError("MockProvider script exhausted")
        item = self.script[self._index]
        self._index += 1
        return _coerce(item)


class EchoProvider:
    """Smoke-test provider: echoes the last user message."""

    def complete(self, messages, tools, model=None) -> ProviderResponse:
        last = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                last = message.get("content", "")
                break
        return ProviderResponse(text=f"echo: {last}")


class OpenAICompatProvider:
    """Minimal OpenAI-compatible /chat/completions client (stdlib only)."""

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: int = 120,
                 reasoning_effort: str = ""):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.reasoning_effort = str(reasoning_effort or "")

    def complete(self, messages, tools, model=None) -> ProviderResponse:
        payload = {"model": model or self.model, "messages": messages}
        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
        if tools:
            payload["tools"] = to_openai_tools(tools)
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        message = (data.get("choices") or [{}])[0].get("message") or {}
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
                                usage=dict(data.get("usage") or {}))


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
    return OpenAICompatProvider(spec.base_url, spec.api_key, spec.model, spec.timeout,
                                reasoning_effort=effort)


def make_provider(config: dict):
    from . import models

    chain = (config or {}).get("fallback_providers") or []
    if chain:
        return models.build_provider_chain(config)
    return build_single_provider(config)
