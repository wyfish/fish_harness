# Alert Runbook Template

Use this template for every production alert. One file per alert at `docs/runbooks/<alert-name>.md`.

Copy, fill in, and link from your alert definitions.

---

# Runbook: <alert-name>

**Alert:** <alert name as defined in monitoring system>
**Severity:** P0 / P1 / P2 / P3
**Service:** <service-name>
**Owner:** <team or on-call rotation>
**Last updated:** <date>

## What Triggers This Alert

<Describe in plain language what condition causes this alert to fire.>

**Metric:** `<PromQL or Datadog query>`
**Threshold:** `<value> for <duration>`
**Example:** "Error rate exceeds 1% for 5 consecutive minutes across all instances."

## Impact

- **User impact:** <what users experience when this alert is true>
- **Business impact:** <revenue, SLA, compliance impact>
- **Affected components:** <which services/endpoints are degraded>

## First Response (5 minutes)

1. **Acknowledge the alert** in PagerDuty/Opsgenie
2. **Check the dashboard:** <link to service dashboard>
3. **Verify the impact:**
   - Are users reporting issues?
   - Is this a real incident or a false alarm?
   - Check recent deploys: `git log --oneline -5`
4. **If false alarm:** note the reason, silence if needed, create a ticket to fix the alert
5. **If real incident:** declare severity in #incidents channel, continue to Diagnosis

## Diagnosis (15 minutes)

1. **Check logs:**
   ```
   # Filter for ERROR/FATAL in the affected time window
   # <log query or dashboard link>
   ```

2. **Check dependencies:**
   - Database: <health check command or dashboard link>
   - Cache: <health check command or dashboard link>
   - Upstream services: <dashboard links>
   - Message queue: <dashboard link>

3. **Check recent changes:**
   ```
   git log --oneline --since="2 hours ago"
   # Compare with deploy history
   ```

4. **Common causes:**
   - <cause 1> → <symptom> → <fix>
   - <cause 2> → <symptom> → <fix>
   - <cause 3> → <symptom> → <fix>

## Mitigation

### Option A: Rollback (fastest, always try first)
```
# How to rollback the most recent deploy
<exact rollback command or procedure>
```

### Option B: Feature Flag Disable
```
# If the issue is behind a feature flag
<exact flag disable command or procedure>
```

### Option C: Traffic Drain
```
# Drain traffic from affected instance/region
<exact drain command or procedure>
```

### Option D: Manual Fix
```
# If no rollback/flag/drain is possible
<exact fix procedure, including SQL queries or config changes>
```

## Verification

After mitigation:
1. **Check the alert:** is the firing condition resolved?
2. **Check the dashboard:** are metrics returning to baseline?
3. **Run health checks:**
   ```
   curl -s https://<service>/health | jq .
   curl -s https://<service>/ready | jq .
   ```
4. **Test the critical user journey:** <manual test steps or automated test command>
5. **Confirm with users/stakeholders** if customer-facing

## Escalation

If not resolved within **<time> minutes**:
- **Escalate to:** <team, Slack channel, phone number>
- **Secondary contact:** <name, role, contact>
- **Incident commander:** <who takes over>

## Post-Incident

After resolution:
1. **Update this runbook** with what you learned
2. **Create a postmortem ticket** if severity was P0 or P1
3. **Update the alert threshold** if it fired but required no action
4. **Add a regression test** if the root cause was a code bug

## Related Runbooks

- <link to related runbook 1>
- <link to related runbook 2>

## Last 3 Incidents

| Date | Duration | Root Cause | Mitigation | Runbook Updated? |
|------|----------|------------|------------|-----------------|
| <date> | <N minutes> | <cause> | <action> | ✅ / ❌ |
| <date> | <N minutes> | <cause> | <action> | ✅ / ❌ |
| <date> | <N minutes> | <cause> | <action> | ✅ / ❌ |
