# SLO / SLI Definition Template

Use this template to define Service Level Objectives (SLOs) and their underlying
Service Level Indicators (SLIs) for any production service. One file per service.

Copy to `docs/slos/<service-name>.md` and fill in.

---

# SLO: <service-name>

**Owner:** <team or individual>
**Review cadence:** monthly
**Last reviewed:** <date>

## Service Overview

- **What it does:** <one sentence>
- **Critical user journey:** <the key flow users care about>
- **Dependencies:** <critical upstream/downstream services>

---

## SLI Definitions

### SLI 1: Availability

| Field | Value |
|-------|-------|
| **What we measure** | Proportion of successful requests to total requests |
| **Where we measure** | Load balancer / API gateway / service-level metrics |
| **Success criteria** | HTTP 2xx, 3xx, or specific 4xx (e.g., 404 is expected for unknown resources) |
| **Measurement window** | Rolling 28 days |
| **SLI query** | `sum(rate(http_requests_total{status=~"2..|3..|404"}[28d])) / sum(rate(http_requests_total[28d]))` |

### SLI 2: Latency

| Field | Value |
|-------|-------|
| **What we measure** | p95 latency of the critical user journey |
| **Where we measure** | Server-side request duration histogram |
| **Measurement window** | Rolling 28 days |
| **SLI query** | `histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket{path="/api/v1/orders"}[28d])) by (le))` |

### SLI 3: Error Rate

| Field | Value |
|-------|-------|
| **What we measure** | Proportion of 5xx responses |
| **Where we measure** | Service-level HTTP metrics |
| **Measurement window** | Rolling 28 days |
| **SLI query** | `sum(rate(http_requests_total{status=~"5.."}[28d])) / sum(rate(http_requests_total[28d]))` |

### SLI 4: <custom-business-metric>

| Field | Value |
|-------|-------|
| **What we measure** | <e.g., order processing success rate, payment confirmation rate> |
| **Where we measure** | <application metrics endpoint> |
| **Measurement window** | Rolling 28 days |
| **SLI query** | <PromQL / Datadog query> |

---

## SLO Targets

| SLI | Target | Window | Rationale |
|-----|--------|--------|-----------|
| Availability | 99.9% | 28 days | Three nines — allows ~43 min downtime/month |
| Latency (p95) | < 500ms | 28 days | User expectation for interactive flows |
| Error Rate | < 0.5% | 28 days | Errors above 0.5% indicate systemic issue |
| <custom> | <target> | <window> | <why this number> |

---

## Error Budget

| SLI | Monthly Budget | Burn Rate Alert |
|-----|---------------|-----------------|
| Availability | 43 minutes downtime | >5% budget burned in 1 hour → page |
| Latency (p95) | 1.2 hours above threshold | >10% budget burned in 1 hour → ticket |
| Error Rate | 3.6 hours elevated errors | >5% budget burned in 1 hour → page |
| <custom> | <budget> | <alert> |

---

## Alerting Rules

| Alert | Severity | Condition | Runbook |
|-------|----------|-----------|---------|
| HighErrorRate | P1 | Error rate >1% for 5 min | `docs/runbooks/high-error-rate.md` |
| HighLatency | P1 | p95 > 2x baseline for 10 min | `docs/runbooks/high-latency.md` |
| ErrorBudgetBurn | P0 | >5% monthly budget burned in 1h | `docs/runbooks/error-budget-burn.md` |
| AvailabilityDrop | P0 | Availability < 99% for 5 min | `docs/runbooks/availability-drop.md` |

---

## SLI Measurement Implementation

```python
# Example: Prometheus metrics for SLI tracking
from prometheus_client import Counter, Histogram

# HTTP metrics (covers Availability + Error Rate SLI)
http_requests = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"]
)

# Latency histogram (covers Latency SLI)
http_duration = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "path"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)
```

---

## Review Checklist

- [ ] SLIs map to real user pain (not just what's easy to measure)
- [ ] SLO targets are achievable (not aspirational)
- [ ] Error budgets are monitored and alerts are configured
- [ ] Every alert links to a runbook
- [ ] Burn rate alerts exist for every SLO
- [ ] SLO document is reviewed monthly and updated when service changes
