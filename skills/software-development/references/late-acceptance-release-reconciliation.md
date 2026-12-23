# Late Acceptance and Multi-Surface Release Reconciliation

Use this after a provisional completion claim when delayed or stricter acceptance feedback arrives, especially for a product maintained across canonical source, portable distribution, mirrors, CI templates, external docs, tags, and archives.

## Rule

Late acceptance feedback is current gate input. Never preserve an earlier PASS merely because the review arrived after the provisional report.

## Recovery sequence

1. Retract or qualify the earlier completion claim.
2. Convert every new criterion into a focused negative regression.
3. Fix the narrowest root cause; do not downgrade an internal P0 to a roadmap item.
4. Re-run focused negative tests and the complete canonical suite.
5. Sweep all release surfaces, not just active workflow files:
   - reusable CI templates and tool-adapter snippets
   - canonical and portable trees
   - installed/exported mirrors
   - external guides and score claims
   - release notes, gate records, tags, archives, and checksums
6. Re-run independent review against the repaired exact commits.
7. Commit all implementation, documentation, and evidence changes before tagging.
8. Recreate archives/checksums from the final tag.
9. Verify clean trees and `HEAD == tag commit` before reporting completion.

## High-value negative checks

- Required CI gates and distributed templates contain no failure swallowing.
- Vulnerability/network checks distinguish clean, vulnerable, and incomplete scans; network failure must not emit a clean verdict.
- Installer manifests encode ownership, operation, checksum, and backup; skipped user files never become package-owned.
- Multi-Agent harnesses test negative and recovery behavior, while explicitly limiting claims to control-plane behavior when no live agents are spawned.
- Third-party notices cover redistributed/adapted material, adapters, and CI actions with source/license/distribution status.
- Sync scripts have a read-only check mode with non-zero exit on drift; configured targets do not replace repository-wide prose scans.

## Claim boundary

Local tags, archives, and checksums establish local artifact identity only. They do not prove protected remote CI, signing/SBOM/provenance, monitored security support, compatibility, or customer validation. Keep internal engineering readiness, controlled delivery, and public commercial readiness separate.