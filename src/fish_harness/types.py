"""Shared message / op / event types (OpenAI-compatible serialization)."""
from __future__ import annotations

import json
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict = field(default_factory=dict)


@dataclass
class Message:
    role: str
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None
    seq: int | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        calls = []
        for call in data.get("tool_calls") or []:
            if isinstance(call, ToolCall):
                calls.append(call)
            elif isinstance(call, dict):
                if "function" in call and isinstance(call["function"], dict):
                    fn = call["function"]
                    raw_args = fn.get("arguments") or {}
                    if isinstance(raw_args, str):
                        try:
                            raw_args = json.loads(raw_args)
                        except ValueError:
                            raw_args = {}
                    calls.append(ToolCall(call.get("id", ""), fn.get("name", ""),
                                          raw_args if isinstance(raw_args, dict) else {}))
                else:
                    args = call.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    calls.append(ToolCall(call.get("id", ""), call.get("name", ""),
                                          args if isinstance(args, dict) else {}))
        return cls(role=data.get("role", "user"), content=data.get("content", "") or "",
                   tool_calls=calls, tool_call_id=data.get("tool_call_id"),
                   name=data.get("name"), seq=data.get("seq"))

    def to_dict(self) -> dict:
        if self.role == "tool":
            data = {"role": "tool", "content": self.content,
                    "tool_call_id": self.tool_call_id or "", "name": self.name or ""}
            if self.seq is not None:
                data["seq"] = self.seq
            return data
        data: dict = {"role": self.role, "content": self.content}
        if self.seq is not None:
            data["seq"] = self.seq
        if self.tool_calls:
            data["tool_calls"] = [
                {"id": call.id, "type": "function",
                 "function": {"name": call.name,
                              "arguments": json.dumps(call.arguments, ensure_ascii=False)}}
                for call in self.tool_calls
            ]
        return data


@dataclass
class Event:
    seq: int
    ts: str
    type: str
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"seq": self.seq, "ts": self.ts, "type": self.type, "data": self.data}


@dataclass
class Op:
    """Base submission-queue operation (Codex `Op`)."""


@dataclass
class UserInput(Op):
    text: str


@dataclass
class Steer(Op):
    text: str


@dataclass
class Interrupt(Op):
    pass


@dataclass
class Compact(Op):
    instructions: str = ""
    force: bool = False


@dataclass
class Shutdown(Op):
    pass
