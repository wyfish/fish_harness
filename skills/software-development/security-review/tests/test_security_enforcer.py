"""Regression tests for security-enforcer verdict semantics."""
from pathlib import Path
import importlib.util


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "security_enforcer.py"


def load_enforcer():
    spec = importlib.util.spec_from_file_location("security_enforcer", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_source_scan_excludes_scanner_rules(tmp_path):
    module = load_enforcer()
    report = module.SecurityEnforcer(source_dir=SCRIPT.parents[2]).run()
    descriptions = [item["description"] for item in report["non_blocking"]]
    assert "exec() call" not in descriptions
    assert "eval() call" not in descriptions


def test_dependency_scan_is_not_applicable_without_manifest(tmp_path):
    module = load_enforcer()
    report = module.SecurityEnforcer(source_dir=tmp_path, run_deps=True).run()
    assert report["dep_scan_status"] == "NOT_APPLICABLE"
    assert report["verdict"] == "PASS"


def test_dependency_scan_missing_tool_is_not_verified(tmp_path):
    module = load_enforcer()
    (tmp_path / "requirements.txt").write_text("example-package==1.0.0\n")
    report = module.SecurityEnforcer(source_dir=tmp_path, run_deps=True).run()
    assert report["dep_scan_status"] == "FALLBACK"
    assert report["verdict"] == "PASS"
