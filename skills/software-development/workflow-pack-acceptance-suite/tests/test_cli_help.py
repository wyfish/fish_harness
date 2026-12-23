"""Every functional Python CLI must provide a non-crashing help path."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PACK = Path(__file__).resolve().parents[2]


def test_commercial_hardening_audit_help() -> None:
    script = PACK / "workflow-pack-acceptance-suite/scripts/commercial-hardening-audit.py"
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=PACK,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0
    assert "usage:" in result.stdout.lower()
