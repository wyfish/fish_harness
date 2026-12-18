#!/usr/bin/env python3
"""Record a TDD RED/GREEN execution packet using the workflow pack's native
green_contract_validator adapter (schema v3).

Usage:
  python3.11 scripts/tdd_record.py --task T1 --phase RED|GREEN [--red-ref tdd/T1/red.json]
"""
import argparse
import importlib.util
import json
import pathlib
import sys

PACK = pathlib.Path("/Users/yuwang/.hermes/skills/software-development")
GV = PACK / "final-verification/scripts/green_contract_validator.py"
ROOT = pathlib.Path("/Users/yuwang/fish_harness").resolve()
STATE = ROOT / ".hermes/state"
COMMAND = ["python3.11", "-m", "unittest", "discover", "-s", "tests", "-v"]


def load_validator():
    spec = importlib.util.spec_from_file_location("green_contract_validator", GV)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True)
    parser.add_argument("--phase", required=True, choices=["RED", "GREEN"])
    parser.add_argument("--tests", nargs="+", required=True,
                        help="candidate-relative test files covered by this packet")
    args = parser.parse_args()

    sub = STATE / "tdd" / args.task
    sub.mkdir(parents=True, exist_ok=True)
    for name, src, dst in (
        ("plan.json", STATE / "plan.json", sub / "plan.json"),
        ("task", STATE / "tasks" / f"{args.task}.json", sub / "tasks" / f"{args.task}.json"),
    ):
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or dst.read_bytes() != src.read_bytes():
            dst.write_bytes(src.read_bytes())

    mod = load_validator()
    record = mod.record_tdd_execution(
        COMMAND, ROOT, sub, phase=args.phase, source_files=args.tests,
        task_ref=f"tasks/{args.task}.json", plan_ref="plan.json",
        red_ref="red.json" if args.phase == "GREEN" else None,
    )
    print(json.dumps({"phase": args.phase, "exit_code": record["exit_code"],
                      "machine": {k: record["machine"][k] for k in ("total", "passed", "failed", "errors", "assertion_failures") if k in record["machine"]}}, ensure_ascii=False))
    if args.phase == "GREEN":
        tdd = {"status": "GREEN", "green_command": COMMAND,
               "red_ref": f"tdd/{args.task}/red.json", "green_ref": f"tdd/{args.task}/green.json"}
        (STATE / "tdd.json").write_text(json.dumps(tdd, indent=2) + "\n")


if __name__ == "__main__":
    sys.exit(main())
