# Evidence Matrix Template

Use this template in final verification, compliance audits, release records, and commercial customer evidence packs.

```text
Evidence Matrix
artifact_id: EV-<YYYYMMDD>-<short-name>
project: <project/repo>
revision: <commit/deploy id>
environment: <local | preview | staging | production>
verified_by: <agent/person>
verified_at: <timestamp + timezone>
source_artifacts: <spec, plan, PR, ticket, incident, release>
```

| Acceptance / Control | Required Evidence Type | Evidence Artifact | Result | Gap / Risk | Owner |
|---|---|---|---|---|---|
| <criterion or control> | test output / screenshot / trace / log / approval / runbook / audit log | <path, URL, command output ref> | PASS / FAIL / NOT RUN / N/A | <none or explicit gap> | <owner> |

Use the complete accepted plan AC set (or exact registered slice with full root aggregation), with original source references and assumptions separate. Per AC, cite actual observed behavior or an explicit unmet/unknown gap; a reviewer-self-declared smaller matrix cannot establish completeness.

For affected state/permission/persistence/retry invariants, include one decisive counterexample with command/observation or an applicable existing execution reference. Critical journeys retain one whole-journey AC/owner, terminal-state readback (including a later read/refresh when persistence matters), and a few UX task observations: starting state, success recognition, error and recovery. Screenshots/traces support those observations.

Keep three conclusions separate: static specification coverage; actually executed behavior with disclosed environment/scope; commercial/deployed delivery with applicable release evidence. Static-only is behavioral NOT RUN, and a TODO/CRUD smoke or internal score cannot prove complex payment/auth/concurrency or production readiness.

## Evidence Types

- `test_output`: exact command and output summary.
- `e2e_artifact`: screenshot, trace, video, browser console/network evidence.
- `log_or_metric`: dashboard snapshot, query, alert recovery, trace ID.
- `review_record`: human review, dual-review verdict, reviewer, revision.
- `approval_record`: approver, time, authority, scope.
- `release_record`: deploy ID, CI run, rollout method, rollback path.
- `runbook_evidence`: runbook executed, operator, result, timestamp.
- `audit_log`: immutable event record or query result.
- `compliance_control`: control owner, evidence period, exception status.

## Blocker Labels

When evidence is missing, use these canonical blocker labels (from shared-status-templates.md):
- `evidence_type_missing`: required evidence type not present for an acceptance criterion.
- `non_code_evidence_missing`: screenshot, runbook, operational confirmation, or other non-code evidence absent.
- `next`: points to the narrowest action that would resolve the gap.

## Rules

- Evidence must identify the revision and environment.
- L2/L3 evidence names the accepted plan's package/workspace/cross-check commands and actual collected/passing IDs; a subset or two report files cannot upgrade scope. Retain a distinct real historical baseline and compare prior passing IDs, disclosing historical failures/dependency differences.
- Cwd may be a declared safe candidate subproject (full workspace stays at root); generated artifacts use current runner's runtime-allowed scratch outside candidate/evidence. Identical inputs replay once per evaluation, each report remains validated, and every independent final/archive invocation replays again.
- Evidence must be reproducible or preserved as an artifact.
- Screenshots/traces must include enough context to prove the target flow.
- `NOT RUN`, `N/A`, and skipped checks require reasons.
- Stale review or stale deploy evidence does not satisfy current revision.
