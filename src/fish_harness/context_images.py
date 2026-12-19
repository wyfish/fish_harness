"""Image offload projection interface (Phase 3).

Text-only providers never inline images; when a multimodal provider reports an
image budget failure, selected image blocks are replaced by durable path
placeholders.  This module is pure and does not mutate inputs.
"""
from __future__ import annotations

import copy


def _blocks(message) -> list | None:
    if isinstance(message, dict):
        content = message.get("content")
    else:
        content = getattr(message, "content", None)
    return content if isinstance(content, list) else None


def build_image_offload_targets(messages, *, max_offload: int = 1,
                                skip_roles=("assistant",)) -> list[dict]:
    """Select up to ``max_offload`` image occurrences in request order."""
    if max_offload <= 0:
        return []
    targets: list[dict] = []
    for seq, message in enumerate(messages or []):
        role = message.get("role") if isinstance(message, dict) else getattr(message, "role", "")
        if role in set(skip_roles):
            continue
        blocks = _blocks(message)
        if not blocks:
            continue
        indexes = [index for index, block in enumerate(blocks)
                   if isinstance(block, dict) and block.get("type") == "image"]
        for index in indexes:
            if len(targets) >= max_offload:
                return targets
            targets.append({"seq": seq, "image_indexes": [index]})
    return targets


def apply_image_offload(messages, targets) -> list:
    """Return copies with targeted image blocks replaced by path placeholders."""
    result = copy.deepcopy(list(messages or []))
    for target in targets or []:
        try:
            seq = int(target.get("seq"))
            indexes = list(target.get("image_indexes") or [])
            message = result[seq]
        except (TypeError, ValueError, IndexError):
            continue
        blocks = _blocks(message)
        if blocks is None:
            continue
        for index in indexes:
            if not isinstance(index, int) or index < 0 or index >= len(blocks):
                continue
            block = blocks[index]
            if not isinstance(block, dict) or block.get("type") != "image":
                continue
            path = block.get("path") or block.get("url") or block.get("name") or "image"
            blocks[index] = {"type": "text",
                             "text": f"[image offloaded; read-only path: {path}]",
                             "offloaded": True, "source_path": path}
        if isinstance(message, dict):
            message["content"] = blocks
        else:
            try:
                setattr(message, "content", blocks)
            except Exception:
                pass
    return result
