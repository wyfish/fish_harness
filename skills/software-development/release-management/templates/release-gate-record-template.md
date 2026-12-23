# Release Gate Record Template

Use this template when cutting a release, running a release candidate, or approving production deployment.

```text
Release Gate Record
artifact_id: REL-<YYYYMMDD>-<version>
release_version: <vX.Y.Z>
release_type: patch | minor | major | prerelease
release_manager: <agent|human>
repo: <repo/path>
commit_or_tag: <sha|tag>
created_at: <timestamp>

change_summary:
  added:
    - <entry>
  changed:
    - <entry>
  fixed:
    - <entry>
  security:
    - <entry>
  breaking_changes:
    - <entry or none>

pre_release_gates:
  ci_status: PASS | FAIL | NOT RUN
  test_status: PASS | FAIL | NOT RUN
  e2e_status: PASS | FAIL | NOT APPLICABLE
  security_review: PASS | FAIL | NOT RUN
  compliance_evidence: PASS | FAIL | NOT APPLICABLE
  migration_forward: PASS | FAIL | NOT APPLICABLE
  migration_rollback: PASS | FAIL | NOT APPLICABLE
  changelog_updated: PASS | FAIL
  version_bumped: PASS | FAIL

risk_and_rollout:
  deployment_strategy: rolling | blue-green | canary | feature-flag | manual
  blast_radius: <users/services/data affected>
  feature_flags:
    - <flag or none>
  rollback_plan:
    trigger: <metric or condition>
    action: <specific rollback step>
    expected_time_to_restore: <duration>
  observability:
    dashboards: <links or paths>
    alerts: <alerts to watch>
    business_metrics: <metrics to compare>

post_deploy_verification:
  health: PASS | FAIL | PENDING
  error_rate: PASS | FAIL | PENDING
  latency: PASS | FAIL | PENDING
  business_metric: PASS | FAIL | PENDING
  incident_watch_window: <duration>

verdict: READY | NOT READY | RELEASED | ROLLED BACK
next: <cut tag|deploy|fix blockers|watch metrics|rollback>
```

Rules:
- Do not mark `READY` if CI, security, required E2E, migration, changelog, or rollback plan gates are missing.
- Do not mark `RELEASED` until post-deploy verification has evidence.
- For data migrations, include repair evidence when rollback is not mechanically reversible.
