"""Regression tests for the canonical-only P0 closeout validator."""
import importlib.util
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "p0-closeout-acceptance.py"
spec = importlib.util.spec_from_file_location("p0_closeout", SCRIPT)
assert spec and spec.loader
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_evaluate_is_importable_and_has_no_mirror_gate() -> None:
    checks = module.evaluate()
    names = {name for name, _, _ in checks}

    assert "mirror_exists" not in names
    assert "mirror_equal" not in names
    assert "creator_version" in names


def test_closeout_checks_canonical_release_basics() -> None:
    checks = dict((name, ok) for name, ok, _ in module.evaluate())

    assert checks["single_score_removed"]
    assert checks["tiered_scores_present"]
    assert checks["creator_version"]
