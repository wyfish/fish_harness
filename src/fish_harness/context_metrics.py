"""Metrics aggregation for context management events (Phase 5 observability)."""
from __future__ import annotations


def compute_context_metrics(events) -> dict:
    compactions = 0
    blocked_reasons: dict = {}
    degraded = 0
    tokens_saved = 0
    reductions = []
    thrashed = 0
    orphan_ends = 0
    starts = 0
    ends = {}
    timeline = []
    for event in list(events or []):
        etype = getattr(event, "type", "")
        data = getattr(event, "data", {}) or {}
        if etype == "compaction/start":
            starts += 1
        elif etype == "compaction/end":
            cid = str(data.get("compaction_id") or "")
            ends[cid] = data
            error = data.get("error") or {}
            if isinstance(error, dict) and error.get("code") == "orphan_start":
                orphan_ends += 1
        elif etype == "compaction":
            compactions += 1
            before = int(data.get("tokens_before") or 0)
            after = int(data.get("tokens_after") or 0)
            tokens_saved += max(0, before - after)
            if before > 0:
                reductions.append(max(0.0, (before - after) / before))
            if data.get("degraded"):
                degraded += 1
            if data.get("thrashed"):
                thrashed += 1
            timeline.append({"trigger": data.get("trigger", data.get("auto_reason", "manual")),
                             "saved": max(0, before - after)})
        elif etype == "compaction_blocked":
            reason = str(data.get("reason") or "unknown")
            blocked_reasons[reason] = blocked_reasons.get(reason, 0) + 1
    avg_reduction = round(sum(reductions) / len(reductions), 4) if reductions else 0.0
    return {"compactions": compactions, "compaction_starts": starts,
            "open_starts": max(0, starts - len(ends)),
            "orphan_recoveries": orphan_ends, "blocked": sum(blocked_reasons.values()),
            "blocked_reasons": blocked_reasons, "degraded": degraded,
            "thrashed": thrashed, "tokens_saved": tokens_saved,
            "avg_reduction": avg_reduction, "timeline": timeline,
            "block_rate": round((sum(blocked_reasons.values()) /
                                 max(1, compactions + sum(blocked_reasons.values()))), 4)}
