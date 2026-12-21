"""Phase 5 deterministic long-horizon context evaluation harness."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.context import ContextPolicy, staged_compact  # noqa: E402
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
                messages = [Message(role="user", content=outcome.summary)]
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


def run_eval_suite(rounds: int = 10) -> dict:
    """Enforced eval plus a negative control without ledger re-injection.

    The negative control proves the metric can actually detect pinned-fact
    loss (a summary of raw text that no longer carries the constraint).
    """
    enforced = run_long_horizon_eval(rounds=rounds, enforce_pinned=True)
    natural = run_long_horizon_eval(rounds=rounds, enforce_pinned=False)
    return {"enforced": enforced, "negative_control": natural,
            "negative_control_detected": natural.get("pinned_fact_retention", 1.0) < 1.0,
            "passed": bool(enforced.get("passed") and natural.get("pinned_fact_retention", 1.0) < 1.0)}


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
            messages = [Message(role="user", content=outcome.summary)]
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
    args = parser.parse_args()
    if args.live:
        result = run_live_long_horizon_eval(rounds=args.rounds or 2, home=args.home)
    else:
        result = run_eval_suite(rounds=args.rounds or 10)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.get("passed") else 1)
