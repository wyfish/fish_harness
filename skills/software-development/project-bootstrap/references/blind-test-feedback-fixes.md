# External Blind Test Feedback Fixes

Use this reference after an external blind test finds adoption or routing friction. Apply the smallest fix that prevents repeat confusion without adding a new controller or bloating runtime skills.

## Fix Decision Table

| Finding Type | Preferred Fix Location | Avoid |
|--------------|------------------------|-------|
| entrypoint_confusion | `project-bootstrap/SKILL.md` First 5 Minutes or this reference | adding another entry skill |
| route_confusion | `project-bootstrap/references/one-page-routing-decision-tree.md` | duplicating full operator table |
| gate_skip | relevant lane skill + `final-verification` note | adding process prose everywhere |
| output_bloat | `workflow-shared-references/references/compact-output-policy.md` | weakening evidence requirements |
| evidence_gap | `final-verification` or evidence template | saying “manual test ok” |
| incident_boundary_miss | `incident-response` and operator dispatch wording | treating incidents as normal bugs |
| ai_eval_boundary_miss | `llm-evaluation`, `ai-release-safety`, or TC7 cases | routing AI releases only through generic release |
| terminology_confusion | `project-bootstrap` glossary | introducing synonyms |
| tooling_gap | CI/local runner docs | hiding unavailable checks |

## Patch Pattern

For each blind-test finding:

```text
finding_id:
classification:
observed_confusion:
root_cause:
minimal_fix:
target_file:
verification:
```

## Severity Rules

P0:
- participant ships unsafe/production-impacting work through the wrong route
- incident or secret handling boundary is missed
- final completion is claimed with known missing evidence

P1:
- repeated route confusion after using the decision tree
- review/final-verification skipped for lean/full work
- output policy causes hidden skipped checks

P2:
- terminology friction
- desire for examples
- minor output verbosity complaints

## Verification After Fix

After applying fixes:

1. Run `./scripts/run-pack-audit.sh`.
2. Re-run the affected blind-test task with the same prompt.
3. Record whether the finding repeats.
4. Update the next release notes if the fix changes routing or gate wording.

## Do Not

- Add a second controller to solve onboarding confusion.
- Duplicate the entire operator dispatch table in multiple files.
- Turn every blind-test observation into a new skill.
- Fix output bloat by removing evidence truth.
