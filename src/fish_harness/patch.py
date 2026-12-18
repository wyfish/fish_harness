"""Codex-style ``apply_patch``: envelope + per-file sections + ``@@`` anchors.

Update hunks accept context lines (`` ``), removals (``-``) and additions
(``+``). Matching prefers an exact line match anchored at ``@@``; when the
model's context drifted (trailing whitespace, indentation), a stripped-line
fuzzy pass is attempted. Ambiguous or missing matches fail closed.
"""
from __future__ import annotations

from pathlib import Path


class PatchError(Exception):
    pass


def _safe_path(root: Path, name: str) -> Path:
    rel = Path(name)
    if rel.is_absolute() or ".." in rel.parts:
        raise PatchError(f"path escapes workspace: {name}")
    target = (root / rel).resolve()
    if root.resolve() not in target.parents and target != root.resolve():
        raise PatchError(f"path escapes workspace: {name}")
    return target


def _parse(patch_text: str) -> list[dict]:
    lines = patch_text.splitlines()
    if not lines or lines[0].strip() != "*** Begin Patch":
        raise PatchError("patch must start with '*** Begin Patch'")
    if lines[-1].strip() != "*** End Patch":
        raise PatchError("patch must end with '*** End Patch'")
    ops: list[dict] = []
    current = None
    for raw in lines[1:-1]:
        if raw.startswith("*** Add File: "):
            current = {"kind": "add", "path": raw[len("*** Add File: "):].strip(), "lines": []}
            ops.append(current)
        elif raw.startswith("*** Update File: "):
            current = {"kind": "update", "path": raw[len("*** Update File: "):].strip(), "hunks": []}
            ops.append(current)
        elif raw.startswith("*** Delete File: "):
            current = {"kind": "delete", "path": raw[len("*** Delete File: "):].strip()}
            ops.append(current)
        elif raw.startswith("*** "):
            raise PatchError(f"unsupported patch directive: {raw}")
        elif current is None:
            raise PatchError("content before any file directive")
        elif current["kind"] == "add":
            if raw.startswith("+"):
                current["lines"].append(raw[1:])
            elif raw == "":
                current["lines"].append("")
            else:
                raise PatchError("Add File lines must start with '+'")
        elif current["kind"] == "update":
            if raw.startswith("@@"):
                current["hunks"].append({"anchor": raw[2:].strip(), "lines": []})
            else:
                if not current["hunks"]:
                    current["hunks"].append({"anchor": "", "lines": []})
                current["hunks"][-1]["lines"].append(raw)
    return ops


def _split_hunk(hunk_lines: list[str]) -> tuple[list[str], list[str]]:
    old, new = [], []
    for raw in hunk_lines:
        if raw.startswith("+"):
            new.append(raw[1:])
        elif raw.startswith("-"):
            old.append(raw[1:])
        else:
            content = raw[1:] if raw.startswith(" ") else raw
            old.append(content)
            new.append(content)
    return old, new


def _find_block(lines: list[str], block: list[str], anchor: str, fuzzy: bool) -> int | None:
    if not block:
        return 0
    def compare(a: str, b: str) -> bool:
        return a.rstrip() == b.rstrip() if not fuzzy else a.strip() == b.strip()

    start = 0
    if anchor:
        anchor_cmp = anchor.strip() if fuzzy else anchor.rstrip()
        found = False
        for index, line in enumerate(lines):
            if (line.strip() if fuzzy else line.rstrip()) == anchor_cmp:
                start = index
                found = True
                break
        if not found:
            return None  # explicit anchor must resolve; never fall back to whole-file search
    candidates = []
    for index in range(start, len(lines) - len(block) + 1):
        if all(compare(lines[index + offset], expected) for offset, expected in enumerate(block)):
            candidates.append(index)
    if candidates:
        return candidates[0] if len(candidates) == 1 else -1
    return None


def apply_patch(root: str | Path, patch_text: str) -> dict:
    root_path = Path(root).resolve()
    ops = _parse(patch_text)
    result = {"added": [], "updated": [], "deleted": []}
    for op in ops:
        target = _safe_path(root_path, op["path"])
        if op["kind"] == "add":
            if target.exists():
                raise PatchError(f"Add File target already exists: {op['path']}")
            target.parent.mkdir(parents=True, exist_ok=True)
            text = "\n".join(op["lines"])
            target.write_text(text + ("\n" if text else ""))
            result["added"].append(op["path"])
        elif op["kind"] == "delete":
            if target.exists():
                target.unlink()
            result["deleted"].append(op["path"])
        else:
            if not target.is_file():
                raise PatchError(f"Update File target missing: {op['path']}")
            lines = target.read_text().splitlines()
            for hunk in op["hunks"]:
                old, new = _split_hunk(hunk["lines"])
                if not old:
                    continue
                index = _find_block(lines, old, hunk["anchor"], fuzzy=False)
                if index is None:
                    index = _find_block(lines, old, hunk["anchor"], fuzzy=True)
                if index == -1:
                    raise PatchError(f"ambiguous context in {op['path']}")
                if index is None:
                    raise PatchError(f"context not found in {op['path']}")
                lines[index:index + len(old)] = new
            target.write_text("\n".join(lines) + ("\n" if lines else ""))
            result["updated"].append(op["path"])
    return result
