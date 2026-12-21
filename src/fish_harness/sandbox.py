"""OS-level sandboxing: macOS Seatbelt profile generation (Codex model).

On macOS we wrap commands with ``/usr/bin/sandbox-exec`` and a profile that
starts from ``(deny default)``: reads are allowed broadly (toolchains need
system libraries), writes are restricted to the declared writable subpaths,
and network is denied unless explicitly allowed. Other platforms degrade
explicitly (the command still runs under the rule/permission gates, with
``enforced=False`` reported back so callers can surface the missing OS layer).
"""
from __future__ import annotations

import platform
import pathlib
from dataclasses import dataclass, field


@dataclass
class SandboxPolicy:
    writable: list = field(default_factory=list)
    readable: list = field(default_factory=list)
    allow_network: bool = False
    denied_reads: list = field(default_factory=list)


def platform_name() -> str:
    return platform.system().lower()


def _sbpl_escape(path: str) -> str:
    return (str(path).replace("\\", "\\\\").replace('"', '\\"')
            .replace("\n", "").replace("\r", ""))


def seatbelt_profile(policy: SandboxPolicy) -> str:
    lines = [
        "(version 1)",
        "(deny default)",
        "(allow process-exec*)",
        "(allow process-fork)",
        "(allow file-read*)",
    ]
    seen = set()
    for path in policy.writable:
        if path in seen:
            continue
        seen.add(path)
        lines.append(f'(allow file-write* (subpath "{_sbpl_escape(path)}"))')
    for path in policy.denied_reads:
        lines.append(f'(deny file-read* (subpath "{_sbpl_escape(path)}"))')
    if policy.allow_network:
        lines.append("(allow network*)")
    return "\n".join(lines) + "\n"


def sandbox_available() -> bool:
    return platform_name() == "darwin" and pathlib.Path("/usr/bin/sandbox-exec").is_file()


def build_sandbox_command(argv: list[str], policy: SandboxPolicy, root: str) -> tuple[list[str], bool]:
    argv = list(argv)
    if sandbox_available():
        profile = seatbelt_profile(policy)
        return ["/usr/bin/sandbox-exec", "-p", profile, *argv], True
    return argv, False
