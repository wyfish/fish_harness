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
            path = block.get("path") or block.get("name") or ""
            if not path:
                url = str(block.get("url") or "")
                # Never inline data: URIs (they can embed megabytes of base64).
                path = "" if url.startswith("data:") else url
            if path:
                placeholder = f"[image offloaded; read-only path: {path}]"
            else:
                placeholder = "[image offloaded]"
            blocks[index] = {"type": "text",
                             "text": placeholder, "offloaded": True,
                             **({"source_path": path} if path else {})}
        if isinstance(message, dict):
            message["content"] = blocks
        else:
            try:
                setattr(message, "content", blocks)
            except Exception:
                pass
    return result


def prepare_messages_for_provider(messages, provider=None, config: dict | None = None) -> tuple[list, dict]:
    """Provider-aware image offload before a model call.

    - Text-only provider: every image block is replaced with a path placeholder.
    - Vision provider: keeps the newest ``max_images`` (or config budget) images
      and offloads older ones so image tokens stay bounded.
    Returns (messages_copy, report).
    """
    cfg = config or {}
    if not cfg.get("context_image_offload", True):
        return list(messages or []), {"enabled": False, "offloaded": 0, "supported": None,
                                      "reason": "disabled"}
    supports = bool(getattr(provider, "supports_images", cfg.get("provider_supports_images", False)))
    max_images = int(getattr(provider, "max_images", 0) or cfg.get("provider_max_images", 0) or 0)
    occurrences = []
    for seq, message in enumerate(messages or []):
        blocks = _blocks(message)
        if not blocks:
            continue
        for index, block in enumerate(blocks):
            if isinstance(block, dict) and block.get("type") == "image":
                occurrences.append((seq, index))
    if not occurrences:
        return list(messages or []), {"enabled": True, "offloaded": 0, "supported": supports,
                                      "reason": "no_images"}
    if supports:
        keep = max_images if max_images > 0 else len(occurrences)
        to_offload = occurrences[:-keep] if keep > 0 else occurrences
        reason = "image_budget"
    else:
        to_offload = occurrences
        reason = "text_only_provider"
    grouped: dict[int, list[int]] = {}
    for seq, index in to_offload:
        grouped.setdefault(seq, []).append(index)
    targets = [{"seq": seq, "image_indexes": indexes} for seq, indexes in grouped.items()]
    if not targets:
        return list(messages or []), {"enabled": True, "offloaded": 0, "supported": supports,
                                      "reason": "within_budget"}
    result = apply_image_offload(messages, targets)
    return result, {"enabled": True, "offloaded": len(to_offload), "supported": supports,
                    "reason": reason, "targets": targets}
