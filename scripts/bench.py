"""Deterministic offline performance / growth benchmarks.

Measures:
  * turn latency: per-turn wall time on a persistent session (MockProvider)
  * jsonl growth: persisted events/bytes for a 2k-char streaming turn
  * compaction quality: pinned-fact retention + recall from scripts/context_eval.py
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import pathlib
import statistics
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from fish_harness.agent import FishAgent  # noqa: E402
from fish_harness.config import load_config  # noqa: E402
from fish_harness.providers import MockProvider, ProviderResponse  # noqa: E402


def bench_turn_latency(turns: int = 5) -> dict:
    turns = max(1, int(turns or 5))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = pathlib.Path(tmp)
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        provider = MockProvider(lambda messages, tools: ProviderResponse(text="ok benchmark"))
        agent = FishAgent.create(cwd=work, config=load_config(work, home=home, env={}),
                                 home=home, provider=provider)
        samples: list[float] = []
        try:
            for index in range(turns):
                started = time.perf_counter()
                agent.run(f"benchmark turn {index}", timeout=30)
                samples.append((time.perf_counter() - started) * 1000.0)
        finally:
            agent.close()
    ordered = sorted(samples)
    p95 = ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]
    return {"turns": turns, "total_ms": round(sum(samples), 2),
            "mean_ms": round(statistics.mean(samples), 2),
            "median_ms": round(statistics.median(samples), 2),
            "p95_ms": round(p95, 2)}


def bench_jsonl_growth(chars: int = 2000) -> dict:
    chars = max(100, int(chars or 2000))
    text = ("中文长回复用于验证流式增量事件不会逐条落盘。" * ((chars // 22) + 1))[:chars]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        base = pathlib.Path(tmp)
        home = base / "home"
        work = base / "work"
        home.mkdir()
        work.mkdir()
        config = load_config(work, home=home, env={})
        config["stream_responses"] = True
        provider = MockProvider(lambda messages, tools: ProviderResponse(text=text))
        agent = FishAgent.create(cwd=work, config=config, home=home, provider=provider)
        try:
            agent.run("stream growth probe", timeout=30)
            session_path = None
            sessions = sorted((home / "sessions").glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
            if sessions:
                session_path = sessions[-1]
            events = []
            if session_path is not None:
                for line in session_path.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        try:
                            events.append(json.loads(line))
                        except ValueError:
                            continue
            delta_events = [event for event in events
                            if event.get("type") in ("assistant_delta", "reasoning_delta")]
            return {"response_chars": len(text), "events": len(events),
                    "delta_events_persisted": len(delta_events),
                    "bytes": session_path.stat().st_size if session_path else 0,
                    "session_found": session_path is not None,
                    "passed": bool(session_path is not None and not delta_events
                                   and len(events) <= 20)}
        finally:
            agent.close()


def _load_context_eval():
    path = ROOT / "scripts" / "context_eval.py"
    spec = importlib.util.spec_from_file_location("fish_bench_context_eval", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def bench_compaction_quality(rounds: int = 6) -> tuple[dict, bool]:
    module = _load_context_eval()
    recall = module.run_recall_eval(rounds=min(6, max(2, int(rounds or 4))))
    horizon = module.run_long_horizon_eval(rounds=max(2, int(rounds or 6)), enforce_pinned=True)
    result = {"recall": {"closed_book": recall.get("closed_book_recall"),
                         "ledger_anchor": recall.get("ledger_anchor_recall"),
                         "recovery": recall.get("recovery_recall"),
                         "passed": bool(recall.get("passed"))},
              "horizon": {"pinned_fact_retention": horizon.get("pinned_fact_retention"),
                          "compactions": horizon.get("compactions"),
                          "passed": bool(horizon.get("passed"))},
              "passed": bool(recall.get("passed") and horizon.get("passed"))}
    return result, bool(result["passed"])


def run_all(turns: int = 5, rounds: int = 6) -> dict:
    latency = bench_turn_latency(turns=turns)
    growth = bench_jsonl_growth()
    compaction, compaction_ok = bench_compaction_quality(rounds=rounds)
    return {"latency": latency, "jsonl_growth": growth, "compaction": compaction,
            "passed": bool(growth.get("passed") and compaction_ok)}


def main() -> int:
    parser = argparse.ArgumentParser(description="fish_harness offline benchmarks")
    parser.add_argument("--turns", type=int, default=5)
    parser.add_argument("--rounds", type=int, default=6)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    result = run_all(turns=2 if args.quick else args.turns,
                     rounds=3 if args.quick else args.rounds)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
