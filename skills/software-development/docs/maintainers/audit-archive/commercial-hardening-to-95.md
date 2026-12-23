# Commercial Hardening to ~95

Use this playbook when a software-development workflow pack already passes structural and hardening audits around the low-90s, and the goal is to approach commercial-grade readiness without adding narrow one-off skills.

## Trigger

Apply when:
- Structural audit has no P0/P1 issues.
- Core SDLC, review, verification, security, observability, incident, and E2E skills already exist.
- Remaining score gap is commercial adoption, auditability, team operation, or release packaging rather than methodology absence.

## Upgrade Pattern

1. Preserve a rollback point before edits.
   - Create a timestamped archive of the pack root.
   - Record current skill count, versions, and audit result.

2. Productize onboarding.
   - Add reusable templates under `project-bootstrap/templates/`:
     - commercial adoption checklist
     - team rollout playbook
   - Patch `project-bootstrap/SKILL.md` to point to them.

3. Standardize evidence artifacts.
   - Add templates for final verification, compliance, security, and release evidence.
   - Patch the owning skills so commercial/audit-facing work uses the templates instead of ad hoc prose.
   - Keep template outputs explicit about scope, revision, environment, evidence path, result, gaps, waivers, and next action.

4. Add multi-session/team-state protocol.
   - Put durable coordination details under `team-coordination/references/`.
   - Cover artifact locks, ownership, stale locks, conflict handling, and audit trail.
   - Patch `team-coordination/SKILL.md` to make the protocol discoverable.

5. Automate pack self-audit.
   - Add a CI template under `ci-cd-integration/templates/` that invokes the pack’s commercial hardening audit script.
   - Patch `ci-cd-integration/SKILL.md` and `workflow-pack-acceptance-suite/SKILL.md` to reference the CI path.

6. Update acceptance-suite snapshot.
   - Record current structural/hardening results, commercial hardening additions, P0/P1/P2 status, and score band.
   - State clearly whether Track B behavioral acceptance was fully rerun or only inherited from an earlier run.

7. Re-run audits after every patch batch.
   - Use the re-runnable audit script from `workflow-pack-acceptance-suite/scripts/` when available.
   - Fix any missing support refs, title drift, malformed tables, stale related skills, or suspicious stubs before final scoring.

## Scoring Guidance

A pack can be rated around 94/100 when:
- Structural audit passes.
- Hardening audit passes.
- Commercial onboarding templates exist.
- Evidence templates exist for verification, compliance, security, and release gates.
- Team state/lock protocol exists.
- CI automation exists for pack self-audit.
- P0 and P1 are zero.

Do not claim 95+ purely from structural/hardening results if the current pack state has not had a full Track B behavioral acceptance rerun. Keep the remaining gap explicit: current-state Track B rerun and formal release/changelog/version packaging.

## Pitfalls

- Adding one-off session-specific skills instead of class-level templates and references.
- Inflating the score to 95+ without rerunning behavioral acceptance after material pack edits.
- Updating support files but forgetting to patch the owning SKILL.md reference table or usage section.
- Treating audit automation as complete before the CI template points to a re-runnable script.
- Letting Last Known Results become a living claim instead of a dated snapshot.
