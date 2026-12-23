"""Retention, archive indexing and simple secret redaction for context artifacts."""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import time

_SECRET_PATTERNS = (
    re.compile(r"\b(?:sk|rk|ghp|gho|ghs|xox[baprs])[-A-Za-z0-9_]{12,}"),
    re.compile(r"(?i)\b(?:api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?([A-Za-z0-9._\-]{12,})"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
)


def redact_text(text: str) -> tuple[str, int]:
    """Redact common secret shapes; returns (redacted, count)."""
    value = str(text or "")
    count = 0
    for pattern in _SECRET_PATTERNS:
        def repl(match):
            nonlocal count
            count += 1
            if match.lastindex:
                whole = match.group(0)
                return whole.replace(match.group(1), "[REDACTED]")
            return "[REDACTED]"
        value = pattern.sub(repl, value)
    return value, count


def redact_messages(rows: list[dict]) -> tuple[list[dict], int]:
    total = 0
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        item = dict(row)
        value, count = redact_text(str(item.get("content", "") or ""))
        item["content"] = value
        total += count
        out.append(item)
    return out, total


def _file_stats(root: pathlib.Path, skip_names=()) -> list[tuple[float, int, pathlib.Path]]:
    rows = []
    if not root.exists():
        return rows
    skip = set(skip_names or ())
    for path in root.rglob("*"):
        if path.is_file():
            if path.name in skip:
                continue
            try:
                stat = path.stat()
                rows.append((stat.st_mtime, stat.st_size, path))
            except OSError:
                pass
    return rows


def prune_tree(root, *, keep_files: int = 0, max_age_seconds: float = 0.0,
               max_total_bytes: int = 0, skip_names=("archive_index.jsonl",)) -> dict:
    """Prune files under root by age, total size and count; returns report.

    ``archive_index.jsonl`` (the archive ledger) is skipped by default so a
    retention sweep never deletes its own recovery index.
    """
    base = pathlib.Path(root)
    skip = tuple(skip_names or ())
    files = _file_stats(base, skip)
    removed = []
    now = time.time()
    # Remove by age first.
    if max_age_seconds and max_age_seconds > 0:
        for mtime, size, path in list(files):
            if now - mtime >= max_age_seconds:
                try:
                    path.unlink()
                    removed.append(str(path))
                    files.remove((mtime, size, path))
                except OSError:
                    pass
    # Remove oldest beyond count.
    if keep_files and keep_files > 0 and len(files) > keep_files:
        files.sort(key=lambda row: row[0])
        for mtime, size, path in files[:-keep_files]:
            try:
                path.unlink()
                removed.append(str(path))
            except OSError:
                pass
        files = _file_stats(base, skip)
    # Remove oldest until total size fits.
    if max_total_bytes and max_total_bytes > 0:
        files.sort(key=lambda row: row[0])
        total = sum(row[1] for row in files)
        for mtime, size, path in list(files):
            if total <= max_total_bytes:
                break
            try:
                path.unlink()
                removed.append(str(path))
                total -= size
            except OSError:
                pass
        files = _file_stats(base, skip)
    # Remove empty directories under root.
    if base.exists():
        for directory in sorted([p for p in base.rglob("*") if p.is_dir()],
                                key=lambda p: len(p.parts), reverse=True):
            try:
                if not any(directory.iterdir()):
                    directory.rmdir()
            except OSError:
                pass
    return {"root": str(base), "removed": len(removed),
            "remaining": len(files), "remaining_bytes": sum(r[1] for r in files),
            "removed_paths": removed}


def index_archive(artifacts_root, session_id: str, *, seq, name: str, path,
                  chars: int) -> pathlib.Path:
    root = pathlib.Path(artifacts_root)
    root.mkdir(parents=True, exist_ok=True)
    index = root / "archive_index.jsonl"
    row = {"session_id": str(session_id), "seq": seq, "name": str(name),
           "path": str(path), "chars": int(chars), "created_at": time.time()}
    fd = os.open(index, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.chmod(index, 0o600)
    except OSError:
        pass
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return index


def search_archives(artifacts_root, query: str, *, session_id: str | None = None,
                    limit: int = 20) -> list[dict]:
    root = pathlib.Path(artifacts_root)
    index = root / "archive_index.jsonl"
    if not index.exists():
        return []
    query = str(query or "").strip()
    rows = []
    for line in index.read_text(encoding="utf-8").splitlines():
        try:
            row = json.loads(line)
        except (ValueError, TypeError):
            continue
        if session_id and str(row.get("session_id")) != str(session_id):
            continue
        if query:
            path = pathlib.Path(str(row.get("path") or ""))
            matched = query.lower() in path.name.lower() or query.lower() in str(row.get("name", "")).lower()
            if not matched and path.is_file():
                try:
                    matched = query.lower() in path.read_text(encoding="utf-8",
                                                               errors="replace").lower()
                except OSError:
                    matched = False
            if not matched:
                continue
        row["sha256"] = ""
        path = pathlib.Path(str(row.get("path") or ""))
        if path.is_file():
            try:
                row["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
            except OSError:
                pass
        rows.append(row)
        if len(rows) >= max(1, int(limit or 20)):
            break
    return rows
