"""Phase 5 deterministic long-horizon context evaluation harness."""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.context import ContextPolicy, staged_compact  # noqa: E402
from fish_harness.context_ledger import ContextFactLedger  # noqa: E402
from fish_harness.providers import MockProvider  # noqa: E402
from fish_harness.types import Message  # noqa: E402

PINNED = "必须保留 API 兼容; Acceptance: all tests must pass"


def run_long_horizon_eval(rounds: int = 10) -> dict:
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
            outcome = staged_compact(messages, provider=MockProvider([{"text": "COMPACT"}]) ,
                                     policy=policy, ledger=ledger)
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
            "drift_events": drift_events, "deterministic": True,
            "passed": bool(compactions >= max(1, rounds // 2) and retention >= 0.99)}


if __name__ == "__main__":
    print(json.dumps(run_long_horizon_eval(), ensure_ascii=False, indent=2))
