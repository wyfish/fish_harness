"""Process/boot identity and owner tokens for durable locks and transactions."""
from __future__ import annotations

import os
import socket
import subprocess
import uuid

_CACHE: dict = {}


def boot_id() -> str:
    if "boot_id" in _CACHE:
        return _CACHE["boot_id"]
    value = ""
    try:
        proc = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True,
                              text=True, timeout=2)
        if proc.returncode == 0 and proc.stdout.strip():
            value = proc.stdout.strip()
    except Exception:
        value = ""
    if not value:
        try:
            value = open("/proc/sys/kernel/random/boot_id", encoding="utf-8").read().strip()
        except OSError:
            value = ""
    if not value:
        value = f"node-{uuid.getnode()}"
    _CACHE["boot_id"] = value
    return value


def hostname() -> str:
    try:
        return socket.gethostname()
    except OSError:
        return "localhost"


def owner_record() -> dict:
    return {"pid": os.getpid(), "boot_id": boot_id(), "host": hostname()}
