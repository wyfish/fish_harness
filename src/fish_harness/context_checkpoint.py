"""Pre-compression checkpoints and per-session compression locks.

* ``ContextCheckpointStore`` writes the projected history before a destructive
  compaction (atomic, 0600, checksum).  ``context_checkpoint_required`` turns a
  failed write into a fail-closed refusal instead of a silent lossy compact.
* ``CompressionLock`` gives one compressor per session: concurrent attempts
  emit ``compaction_skipped`` instead of racing; stale locks are reclaimed.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_id(session_id: str) -> str:
    if not isinstance(session_id, str) or not session_id or not _SAFE_ID.fullmatch(session_id) \
            or ".." in session_id:
        raise ValueError(f"invalid session id: {session_id!r}")
    return session_id


def _message_dict(message) -> dict:
    if hasattr(message, "to_dict"):
        return message.to_dict()
    if isinstance(message, dict):
        return dict(message)
    return {"role": getattr(message, "role", "user"), "content": str(message)}


class ContextCheckpointStore:
    """Durable pre-compress snapshots under ``root/<session_id>/``."""

    def __init__(self, root: str | pathlib.Path):
        self.root = pathlib.Path(root)

    def _dir(self, session_id: str) -> pathlib.Path:
        return self.root / _validate_id(session_id)

    def save(self, session_id: str, messages: Iterable, *, reason: str = "",
             model: str = "", tokens_before: int = 0,
             metadata: dict | None = None, redact: bool = False) -> pathlib.Path:
        directory = self._dir(session_id)
        directory.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(directory, 0o700)
        except OSError:
            pass
        rows = [_message_dict(m) for m in messages]
        redacted = 0
        if redact:
            from .context_retention import redact_messages
            rows, redacted = redact_messages(rows)
        encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        path = directory / f"{stamp}-{uuid.uuid4().hex[:8]}.json"
        payload = {
            "version": 1,
            "session_id": session_id,
            "created_at": _now_iso(),
            "reason": str(reason or ""),
            "model": str(model or ""),
            "tokens_before": max(0, int(tokens_before or 0)),
            "message_count": len(rows),
            "checksum": hashlib.sha256(encoded.encode("utf-8")).hexdigest(),
            "metadata": {**dict(metadata or {}), "redacted_count": redacted},
            "messages": rows,
        }
        tmp = path.with_suffix(".json.tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        finally:
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
        os.replace(tmp, path)
        return path

    def list(self, session_id: str) -> list[pathlib.Path]:
        directory = self._dir(session_id)
        if not directory.is_dir():
            return []
        return sorted(p for p in directory.glob("*.json") if p.is_file())

    def load(self, path: str | pathlib.Path) -> dict:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        rows = data.get("messages") or []
        encoded = json.dumps(rows, ensure_ascii=False, sort_keys=True)
        expected = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        if data.get("checksum") and data["checksum"] != expected:
            raise ValueError("checkpoint checksum mismatch")
        return data

    def restore_messages(self, path: str | pathlib.Path) -> list:
        from .types import Message
        data = self.load(path)
        return [Message.from_dict(row) for row in data.get("messages") or []]

    def prune(self, session_id: str, keep: int = 20, *,
              max_age_seconds: float = 0.0, max_total_bytes: int = 0) -> int:
        keep = max(1, int(keep or 1))
        files = self.list(session_id)
        removed = 0
        for path in files[:-keep]:
            try:
                path.unlink()
                removed += 1
            except OSError:
                pass
        if max_age_seconds or max_total_bytes:
            from .context_retention import prune_tree
            report = prune_tree(self._dir(session_id), keep_files=keep,
                                max_age_seconds=max_age_seconds,
                                max_total_bytes=max_total_bytes)
            removed += int(report.get("removed") or 0)
        return removed


class CompressionLock:
    """Exclusive per-session lock file with stale-lock recovery."""

    def __init__(self, root: str | pathlib.Path):
        self.root = pathlib.Path(root)

    def _path(self, session_id: str) -> pathlib.Path:
        return self.root / f"{_validate_id(session_id)}.lock"

    def acquire(self, session_id: str, stale_after: float = 600.0,
                timeout: float = 0.0) -> bool:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(session_id)
        deadline = time.monotonic() + max(0.0, float(timeout or 0))
        while True:
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    from .context_runtime import owner_record
                    owner = owner_record()
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        json.dump({"pid": owner["pid"], "boot_id": owner["boot_id"],
                                   "host": owner["host"], "session_id": session_id,
                                   "acquired_at": _now_iso()}, fh)
                finally:
                    pass
                return True
            except FileExistsError:
                try:
                    age = time.time() - path.stat().st_mtime
                    stale = bool(stale_after and age > float(stale_after))
                    if not stale:
                        try:
                            from .context_runtime import boot_id
                            meta = json.loads(path.read_text(encoding="utf-8"))
                            if meta.get("boot_id") and meta.get("boot_id") != boot_id():
                                stale = True
                        except Exception:
                            pass
                    if stale:
                        path.unlink(missing_ok=True)
                        continue
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)

    def release(self, session_id: str) -> None:
        try:
            self._path(session_id).unlink(missing_ok=True)
        except (OSError, ValueError):
            pass

    def locked(self, session_id: str) -> bool:
        try:
            return self._path(session_id).exists()
        except (OSError, ValueError):
            return False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def restore_checkpoint(checkpoint_store, session_store, session_id: str,
                       checkpoint_path, mode: str = "branch") -> dict:
    """Restore a verified checkpoint without rewriting raw history.

    ``branch`` creates a new child session (parent_id=session_id);
    ``inline`` appends a checkpoint/restore event that resets the projection.
    """
    data = checkpoint_store.load(checkpoint_path)
    if str(data.get("session_id") or "") != str(session_id):
        raise ValueError("checkpoint session does not match target session")
    messages = checkpoint_store.restore_messages(checkpoint_path)
    rows = [message.to_dict() for message in messages]
    if mode == "branch":
        child = session_store.create(parent_id=session_id, extra={"model": data.get("model") or "mock-model"})
        child.append("checkpoint/restore", checkpoint_ref=str(checkpoint_path),
                     source_session_id=session_id, mode="branch",
                     messages=rows, restored_tokens=data.get("tokens_before"))
        return {"mode": "branch", "session_id": child.session_id,
                "parent_id": session_id, "messages": len(rows),
                "checkpoint_ref": str(checkpoint_path)}
    if mode == "inline":
        log = session_store.open(session_id)
        log.append("checkpoint/restore", checkpoint_ref=str(checkpoint_path),
                   source_session_id=session_id, mode="inline",
                   messages=rows, restored_tokens=data.get("tokens_before"))
        return {"mode": "inline", "session_id": session_id,
                "parent_id": log.parent_id, "messages": len(rows),
                "checkpoint_ref": str(checkpoint_path)}
    raise ValueError(f"unknown restore mode: {mode!r}")
