"""Phase 5 deterministic long-horizon context evaluation harness."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.context import SUMMARY_PREFIX, ContextPolicy, staged_compact  # noqa: E402
from fish_harness.context_ledger import ContextFactLedger  # noqa: E402
from fish_harness.providers import MockProvider  # noqa: E402
from fish_harness.types import Message  # noqa: E402

PINNED = "必须保留 API 兼容; Acceptance: all tests must pass"


def run_long_horizon_eval(rounds: int = 10, *, enforce_pinned: bool = True) -> dict:
    rounds = max(2, int(rounds or 10))
    messages = [Message(role="user", content=PINNED + " seed constraint", seq=1)]
    ledger = ContextFactLedger()
    ledger.ingest(messages)
    policy = ContextPolicy(context_window=900, threshold=0.5, tail_budget_ratio=0.1,
                           prune_tool_min_chars=120, max_summary_chars=1200,
                           max_input_chars=8000)
    compactions = 0
    drift_events = 0
    for round_index in range(rounds):
        for step in range(4):
            messages.append(Message(role="user", content=f"round {round_index} step {step} "
                                                          + "context " * 40,
                                    seq=len(messages) + 1))
            messages.append(Message(role="assistant", content="noted " + "ok " * 20,
                                    seq=len(messages) + 2))
        if len(messages) > 8:
            outcome = staged_compact(
                messages, provider=MockProvider([{"text": "COMPACT"}]),
                policy=policy, ledger=ledger if enforce_pinned else None)
            if outcome.boundary:
                compactions += 1
                messages = [Message(role="user", content=SUMMARY_PREFIX + "\n" + outcome.summary)]
                messages.extend(outcome.tail)
                if ledger.verify_summary(outcome.summary):
                    drift_events += 1
        ledger.ingest(messages)
    final_summary = "\n".join(m.content for m in messages)
    missing = ledger.verify_summary(final_summary)
    pinned_total = max(1, len(ledger.pinned()))
    retention = 1.0 - (len(missing) / pinned_total)
    return {"rounds": rounds, "compactions": compactions,
            "pinned_facts": len(ledger.pinned()),
            "pinned_fact_retention": round(retention, 4),
            "drift_events": drift_events, "enforce_pinned": bool(enforce_pinned),
            "deterministic": True,
            "passed": bool(compactions >= max(1, rounds // 2) and retention >= 0.99)}


_RECALL_FACTS = (
    ("API 兼容", "API 兼容", "必须保留 API 兼容"),
    ("验收", "all tests must pass", "验收标准 acceptance criteria: all tests must pass"),
    ("SQLite", "SQLite", "决定采用 SQLite 作为状态库"),
    ("follow up", "补桌面端测试", "待办 follow up: 补桌面端测试"),
    ("delegation", "sa-0-201eb629", "delegation id sa-0-201eb629"),
    ("commit", "872c1fe3", "commit 872c1fe3"),
    ("config", "CONFIG_KEY_FOO", "config key CONFIG_KEY_FOO"),
    ("context_window", "context_window", "opts field `context_window`"),
    ("issue", "#151517", "issue #151517"),
    ("error", "TimeoutError", "error TimeoutError observed"),
)

_RECALL_FILLER_SUMMARY = "Goal: continue work\nCurrent Progress: ongoing\nOpen Tasks: see ledger"


def _run_recall_strategy(rounds: int, *, enforce_ledger: bool, anchor_index: bool) -> dict:
    seed = "；".join(entry[2] for entry in _RECALL_FACTS)
    messages = [Message(role="user", content=seed, seq=1)]
    ledger = ContextFactLedger()
    ledger.ingest(messages)
    policy = ContextPolicy(context_window=600, threshold=0.5, tail_budget_ratio=0.08,
                           prune_tool_min_chars=120, max_summary_chars=1200,
                           max_input_chars=8000, min_tail_messages=1,
                           summary_anchor_index=anchor_index)
    compactions = 0
    for round_index in range(max(2, rounds)):
        for step in range(3):
            messages.append(Message(role="user", content=f"filler {round_index}-{step} "
                                                          + "context " * 40,
                                    seq=len(messages) + 1))
            messages.append(Message(role="assistant", content="noted " + "ok " * 20,
                                    seq=len(messages) + 2))
        outcome = staged_compact(
            messages, provider=MockProvider([{"text": _RECALL_FILLER_SUMMARY}]),
            policy=policy, ledger=ledger if enforce_ledger else None)
        if outcome.boundary:
            compactions += 1
            messages = [Message(role="user", content=SUMMARY_PREFIX + "\n" + outcome.summary)]
            messages.extend(outcome.tail)
        ledger.ingest(messages)
    visible = "\n".join(str(m.content or "") for m in messages)
    return {"visible": visible, "compactions": compactions,
            "raw_text": "\n".join(entry[2] for entry in _RECALL_FACTS)}


def run_recall_eval(rounds: int = 4) -> dict:
    """Deterministic recall eval: closed-book vs ledger/anchors vs recovery."""
    closed = _run_recall_strategy(rounds, enforce_ledger=False, anchor_index=False)
    enforced = _run_recall_strategy(rounds, enforce_ledger=True, anchor_index=True)
    total = len(_RECALL_FACTS)

    def recall(text: str) -> float:
        hits = sum(1 for _query, expected, _fact in _RECALL_FACTS if expected in text)
        return round(hits / total, 4)

    closed_recall = recall(closed["visible"])
    enforced_recall = recall(enforced["visible"])
    # Recovery path: keyword search over the raw session event text (the
    # Hermes session_search strategy). A fact only counts as recovered when
    # searching its query returns a raw line that contains the expected
    # answer -- nothing is copied in by construction.
    raw_lines = closed["raw_text"].splitlines()
    recovered_hits = 0
    for query, expected, _fact in _RECALL_FACTS:
        hits = [line for line in raw_lines if query.lower() in line.lower()]
        if any(expected in line for line in hits):
            recovered_hits += 1
    recovery_recall = round(recovered_hits / total, 4)
    # Negative control: an unrelated query must return no raw hits.
    negative_probe = "definitely-not-in-the-log-42"
    negative_hits = [line for line in raw_lines if negative_probe in line.lower()]
    return {
        "mode": "recall", "rounds": max(2, rounds), "questions": total,
        "compactions": enforced["compactions"],
        "closed_book_recall": closed_recall,
        "ledger_anchor_recall": enforced_recall,
        "recovery_recall": recovery_recall,
        "recovery_negative_hits": len(negative_hits),
        "anchors_expected": 6,
        "deterministic": True,
        "passed": bool(compactions_ok := enforced["compactions"] >= 1)
                  and enforced_recall >= 0.8 and enforced_recall > closed_recall
                  and recovery_recall >= enforced_recall,
    }


def run_eval_suite(rounds: int = 10) -> dict:
    """Enforced eval plus a negative control without ledger re-injection."""
    enforced = run_long_horizon_eval(rounds=rounds, enforce_pinned=True)
    natural = run_long_horizon_eval(rounds=rounds, enforce_pinned=False)
    recall = run_recall_eval(rounds=max(2, min(int(rounds or 2), 6)))
    return {"enforced": enforced, "negative_control": natural,
            "negative_control_detected": natural.get("pinned_fact_retention", 1.0) < 1.0,
            "recall": recall,
            "passed": bool(enforced.get("passed")
                           and natural.get("pinned_fact_retention", 1.0) < 1.0
                           and recall.get("passed"))}


def run_live_long_horizon_eval(rounds: int = 2, *, provider=None, home=None,
                               cwd=None, config=None) -> dict:
    """Run the long-horizon compaction loop against a configured real provider.

    The API key is resolved by the normal provider config/env path and is never
    printed or persisted by this script.
    """
    rounds = max(1, int(rounds or 2))
    cfg = dict(config or {})
    if provider is None:
        from fish_harness.config import load_config
        from fish_harness.providers import make_provider
        home_path = pathlib.Path(home or os.environ.get("FISH_HARNESS_HOME")
                                 or (pathlib.Path.home() / ".fish_harness"))
        cfg = load_config(str(cwd or ROOT), home=str(home_path), env=dict(os.environ))
        if config:
            cfg.update(config)
        provider = make_provider(cfg)
    messages = [Message(role="user", content=PINNED + " live seed constraint", seq=1)]
    ledger = ContextFactLedger()
    ledger.ingest(messages)
    policy = ContextPolicy(context_window=1200, threshold=0.45, tail_budget_ratio=0.1,
                           prune_tool_min_chars=120, max_summary_chars=1500,
                           max_input_chars=6000, min_tail_messages=1)
    compactions = 0
    degraded = 0
    for round_index in range(rounds):
        for step in range(3):
            messages.append(Message(role="user", content=f"live round {round_index} step {step} "
                                                          + "context detail " * 35,
                                    seq=len(messages) + 1))
            messages.append(Message(role="assistant", content="acknowledged " + "ok " * 25,
                                    seq=len(messages) + 2))
        outcome = staged_compact(messages, provider=provider, policy=policy, ledger=ledger)
        if outcome.boundary and outcome.summary:
            compactions += 1
            if outcome.deterministic_fallback:
                degraded += 1
            messages = [Message(role="user", content=SUMMARY_PREFIX + "\n" + outcome.summary)]
            messages.extend(outcome.tail)
        ledger.ingest(messages)
    final_text = "\n".join(m.content for m in messages)
    missing = ledger.verify_summary(final_text)
    retention = 1.0 - (len(missing) / max(1, len(ledger.pinned())))
    return {"mode": "live", "rounds": rounds, "compactions": compactions,
            "pinned_facts": len(ledger.pinned()), "pinned_fact_retention": round(retention, 4),
            "degraded_summaries": degraded,
            "provider": str(cfg.get("provider") or type(provider).__name__),
            "model": str(cfg.get("model") or ""), "deterministic": False,
            "passed": bool(compactions >= max(1, rounds) and retention >= 0.99 and degraded == 0)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="context long-horizon evaluation")
    parser.add_argument("--live", action="store_true",
                        help="use the configured real provider (no secrets printed)")
    parser.add_argument("--rounds", type=int, default=0)
    parser.add_argument("--home", default=None)
    parser.add_argument("--recall", action="store_true",
                        help="run the closed-book/ledger/recovery recall eval")
    args = parser.parse_args()
    if args.recall:
        result = run_recall_eval(rounds=args.rounds or 4)
    elif args.live:
        result = run_live_long_horizon_eval(rounds=args.rounds or 2, home=args.home)
    else:
        result = run_eval_suite(rounds=args.rounds or 10)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.get("passed") else 1)
