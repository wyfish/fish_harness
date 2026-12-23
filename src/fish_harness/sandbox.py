"""OS-level sandboxing: macOS Seatbelt and Linux bubblewrap profiles.

On macOS we wrap commands with ``/usr/bin/sandbox-exec`` and a profile that
starts from ``(deny default)``: reads are allowed broadly (toolchains need
system libraries), writes are restricted to the declared writable subpaths,
network is denied unless explicitly allowed.  On Linux bubblewrap (``bwrap``)
is used when installed (ro-bind /, rw-bind the workspace, private /tmp,
unshare-net, tmpfs over denied read paths).  Other platforms degrade
explicitly (the command still runs under the rule/permission gates, with
``enforced=False`` reported back so callers can surface the missing OS layer).
"""
from __future__ import annotations

import os
import pathlib
import platform
import shutil
from dataclasses import dataclass, field


@dataclass
class SandboxPolicy:
    writable: list = field(default_factory=list)
    # ``readable`` is kept for API compatibility; both Seatbelt and bwrap allow
    # broad reads by design and deny specific paths through ``denied_reads``.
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
        # Shell commands routinely redirect to /dev/null (and sometimes
        # /dev/zero); without these literals any `2>/dev/null` fails.
        '(allow file-write* (literal "/dev/null"))',
        '(allow file-write* (literal "/dev/zero"))',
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


def _bwrap_path() -> str | None:
    if platform_name() != "linux":
        return None
    return shutil.which("bwrap")


def sandbox_available() -> bool:
    if platform_name() == "darwin":
        return pathlib.Path("/usr/bin/sandbox-exec").is_file()
    if platform_name() == "linux":
        return bool(_bwrap_path())
    return False


def bwrap_argv(argv: list[str], policy: SandboxPolicy, root: str) -> list[str]:
    bwrap = _bwrap_path() or "bwrap"
    root_path = str(pathlib.Path(root).resolve())
    args = [bwrap, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/tmp", "--die-with-parent"]
    if not policy.allow_network:
        args.append("--unshare-net")
    bound = {"/", "/tmp"}

    def _bind(path: str) -> None:
        try:
            resolved = str(pathlib.Path(path).resolve())
        except OSError:
            return
        if resolved in bound:
            return
        bound.add(resolved)
        if os.path.exists(resolved):
            args.extend(["--bind", resolved, resolved])

    if root_path != "/":
        _bind(root_path)
    for path in policy.writable:
        _bind(path)
    for path in policy.denied_reads:
        try:
            resolved = pathlib.Path(path).resolve()
        except OSError:
            continue
        if os.path.exists(str(resolved)):
            args.extend(["--tmpfs", str(resolved)])
    args.extend(["--", *argv])
    return args


def build_sandbox_command(argv: list[str], policy: SandboxPolicy, root: str) -> tuple[list[str], bool]:
    argv = list(argv)
    if platform_name() == "darwin" and pathlib.Path("/usr/bin/sandbox-exec").is_file():
        profile = seatbelt_profile(policy)
        return ["/usr/bin/sandbox-exec", "-p", profile, *argv], True
    if platform_name() == "linux" and _bwrap_path():
        return bwrap_argv(argv, policy, root), True
    return argv, False
