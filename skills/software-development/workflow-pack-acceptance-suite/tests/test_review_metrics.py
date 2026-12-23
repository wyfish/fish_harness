"""Review effectiveness metrics report observable facts and never invent them."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]
TOOL = PACK / "workflow-shared-references/scripts/review_metrics.py"


def load_tool():
    spec = importlib.util.spec_from_file_location("review_metrics_under_test", TOOL)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state(tmp_path: Path, *, blocking: int, nonblocking: int, superseded: int = 0) -> Path:
    root = tmp_path / ".hermes/state"
    (root / "reviews").mkdir(parents=True)
    started = datetime.now(timezone.utc) - timedelta(hours=2)
    (root / "lane_event.json").write_text(json.dumps(
        {"route": "lean", "created_at": started.isoformat()}))
    (root / "plan.json").write_text(json.dumps({"route": "lean", "implementer_id": "builder"}))
    for index, role in enumerate(("independent", "acceptance", "quality")):
        (root / f"reviews/{role}.json").write_text(json.dumps({
            "review_id": role, "review_type": role, "status": "active", "verdict": "PASS",
            "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output shows the specified value"}},
            "residual_risks": ["Out-of-scope retry path unchanged; the caller must not fan out"],
            "reviewer_id": "reviewer-a", "blocking_findings": blocking if index == 0 else 0,
            "nonblocking_findings": nonblocking if index == 0 else 0,
        }))
    for index in range(superseded):
        (root / f"reviews/old-{index}.json").write_text(json.dumps({
            "review_id": f"old-{index}", "review_type": "independent", "status": "superseded"}))
    (root / "verification.json").write_text(json.dumps(
        {"status": "COMPLETE", "verification_mode": "parent-script",
         "candidate_fingerprint": "f" * 64}))
    return root


def test_metrics_counts_rounds_and_findings(tmp_path: Path) -> None:
    tool = load_tool()
    metrics = tool.collect(state(tmp_path, blocking=3, nonblocking=1, superseded=1))
    assert metrics["review_rounds"] == {"independent": 1, "acceptance": 1, "quality": 1}
    assert metrics["blocking_findings"] == 3
    assert metrics["nonblocking_findings"] == 1
    assert metrics["blocking_share"] == 0.75
    assert metrics["restaged_events"] == 1
    assert metrics["verification_mode"] == "parent-script"


def test_metrics_marks_unknown_targets_instead_of_guessing(tmp_path: Path) -> None:
    tool = load_tool()
    metrics = tool.collect(state(tmp_path, blocking=0, nonblocking=0))
    rows = {row["target"]: row for row in tool.targets(metrics)}
    assert rows["blocking_findings_share >= 0.60"]["status"] == "NEEDS DATA"
    assert metrics["implementation_span_hours"] is None


def test_metrics_cli_json_is_machine_readable(tmp_path: Path) -> None:
    root = state(tmp_path, blocking=2, nonblocking=2)
    result = subprocess.run([sys.executable, str(TOOL), "--state-dir", str(root), "--json"],
                            text=True, capture_output=True, check=True, env={**os.environ})
    payload = json.loads(result.stdout)
    assert payload["route"] == "lean"
    assert payload["targets"]
    assert payload["blocking_share"] == 0.5


def test_metrics_missing_state_exits_nonzero(tmp_path: Path) -> None:
    result = subprocess.run([sys.executable, str(TOOL), "--state-dir", str(tmp_path / "absent")],
                            text=True, capture_output=True, check=False)
    assert result.returncode == 2
