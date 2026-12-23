# Alert Threshold Reference

## Alert Severity Levels

| Severity | Response Time | Channel | Examples |
|----------|--------------|---------|----------|
| P0 (Critical) | ≤ 15 min | PagerDuty + Slack @channel | Service down, data loss, auth broken |
| P1 (High) | ≤ 1 hour | Slack @team | Latency spike, error rate >5%, degraded |
| P2 (Medium) | ≤ 24 hours | Slack thread | Single user issue, non-critical degradation |
| P3 (Low) | Next sprint | Jira ticket | Cosmetic, non-user-facing |

## Recommended Alert Rules

### Latency
```
- p99 latency > 500ms for 5 min → P1
- p99 latency > 2s for 2 min → P0
```

### Error Rate
```
- error_rate > 1% for 5 min → P2
- error_rate > 5% for 2 min → P1
- error_rate > 10% for 1 min → P0 (immediate)
```

### Capacity / Saturation
```
- CPU > 80% for 10 min → P2
- Memory > 85% for 10 min → P2
- Disk > 90% → P2 (immediate warning)
- Connection pool > 80% → P2
```

### Health Check
```
- /health returns non-200 for 30s → P1
- /ready returns non-200 → P0 (load balancer stops routing)
```

## Escalation Paths

```
P0 Alert → On-call (15 min) → Team Lead (30 min) → Engineering Manager (60 min)
P1 Alert → On-call (1 hour) → Team Lead (4 hours)
P2 Alert → Team channel → Assignee next business day
```

## Runbook Template Link

Every alert must link to a runbook in `docs/runbooks/<service>/<alert-name>.md`.

Runbook minimum:
- Symptoms
- Immediate mitigation steps
- Root cause diagnosis procedure
- Permanent fix checklist
- Rollback instructions (if applicable)

## Validation

This reference is scannable by `observability_enforcer.py --level L1` (checks for alert definitions in code or config files).