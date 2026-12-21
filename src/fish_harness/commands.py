"""Slash-command registry shared by the CLI REPL and the desktop composer.

Single source of truth for command names, aliases, arguments, descriptions and
the surface that exposes them. The desktop fetches this registry from
``GET /commands`` so its autocomplete and ``/help`` never drift from the CLI.
"""
from __future__ import annotations

from dataclasses import dataclass

SURFACES = ("cli", "desktop")
REASONING_LEVELS = ("default", "none", "minimal", "low", "medium", "high", "xhigh")


@dataclass(frozen=True)
class SlashCommand:
    name: str
    description: str
    args: str = ""
    aliases: tuple[str, ...] = ()
    surfaces: tuple[str, ...] = SURFACES

    @property
    def usage(self) -> str:
        return f"{self.name} {self.args}".strip()

    def to_dict(self) -> dict:
        return {"name": self.name, "aliases": list(self.aliases), "args": self.args,
                "description": self.description, "surfaces": list(self.surfaces),
                "usage": self.usage}


COMMANDS: tuple[SlashCommand, ...] = (
    SlashCommand("/help", "显示可用命令"),
    SlashCommand("/new", "新建对话", aliases=("/reset",)),
    SlashCommand("/compact", "压缩上下文", args="[聚焦指令]"),
    SlashCommand("/title", "查看或设置会话标题", args="[标题]"),
    SlashCommand("/fork", "分叉当前会话", aliases=("/branch",)),
    SlashCommand("/skills", "列出或搜索技能", args="[关键词]"),
    SlashCommand("/model", "查看或设置模型", args="[模型名]"),
    SlashCommand("/reasoning", "查看或设置推理强度", args="[default|none|minimal|low|medium|high|xhigh]"),
    SlashCommand("/status", "显示当前会话状态"),
    SlashCommand("/usage", "显示上下文与用量"),
    SlashCommand("/export", "导出当前会话为 Markdown"),
    SlashCommand("/side", "打开侧栏对话", surfaces=("desktop",)),
    SlashCommand("/quit", "退出", aliases=("/exit", "/q"), surfaces=("cli",)),
)


def for_surface(surface: str) -> list[SlashCommand]:
    return [command for command in COMMANDS if surface in command.surfaces]


def resolve(token: str, surface: str | None = None) -> SlashCommand | None:
    token = str(token or "").strip().lower()
    if not token.startswith("/"):
        return None
    for command in COMMANDS:
        if surface is not None and surface not in command.surfaces:
            continue
        if token == command.name or token in command.aliases:
            return command
    return None


def parse(line: str, surface: str | None = None) -> tuple[SlashCommand | None, str]:
    text = str(line or "").strip()
    if not text.startswith("/"):
        return None, ""
    parts = text.split(None, 1)
    command = resolve(parts[0], surface=surface)
    if command is None:
        return None, ""
    return command, (parts[1].strip() if len(parts) > 1 else "")


def help_lines(surface: str) -> list[str]:
    rows = []
    for command in for_surface(surface):
        names = " / ".join((command.name, *command.aliases))
        usage = f"{names} {command.args}".strip()
        rows.append(f"{usage}    {command.description}")
    return rows


def help_text(surface: str) -> str:
    return "\n".join(help_lines(surface))


def payload(surface: str | None = None) -> dict:
    rows = [command.to_dict() for command in COMMANDS
            if surface is None or surface in command.surfaces]
    return {"commands": rows, "reasoning_levels": list(REASONING_LEVELS),
            "surface": surface or "all"}
