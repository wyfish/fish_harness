# Commercial Release Acceptance Workflow

Use this when a workflow skill pack is already structurally sound and the user asks to move from a near-commercial score into a formal commercial release band.

## Trigger

- The pack has passed structural/hardening audits but still has pending commercial-release gaps.
- The remaining work includes Track B rerun, release packaging, changelog/version bump, or acceptance evidence.
- The user asks to finish the last release-readiness items rather than only evaluate them.

## Procedure

1. Create a timestamped backup before changing pack files.
2. Re-run the pack's structural/hardening audit first.
3. Re-run Track B behavioral acceptance against the current skill set, not against a prior snapshot.
4. If Track B reveals a methodology conflict, patch the governing skill immediately and re-evaluate the affected case before claiming pass.
5. Record the behavioral acceptance result in a durable acceptance-run report.
6. Prepare the release package:
   - bump all SKILL.md versions consistently
   - update CHANGELOG.md
   - add release notes
   - add migration notes
   - add a release gate record
   - update the acceptance suite's Last Known Results
7. Re-run structural/hardening audit after packaging.
8. Compute the commercial-readiness score only after the final audit and version consistency checks pass.
9. Final response should report exact artifacts changed, audit output summary, score, P0/P1/P2 status, and backup path.

## Pitfalls

- Do not claim the old Track B result still applies after adding skills, templates, or route rules. Re-run against the current pack state.
- Do not mark Track B PASS if one subcase failed and was merely explained. Patch the methodology, then mark the repaired case.
- Do not bump only the changed skills. Formal pack releases should have one version group unless there is an intentional multi-version compatibility policy.
- Do not leave score values inconsistent across changelog, release notes, gate record, acceptance report, and Last Known Results.
- Do not treat release packaging as cosmetic: migration notes and release-gate evidence are part of commercial readiness.
