# Permission Enforcer (Fast-Path Gate)

Before executing fast-path work, run the permission enforcer check. **MUST call** `scripts/permission_enforcer.py` with the appropriate flags; the script returns structured JSON with an ALLOWED/DENIED verdict — do not substitute manual judgment. If DENIED, transfer the enforcer output to the escalation handoff.

## Usage

```bash
python3 scripts/permission_enforcer.py --single-surface --local-scope --clear-acceptance \
    --low-risk --no-auth-surface --no-retry-logic --no-default-change \
    --no-ops-signal --no-billing --no-migration --verifiable --no-hidden-coupling
```

## Enforcer Checks (12)

| Check | Condition | Deny Reason |
|-------|-----------|-------------|
| `single_surface` | Work touches exactly one behavior unit | `multi_surface` — more than one behavior unit affected |
| `local_scope` | No cross-module/service/external dependency change | `non_local` — crosses module/service boundary |
| `clear_acceptance` | Acceptance explicit and directly verifiable | `interpretive` — subjective or needs judgment |
| `low_risk` | Failure impact local, correction cheap | `elevated_risk` — affects users/data/auth/billing/ops |
| `no_auth_surface` | No permissions/auth/access-control change | `auth_surface` — authN/authZ changed |
| `no_retry_logic` | No retry/idempotency/fallback change | `retry_surface` — retry/fallback behavior changed |
| `no_default_change` | No default value/flag/config change | `config_surface` — runtime default changed |
| `no_ops_signal` | No logging level/alert threshold/ops signal change | `ops_signal` — observability signal changed |
| `no_billing` | No pricing/billing/policy computation change | `billing_surface` — billing/policy changed |
| `no_migration` | No rollout/migration/upgrade-path change | `migration_surface` — rollout/migration path changed |
| `verifiable` | Local validation available after change | `unverifiable` — no local validation possible |
| `no_hidden_coupling` | No hidden dependency to another surface | `hidden_coupling` — unexpected coupling revealed |

## Enforcer Output

```text
permission_enforcer:
  tool: fast-path-execution
  checks_run: 12
  checks_passed: <N>
  checks_failed: <N>
  failed_checks:
    - <check_name>: <deny_reason>
  verdict: ALLOWED | DENIED
  next: execute | escalate_to_lean | escalate_to_full
```

If DENIED, the failed checks become the concrete upgrade triggers for the lean or full route.
