#!/usr/bin/env python3
"""P0 closeout acceptance checks for release and score consistency."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
STATUS = ROOT / "workflow-pack-acceptance-suite/references/last-known-acceptance-status.md"
ENTRY = ROOT / "SKILL.md"
CREATE = Path.home() / "ai_tools/create-hermes-project/create-hermes-project.sh"
PORTABLE = Path.home() / "ai_tools/portable-dev-pack"


def evaluate():
    checks = []

    def check(name, condition, detail=""):
        checks.append((name, bool(condition), detail))

    entry = ENTRY.read_text()
    status = STATUS.read_text()
    check("single_score_removed", not re.search(r"^\s*pack_score\s*:", entry, re.MULTILINE), "root metadata must not advertise one composite score")
    track_labels = (
        "Engineering method",
        "Controlled delivery",
        "Public commercial product",
        "Multi-Agent collaboration",
    )
    check("tiered_scores_present", all(re.search(rf"^\| {re.escape(label)} \|", status, re.MULTILINE) for label in track_labels))
    check("scores_are_evidence_scoped", "different claims" in status and "do not prove" in status)
    check("no_composite_score", "Overall technical maturity" not in status and not re.search(r"^\s*pack_score\s*:", status, re.MULTILINE))
    obsolete_blockers = ("not yet backed by a release Git repository/tag", "no local Git repository/tag", "no release checksum")
    check("no_obsolete_release_blocker", not any(text in status for text in obsolete_blockers))
    check("local_release_truth", all(x in status for x in ("annotated local", "SHA-256")))
    check("late_acceptance_reference", (ROOT / "references/late-acceptance-release-reconciliation.md").is_file())
    check("dual_review_probe_reference", (ROOT / "dual-review/references/acceptance-boundary-probes.md").is_file())
    check("profile_lifecycle_reference", (ROOT / "profile-skill-sync/references/project-profile-lifecycle-hardening.md").is_file())
    check("portable_exists", PORTABLE.is_dir())
    check("creator_version", CREATE.is_file() and re.search(r'^SCRIPT_VERSION="[0-9]+\.[0-9]+\.[0-9]+"$', CREATE.read_text(), re.MULTILINE) is not None, "generator must declare a semver SCRIPT_VERSION")
    return checks


def main():
    checks = evaluate()
    for name, ok, detail in checks:
        print(("PASS" if ok else "FAIL"), name, detail)
    failed = [name for name, ok, _ in checks if not ok]
    print(f"P0 closeout acceptance: {len(checks)-len(failed)}/{len(checks)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())