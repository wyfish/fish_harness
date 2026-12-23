"""Model providers: scripted mock, echo, and HTTP wire protocols.

``OpenAICompatProvider`` dispatches on ``api_mode``:

* ``chat_completions`` (default) — OpenAI-compatible ``/chat/completions``
* ``responses`` — OpenAI Responses API ``/responses``
* ``anthropic_messages`` — Anthropic Messages API ``/messages``

All three support non-streaming and SSE streaming, tool calls, usage
reporting, bounded retries for 429/5xx (honouring ``Retry-After``) and
image content blocks. Legacy aliases (``codex_responses``, ``openai_chat``)
are normalised by :func:`normalize_api_mode`.
"""
from __future__ import annotations

import base64
import json
import mimetypes
import pathlib
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from .provider_transport import (HttpTransport, ProviderHTTPError, ProviderTransportError,
                                 start_cancel_watch)
from .types import ToolCall

API_MODES = ("chat_completions", "responses", "anthropic_messages")
_API_MODE_ALIASES = {
    "chat_completions": "chat_completions",
    "openai_chat": "chat_completions",
    "openai-compatible": "chat_completions",
    "chat": "chat_completions",
    "responses": "responses",
    "codex_responses": "responses",
    "openai_responses": "responses",
    "anthropic_messages": "anthropic_messages",
    "anthropic": "anthropic_messages",
}
_RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504})
_MAX_IMAGE_BYTES = 8 * 1024 * 1024


def normalize_api_mode(value) -> str:
    key = str(value or "chat_completions").strip().lower()
    if key not in _API_MODE_ALIASES:
        raise ValueError(
            f"unsupported api_mode: {value!r} (supported: {', '.join(API_MODES)})")
    return _API_MODE_ALIASES[key]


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


# ---------------------------------------------------------------------------
# Message / content serialization shared by the HTTP protocols
# ---------------------------------------------------------------------------

def _message_text(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text") or ""))
        return "\n".join(parts)
    return str(content)


def _json_or_raw(text):
    if isinstance(text, dict):
        return text
    if text in (None, ""):
        return {}
    if not isinstance(text, str):
        return {"value": text}
    try:
        value = json.loads(text)
    except ValueError:
        return {"raw": text}
    return value if isinstance(value, dict) else {"value": value}


def _image_source(block: dict):
    """Return ``(media_type, base64_data)`` for an image block, or ``None``."""
    media = str(block.get("media_type") or "").strip()
    path = str(block.get("path") or "").strip()
    if path:
        candidate = pathlib.Path(path).expanduser()
        try:
            if not candidate.is_file():
                return None
            if candidate.stat().st_size <= 0 or candidate.stat().st_size > _MAX_IMAGE_BYTES:
                return None
            raw = candidate.read_bytes()
        except OSError:
            return None
        if not media:
            media = mimetypes.guess_type(str(candidate))[0] or "image/png"
        return media, base64.b64encode(raw).decode("ascii")
    url = str(block.get("url") or "")
    if url.startswith("data:") and ";base64," in url:
        head, data = url.split(";base64,", 1)
        return (media or head[5:] or "image/png"), data
    return None


def _chat_content(content):
    if not isinstance(content, list):
        return content
    out = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            out.append({"type": "text", "text": str(block.get("text") or "")})
        elif block.get("type") == "image":
            source = _image_source(block)
            if source:
                media, data = source
                out.append({"type": "image_url",
                            "image_url": {"url": f"data:{media};base64,{data}"}})
            else:
                out.append({"type": "text", "text": "[image unavailable]"})
    return out


def _call_parts(call: dict) -> tuple[str, str, str]:
    """Extract ``(id, name, raw_arguments_string)`` from a tool-call dict."""
    fn = call.get("function") if isinstance(call.get("function"), dict) else {}
    name = str(call.get("name") or fn.get("name") or "")
    raw = call.get("arguments") if "arguments" in call else fn.get("arguments", {})
    if isinstance(raw, str):
        args = raw
    else:
        args = json.dumps(raw or {}, ensure_ascii=False)
    return str(call.get("id") or ""), name, args


def _chat_messages(messages):
    out = []
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "user")
        item = {"role": role, "content": _chat_content(message.get("content"))}
        if message.get("tool_calls"):
            calls = []
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                call_id, name, args = _call_parts(call)
                calls.append({"id": call_id or f"call_{len(calls)}", "type": "function",
                              "function": {"name": name, "arguments": args}})
            item["tool_calls"] = calls
            if item["content"] in ("", None):
                item["content"] = None
        if message.get("tool_call_id"):
            item["tool_call_id"] = message.get("tool_call_id")
        if message.get("name"):
            item["name"] = message.get("name")
        out.append(item)
    return out


def _responses_content(content):
    if not isinstance(content, list):
        return [{"type": "input_text", "text": _message_text(content)}]
    out = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            out.append({"type": "input_text", "text": str(block.get("text") or "")})
        elif block.get("type") == "image":
            source = _image_source(block)
            if source:
                media, data = source
                out.append({"type": "input_image",
                            "image_url": f"data:{media};base64,{data}"})
            else:
                out.append({"type": "input_text", "text": "[image unavailable]"})
    return out or [{"type": "input_text", "text": ""}]


def _responses_input(messages):
    system_parts = []
    items = []
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "user")
        content = message.get("content")
        if role in ("system", "developer"):
            text = _message_text(content)
            if text:
                system_parts.append(text)
            continue
        if role == "tool":
            items.append({"type": "function_call_output",
                          "call_id": message.get("tool_call_id") or "",
                          "output": _message_text(content)})
            continue
        if role == "assistant":
            text = _message_text(content)
            if text:
                items.append({"role": "assistant",
                              "content": [{"type": "output_text", "text": text}]})
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                call_id, name, args = _call_parts(call)
                items.append({"type": "function_call", "call_id": call_id or f"call_{len(items)}",
                              "name": name, "arguments": args})
            continue
        items.append({"role": "user", "content": _responses_content(content)})
    return "\n\n".join(system_parts), items


def _anthropic_content(content):
    if not isinstance(content, list):
        return _message_text(content)
    out = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            out.append({"type": "text", "text": str(block.get("text") or "")})
        elif block.get("type") == "image":
            source = _image_source(block)
            if source:
                media, data = source
                out.append({"type": "image", "source": {"type": "base64",
                                                         "media_type": media, "data": data}})
            else:
                out.append({"type": "text", "text": "[image unavailable]"})
    return out or [{"type": "text", "text": ""}]


def _anthropic_messages(messages):
    system_parts = []
    out = []
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        role = str(message.get("role") or "user")
        content = message.get("content")
        if role in ("system", "developer"):
            text = _message_text(content)
            if text:
                system_parts.append(text)
            continue
        if role == "assistant":
            blocks = []
            text = _message_text(content)
            if text:
                blocks.append({"type": "text", "text": text})
            for call in message.get("tool_calls") or []:
                if not isinstance(call, dict):
                    continue
                call_id, name, args = _call_parts(call)
                blocks.append({"type": "tool_use", "id": call_id or f"toolu_{len(blocks)}",
                               "name": name, "input": _json_or_raw(args)})
            if blocks:
                out.append({"role": "assistant", "content": blocks})
            continue
        if role == "tool":
            block = {"type": "tool_result", "tool_use_id": message.get("tool_call_id") or "",
                     "content": _message_text(content)}
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append(block)
            else:
                out.append({"role": "user", "content": [block]})
            continue
        content_out = _anthropic_content(content)
        if out and out[-1]["role"] == "user":
            previous = out[-1]["content"]
            previous_list = previous if isinstance(previous, list) else [
                {"type": "text", "text": str(previous)}]
            new_list = content_out if isinstance(content_out, list) else [
                {"type": "text", "text": content_out}]
            out[-1]["content"] = previous_list + new_list
        else:
            out.append({"role": "user", "content": content_out})
    return "\n\n".join(system_parts), out


def to_openai_tools(schemas: list[dict]) -> list[dict]:
    return [{"type": "function",
             "function": {"name": s.get("name", ""),
                          "description": s.get("description", ""),
                          "parameters": s.get("parameters", {"type": "object", "properties": {}})}} 
            for s in schemas]


def _responses_tools(schemas: list[dict]) -> list[dict]:
    return [{"type": "function", "name": s.get("name", ""),
             "description": s.get("description", ""),
             "parameters": s.get("parameters") or {"type": "object", "properties": {}}}
            for s in schemas]


def _anthropic_tools(schemas: list[dict]) -> list[dict]:
    return [{"name": s.get("name", ""), "description": s.get("description", ""),
             "input_schema": s.get("parameters") or {"type": "object", "properties": {}}}
            for s in schemas]


def _responses_usage(usage: dict) -> dict:
    raw = usage if isinstance(usage, dict) else {}
    input_tokens = int(raw.get("input_tokens") or raw.get("prompt_tokens") or 0)
    output_tokens = int(raw.get("output_tokens") or raw.get("completion_tokens") or 0)
    details = raw.get("input_tokens_details") if isinstance(raw.get("input_tokens_details"), dict) else {}
    output_details = (raw.get("output_tokens_details")
                      if isinstance(raw.get("output_tokens_details"), dict) else {})
    return {
        "prompt_tokens": input_tokens,
        "completion_tokens": output_tokens,
        "total_tokens": int(raw.get("total_tokens") or (input_tokens + output_tokens)),
        "prompt_tokens_details": {
            "cached_tokens": int(details.get("cached_tokens") or 0)},
        "completion_tokens_details": {
            "reasoning_tokens": int(output_details.get("reasoning_tokens") or 0)},
    }


def _anthropic_usage(raw) -> dict:
    usage = raw if isinstance(raw, dict) else {}
    prompt = int(usage.get("input_tokens") or 0)
    completion = int(usage.get("output_tokens") or 0)
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion,
        "cache_creation_input_tokens": int(usage.get("cache_creation_input_tokens") or 0),
        "prompt_tokens_details": {
            "cached_tokens": int(usage.get("cache_read_input_tokens") or 0)},
    }


def _extract_responses_output(data: dict) -> tuple[str, list, str]:
    text_parts = []
    calls = []
    for item in (data or {}).get("output") or []:
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "message":
            for block in item.get("content") or []:
                if isinstance(block, dict) and block.get("type") in ("output_text", "text"):
                    text_parts.append(str(block.get("text") or ""))
        elif itype == "function_call":
            call_id = item.get("call_id") or item.get("id") or ""
            calls.append(ToolCall(str(call_id), str(item.get("name") or ""),
                                  _json_or_raw(item.get("arguments") or "{}")))
    return "".join(text_parts), calls, ""


def _parse_responses_response(data: dict) -> ProviderResponse:
    text, calls, _ = _extract_responses_output(data)
    usage = _responses_usage((data or {}).get("usage") or {})
    incomplete = (data or {}).get("incomplete_details") or {}
    reason = incomplete.get("reason") if isinstance(incomplete, dict) else ""
    finish = "length" if reason == "max_output_tokens" else ("tool_calls" if calls else "stop")
    return ProviderResponse(text=text, tool_calls=calls, usage=usage, finish_reason=finish)


def _parse_anthropic_response(data: dict) -> ProviderResponse:
    text_parts = []
    calls = []
    for block in (data or {}).get("content") or []:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "text":
            text_parts.append(str(block.get("text") or ""))
        elif block.get("type") == "tool_use":
            args = block.get("input")
            calls.append(ToolCall(str(block.get("id") or ""), str(block.get("name") or ""),
                                  args if isinstance(args, dict) else _json_or_raw(args)))
    stop = str((data or {}).get("stop_reason") or "")
    finish = {"tool_use": "tool_calls", "max_tokens": "length"}.get(stop, "stop")
    return ProviderResponse(text="".join(text_parts), tool_calls=calls,
                            usage=_anthropic_usage((data or {}).get("usage")),
                            finish_reason=finish)


def _iter_sse_data(response):
    """Yield ``data:`` payload strings from an SSE response (skipping comments)."""
    for raw_line in response:
        line = raw_line.decode("utf-8", errors="replace").strip()
        if not line or line.startswith(":") or line.startswith("event:"):
            continue
        if not line.startswith("data:"):
            continue
        value = line[5:].strip()
        if value == "[DONE]":
            break
        if value:
            yield value


def _raise_stream_error(chunk: dict) -> None:
    """Surface provider SSE error frames instead of silently ending the turn."""
    if not isinstance(chunk, dict):
        return
    err = chunk.get("error")
    if str(chunk.get("type") or "") == "error" or err:
        if isinstance(err, dict):
            message = str(err.get("message") or err.get("code") or err.get("type") or "")
        else:
            message = str(err or chunk.get("message") or "")
        raise RuntimeError(f"provider stream error: {(message or 'unknown error')[:400]}")


def _redact_error_text(text: str) -> str:
    try:
        from .tools import redact
        return redact(text)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
        return text


class OpenAICompatProvider:
    """HTTP provider for chat_completions / responses / anthropic_messages."""

    supports_images = False
    max_images = 0
    supports_native_compaction = False

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "", timeout: int = 120,
                 reasoning_effort: str = "", native_compaction: bool = False,
                 native_compaction_threshold: int | None = None, api_mode: str = "",
                 max_tokens: int | None = None, max_retries: int = 2,
                 retry_backoff: float = 0.5, prompt_cache: bool = False,
                 prompt_cache_key: str = "", proxy: str = "",
                 thinking_budget_tokens: int = 0):
        self.api_mode = normalize_api_mode(api_mode)
        self.base_url = self._normalize_base_url(str(base_url or "").rstrip("/"), self.api_mode)
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.reasoning_effort = str(reasoning_effort or "")
        self.native_compaction = bool(native_compaction)
        self.native_compaction_threshold = (int(native_compaction_threshold)
                                            if native_compaction_threshold else None)
        self.max_tokens = int(max_tokens) if max_tokens else None
        self.max_retries = max(0, int(max_retries if max_retries is not None else 2))
        self.retry_backoff = max(0.0, float(retry_backoff if retry_backoff is not None else 0.5))
        self.supports_native_compaction = bool(native_compaction)
        self.prompt_cache = bool(prompt_cache)
        self.prompt_cache_key = str(prompt_cache_key or "")
        try:
            self.thinking_budget_tokens = int(thinking_budget_tokens or 0)
        except (TypeError, ValueError):
            self.thinking_budget_tokens = 0
        self._transport = HttpTransport(timeout=timeout, proxy=proxy or None)

    @staticmethod
    def _normalize_base_url(url: str, api_mode: str) -> str:
        """Anthropic SDK-style base URLs (``https://api.anthropic.com``) have no
        ``/v1`` suffix, while our request paths are ``/messages`` etc.; add the
        missing prefix when the URL carries no path at all."""
        if api_mode != "anthropic_messages" or not url:
            return url
        try:
            from urllib.parse import urlsplit
            if urlsplit(url).path in ("", "/"):
                return url + "/v1"
        except ValueError:
            return url
        return url

    def close(self) -> None:
        try:
            self._transport.close()
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            pass

    # -- request plumbing -------------------------------------------------
    def _headers(self, accept: str = "application/json") -> dict:
        headers = {"Content-Type": "application/json", "Accept": accept}
        if self.api_mode == "anthropic_messages":
            headers["anthropic-version"] = "2023-06-01"
            if self.api_key:
                headers["x-api-key"] = self.api_key
        elif self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _sleep_before_retry(self, attempt: int, retry_after=None) -> None:
        delay = None
        if retry_after not in (None, ""):
            try:
                delay = max(0.0, float(retry_after))
            except (TypeError, ValueError):
                delay = None
        if delay is None:
            delay = self.retry_backoff * (2 ** attempt)
            if self.retry_backoff > 0:
                delay += random.uniform(0, min(0.25, self.retry_backoff))
        time.sleep(min(60.0, delay))

    def _post_json(self, path: str, payload: dict, headers: dict, cancel_event=None):
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        attempt = 0
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            try:
                raw = self._transport.request_bytes("POST", url, body=data, headers=headers,
                                                    cancel_event=cancel_event)
                return json.loads(raw.decode("utf-8"))
            except ProviderHTTPError as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise RuntimeError("request cancelled")
                if exc.status in _RETRYABLE_STATUS and attempt < self.max_retries:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    self._sleep_before_retry(attempt, retry_after)
                    attempt += 1
                    continue
                body_text = _redact_error_text(str(exc.body or f"HTTP {exc.status}"))[:500]
                raise RuntimeError(
                    f"provider HTTP {exc.status} for {path}: {body_text}") from None
            except (ProviderTransportError, OSError) as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise RuntimeError("request cancelled")
                if attempt < self.max_retries:
                    self._sleep_before_retry(attempt)
                    attempt += 1
                    continue
                raise RuntimeError(f"provider request failed: {_redact_error_text(str(exc))[:400]}") from None

    def _open_stream(self, path: str, payload: dict, headers: dict, cancel_event=None):
        url = f"{self.base_url}{path}"
        data = json.dumps(payload).encode("utf-8")
        attempt = 0
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            try:
                return self._transport.open("POST", url, body=data, headers=headers)
            except ProviderHTTPError as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise RuntimeError("request cancelled")
                if exc.status in _RETRYABLE_STATUS and attempt < self.max_retries:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    self._sleep_before_retry(attempt, retry_after)
                    attempt += 1
                    continue
                body_text = _redact_error_text(str(exc.body or f"HTTP {exc.status}"))[:500]
                raise RuntimeError(
                    f"provider HTTP {exc.status} for {path}: {body_text}") from None
            except (ProviderTransportError, OSError) as exc:
                if cancel_event is not None and cancel_event.is_set():
                    raise RuntimeError("request cancelled")
                if attempt < self.max_retries:
                    self._sleep_before_retry(attempt)
                    attempt += 1
                    continue
                raise RuntimeError(f"provider request failed: {_redact_error_text(str(exc))[:400]}") from None

    def _apply_native_compaction(self, payload: dict) -> dict:
        if (self.api_mode == "chat_completions" and self.native_compaction
                and self.native_compaction_threshold):
            payload["context_management"] = [{
                "type": "compaction",
                "compact_threshold": int(self.native_compaction_threshold),
            }]
        return payload

    def _apply_max_tokens(self, payload: dict) -> dict:
        """Honour configured max_tokens for every api_mode (not only Anthropic)."""
        if self.max_tokens and "max_tokens" not in payload:
            if self.api_mode == "responses":
                payload["max_output_tokens"] = int(self.max_tokens)
            else:
                payload["max_tokens"] = int(self.max_tokens)
        return payload

    def _effort_or_empty(self) -> str:
        effort = str(self.reasoning_effort or "").strip().lower()
        if effort in ("", "default"):
            return ""
        return effort

    # -- complete ---------------------------------------------------------
    def complete(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        if self.api_mode == "responses":
            return self._complete_responses(messages, tools, model, cancel_event=cancel_event)
        if self.api_mode == "anthropic_messages":
            return self._complete_anthropic(messages, tools, model, cancel_event=cancel_event)
        return self._complete_chat(messages, tools, model, cancel_event=cancel_event)

    def _complete_chat(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        payload = {"model": model or self.model, "messages": _chat_messages(messages)}
        self._apply_max_tokens(payload)
        effort = self._effort_or_empty()
        if effort:
            payload["reasoning_effort"] = effort
        if tools:
            payload["tools"] = to_openai_tools(tools)
        self._apply_native_compaction(payload)
        data = self._post_json("/chat/completions", payload, self._headers(),
                               cancel_event=cancel_event)
        choice = (data.get("choices") or [{}])[0] or {}
        message = choice.get("message") or {}
        finish_reason = str(choice.get("finish_reason") or "")
        calls = []
        for item in message.get("tool_calls") or []:
            fn = item.get("function") or {}
            raw = fn.get("arguments", "{}")
            calls.append(ToolCall(item.get("id", ""), fn.get("name", ""),
                                  _json_or_raw(raw)))
        return ProviderResponse(text=message.get("content") or "", tool_calls=calls,
                                usage=dict(data.get("usage") or {}),
                                finish_reason=finish_reason)

    def _complete_responses(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        instructions, items = _responses_input(messages)
        payload = {"model": model or self.model, "input": items}
        self._apply_max_tokens(payload)
        if instructions:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = _responses_tools(tools)
        effort = self._effort_or_empty()
        if effort:
            payload["reasoning"] = {"effort": {"xhigh": "high"}.get(effort, effort)}
        if self.prompt_cache and self.prompt_cache_key:
            payload["prompt_cache_key"] = self.prompt_cache_key
        data = self._post_json("/responses", payload, self._headers(),
                               cancel_event=cancel_event)
        return _parse_responses_response(data)

    def _anthropic_thinking_budget(self) -> int:
        if self.api_mode != "anthropic_messages":
            return 0
        if self.thinking_budget_tokens > 0:
            return max(1024, self.thinking_budget_tokens)
        effort = self._effort_or_empty()
        mapping = {"low": 1024, "medium": 2048, "high": 4096}
        return mapping.get(effort, 0)

    @staticmethod
    def _apply_prompt_cache_breakpoint(messages: list) -> None:
        if not messages:
            return
        last = messages[-1]
        content = last.get("content")
        if isinstance(content, str):
            last["content"] = [{"type": "text", "text": content,
                                "cache_control": {"type": "ephemeral"}}]
        elif isinstance(content, list) and content:
            block = content[-1]
            if isinstance(block, dict):
                patched = dict(block)
                patched["cache_control"] = {"type": "ephemeral"}
                content[-1] = patched

    def _anthropic_body(self, messages, tools, model, stream: bool) -> dict:
        system, converted = _anthropic_messages(messages)
        max_tokens = int(self.max_tokens or 4096)
        body = {"model": model or self.model, "max_tokens": max_tokens,
                "messages": converted}
        if system:
            if self.prompt_cache:
                body["system"] = [{"type": "text", "text": system,
                                   "cache_control": {"type": "ephemeral"}}]
            else:
                body["system"] = system
        if tools:
            tool_defs = _anthropic_tools(tools)
            if self.prompt_cache and tool_defs:
                tool_defs[-1]["cache_control"] = {"type": "ephemeral"}
            body["tools"] = tool_defs
        budget = self._anthropic_thinking_budget()
        if budget:
            # Anthropic requires max_tokens > budget_tokens and no custom temperature.
            body["max_tokens"] = max(max_tokens, budget + 1024)
            body["thinking"] = {"type": "enabled", "budget_tokens": budget}
            body.pop("temperature", None)
        if self.prompt_cache:
            self._apply_prompt_cache_breakpoint(converted)
        if stream:
            body["stream"] = True
        return body

    def _complete_anthropic(self, messages, tools, model=None, cancel_event=None) -> ProviderResponse:
        data = self._post_json("/messages", self._anthropic_body(messages, tools, model, False),
                               self._headers(), cancel_event=cancel_event)
        return _parse_anthropic_response(data)

    # -- complete_stream --------------------------------------------------
    def complete_stream(self, messages, tools, model=None, on_delta=None, on_reasoning=None,
                        cancel_event=None) -> ProviderResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("request cancelled")
        if self.api_mode == "responses":
            return self._stream_responses(messages, tools, model, on_delta, on_reasoning,
                                          cancel_event)
        if self.api_mode == "anthropic_messages":
            return self._stream_anthropic(messages, tools, model, on_delta, on_reasoning,
                                          cancel_event)
        return self._stream_chat(messages, tools, model, on_delta, on_reasoning, cancel_event)

    def _stream_chat(self, messages, tools, model, on_delta, on_reasoning, cancel_event):
        payload = {"model": model or self.model, "messages": _chat_messages(messages),
                   "stream": True, "stream_options": {"include_usage": True}}
        self._apply_max_tokens(payload)
        effort = self._effort_or_empty()
        if effort:
            payload["reasoning_effort"] = effort
        if tools:
            payload["tools"] = to_openai_tools(tools)
        self._apply_native_compaction(payload)
        headers = self._headers(accept="text/event-stream")
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        calls_by_index: dict = {}
        usage: dict = {}
        emitted = False
        finish_reason = ""
        try:
            response = self._open_stream("/chat/completions", payload, headers,
                                         cancel_event=cancel_event)
            start_cancel_watch(cancel_event, response)
            with response:
                for data_str in _iter_sse_data(response):
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError("request cancelled")
                    try:
                        chunk = json.loads(data_str)
                    except ValueError:
                        continue
                    _raise_stream_error(chunk)
                    if isinstance(chunk.get("usage"), dict) and chunk.get("usage"):
                        usage = dict(chunk["usage"])
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    if choices[0].get("finish_reason"):
                        finish_reason = str(choices[0]["finish_reason"])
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
                            idx = max(calls_by_index) if calls_by_index else 0
                        slot = calls_by_index.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                        if item.get("id"):
                            slot["id"] = str(item["id"])
                        fn = item.get("function") or {}
                        if fn.get("name"):
                            slot["name"] += str(fn["name"])
                        if fn.get("arguments"):
                            slot["arguments"] += str(fn["arguments"])
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            if not emitted:
                return self.complete(messages, tools, model=model, cancel_event=cancel_event)
            raise
        calls = []
        for idx in sorted(calls_by_index):
            slot = calls_by_index[idx]
            if not slot["name"]:
                continue
            calls.append(ToolCall(slot["id"] or f"call_{idx}", slot["name"],
                                  _json_or_raw(slot["arguments"] or "{}")))
        if reasoning_parts:
            usage = {**usage, "reasoning_chars": len("".join(reasoning_parts))}
        return ProviderResponse(text="".join(text_parts), tool_calls=calls, usage=usage,
                                finish_reason=finish_reason)

    def _stream_responses(self, messages, tools, model, on_delta, on_reasoning, cancel_event):
        instructions, items = _responses_input(messages)
        payload = {"model": model or self.model, "input": items, "stream": True}
        if instructions:
            payload["instructions"] = instructions
        if tools:
            payload["tools"] = _responses_tools(tools)
        effort = self._effort_or_empty()
        if effort:
            payload["reasoning"] = {"effort": {"xhigh": "high"}.get(effort, effort)}
        if self.prompt_cache and self.prompt_cache_key:
            payload["prompt_cache_key"] = self.prompt_cache_key
        self._apply_max_tokens(payload)
        headers = self._headers(accept="text/event-stream")
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        calls_by_key: dict = {}
        usage: dict = {}
        final_output = None
        finish = ""
        emitted = False
        try:
            response = self._open_stream("/responses", payload, headers,
                                         cancel_event=cancel_event)
            start_cancel_watch(cancel_event, response)
            with response:
                for data_str in _iter_sse_data(response):
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError("request cancelled")
                    try:
                        chunk = json.loads(data_str)
                    except ValueError:
                        continue
                    _raise_stream_error(chunk)
                    ctype = str(chunk.get("type") or "")
                    if isinstance(chunk.get("usage"), dict) and chunk.get("usage"):
                        usage = _responses_usage(chunk["usage"])
                    if ctype == "response.output_text.delta":
                        delta = str(chunk.get("delta") or "")
                        if delta:
                            text_parts.append(delta)
                            emitted = True
                            if on_delta:
                                on_delta(delta)
                    elif ctype in ("response.reasoning_summary_text.delta",
                                   "response.reasoning_text.delta"):
                        delta = str(chunk.get("delta") or "")
                        if delta:
                            reasoning_parts.append(delta)
                            emitted = True
                            if on_reasoning:
                                on_reasoning(delta)
                    elif ctype == "response.output_item.added":
                        item = chunk.get("item") or {}
                        if item.get("type") == "function_call":
                            key = str(item.get("id") or item.get("call_id") or len(calls_by_key))
                            calls_by_key[key] = {"id": item.get("call_id") or key,
                                                 "name": item.get("name") or "",
                                                 "arguments": ""}
                    elif ctype == "response.function_call_arguments.delta":
                        key = str(chunk.get("item_id") or "")
                        slot = calls_by_key.setdefault(key, {"id": key, "name": "", "arguments": ""})
                        slot["arguments"] += str(chunk.get("delta") or "")
                        emitted = True
                    elif ctype == "response.function_call_arguments.done":
                        key = str(chunk.get("item_id") or "")
                        slot = calls_by_key.setdefault(key, {"id": key, "name": "", "arguments": ""})
                        if chunk.get("arguments") is not None:
                            slot["arguments"] = str(chunk.get("arguments") or "")
                    elif ctype == "response.output_item.done":
                        item = chunk.get("item") or {}
                        if item.get("type") == "function_call":
                            key = str(item.get("id") or item.get("call_id") or "")
                            slot = calls_by_key.setdefault(
                                key, {"id": item.get("call_id") or key,
                                      "name": item.get("name") or "", "arguments": ""})
                            slot["id"] = item.get("call_id") or slot["id"]
                            slot["name"] = item.get("name") or slot["name"]
                            if item.get("arguments") is not None:
                                slot["arguments"] = str(item.get("arguments") or "")
                    elif ctype == "response.completed":
                        payload_resp = chunk.get("response") or {}
                        if isinstance(payload_resp, dict):
                            if payload_resp.get("output"):
                                final_output = payload_resp.get("output")
                            if payload_resp.get("usage"):
                                usage = _responses_usage(payload_resp.get("usage") or {})
                            incomplete = payload_resp.get("incomplete_details") or {}
                            if isinstance(incomplete, dict) and incomplete.get("reason") == "max_output_tokens":
                                finish = "length"
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            if not emitted:
                return self.complete(messages, tools, model=model, cancel_event=cancel_event)
            raise
        calls: list = []
        if final_output:
            final_text, calls, _ = _extract_responses_output({"output": final_output})
            if not text_parts and final_text:
                text_parts.append(final_text)
                if on_delta:
                    on_delta(final_text)
        if not calls:
            for key in list(calls_by_key):
                slot = calls_by_key[key]
                if not slot["name"]:
                    continue
                calls.append(ToolCall(slot["id"] or f"call_{len(calls)}", slot["name"],
                                      _json_or_raw(slot["arguments"] or "{}")))
        if reasoning_parts:
            usage = {**usage, "reasoning_chars": len("".join(reasoning_parts))}
        return ProviderResponse(text="".join(text_parts), tool_calls=calls, usage=usage,
                                finish_reason=finish or ("tool_calls" if calls else "stop"))

    def _stream_anthropic(self, messages, tools, model, on_delta, on_reasoning, cancel_event):
        payload = self._anthropic_body(messages, tools, model, True)
        headers = self._headers(accept="text/event-stream")
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        blocks: dict = {}
        usage: dict = {"prompt_tokens": 0, "completion_tokens": 0}
        stop_reason = ""
        emitted = False
        try:
            response = self._open_stream("/messages", payload, headers,
                                         cancel_event=cancel_event)
            start_cancel_watch(cancel_event, response)
            with response:
                for data_str in _iter_sse_data(response):
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError("request cancelled")
                    try:
                        chunk = json.loads(data_str)
                    except ValueError:
                        continue
                    _raise_stream_error(chunk)
                    ctype = str(chunk.get("type") or "")
                    if ctype == "message_start":
                        u = (chunk.get("message") or {}).get("usage") or {}
                        usage["prompt_tokens"] = int(u.get("input_tokens") or 0)
                        usage["cache_creation_input_tokens"] = int(
                            u.get("cache_creation_input_tokens") or 0)
                        usage["prompt_tokens_details"] = {
                            "cached_tokens": int(u.get("cache_read_input_tokens") or 0)}
                    elif ctype == "content_block_start":
                        index = int(chunk.get("index") or 0)
                        block = chunk.get("content_block") or {}
                        if block.get("type") == "tool_use":
                            blocks[index] = {"id": block.get("id") or "",
                                             "name": block.get("name") or "",
                                             "arguments": "", "type": "tool_use"}
                    elif ctype == "content_block_delta":
                        index = int(chunk.get("index") or 0)
                        delta = chunk.get("delta") or {}
                        dtype = delta.get("type")
                        if dtype == "text_delta":
                            text = str(delta.get("text") or "")
                            if text:
                                text_parts.append(text)
                                emitted = True
                                if on_delta:
                                    on_delta(text)
                        elif dtype == "thinking_delta":
                            text = str(delta.get("thinking") or "")
                            if text:
                                reasoning_parts.append(text)
                                emitted = True
                                if on_reasoning:
                                    on_reasoning(text)
                        elif dtype == "input_json_delta":
                            slot = blocks.setdefault(
                                index, {"id": "", "name": "", "arguments": "", "type": "tool_use"})
                            slot["arguments"] += str(delta.get("partial_json") or "")
                            emitted = True
                    elif ctype == "message_delta":
                        delta = chunk.get("delta") or {}
                        if delta.get("stop_reason"):
                            stop_reason = str(delta["stop_reason"])
                        u = chunk.get("usage") or {}
                        if u.get("output_tokens") is not None:
                            usage["completion_tokens"] = int(u.get("output_tokens") or 0)
        except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError, ImportError, TimeoutError, LookupError, UnicodeError, ArithmeticError):
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("request cancelled")
            if not emitted:
                return self.complete(messages, tools, model=model, cancel_event=cancel_event)
            raise
        usage["total_tokens"] = int(usage.get("prompt_tokens") or 0) + int(
            usage.get("completion_tokens") or 0)
        calls = []
        for index in sorted(blocks):
            slot = blocks[index]
            if not slot.get("name"):
                continue
            calls.append(ToolCall(slot["id"] or f"call_{index}", slot["name"],
                                  _json_or_raw(slot["arguments"] or "{}")))
        finish = {"tool_use": "tool_calls", "max_tokens": "length"}.get(stop_reason, "stop")
        if reasoning_parts:
            usage["reasoning_chars"] = len("".join(reasoning_parts))
        return ProviderResponse(text="".join(text_parts), tool_calls=calls, usage=usage,
                                finish_reason=finish)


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
    max_tokens = config.get("max_tokens") or config.get("max_output_tokens")
    try:
        thinking_budget = int(config.get("thinking_budget_tokens") or 0)
    except (TypeError, ValueError):
        thinking_budget = 0
    provider = OpenAICompatProvider(
        spec.base_url, spec.api_key, spec.model, spec.timeout,
        reasoning_effort=effort, native_compaction=native_enabled,
        native_compaction_threshold=(int(native_threshold) if native_threshold else None),
        api_mode=str(getattr(spec, "api_mode", "") or config.get("api_mode") or ""),
        max_tokens=(int(max_tokens) if max_tokens else None),
        max_retries=int(config.get("provider_max_retries", 2) or 0),
        retry_backoff=float(config.get("provider_retry_backoff", 0.5) or 0.0),
        prompt_cache=bool(config.get("prompt_cache", False)),
        prompt_cache_key=str(config.get("prompt_cache_key") or ""),
        proxy=str(config.get("provider_proxy") or config.get("proxy") or ""),
        thinking_budget_tokens=thinking_budget)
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
