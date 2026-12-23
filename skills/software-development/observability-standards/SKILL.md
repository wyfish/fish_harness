---
name: observability-standards
description: "Logging, metrics, tracing, health checks, alerting for services."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [observability, logging, metrics, tracing, alerting, monitoring, health-checks]
    related_skills: [final-verification, release-management, incident-response]
---

# Observability Standards

## Role

Observability setup and review standards. Use when instrumenting a service or reviewing instrumentation during `dual-review`. Does not replace `final-verification` — it defines what "observable" means for acceptance criteria.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Setting up structured logging in a new service
- Adding metrics to an existing endpoint or background job
- Configuring alerts for a service
- Diagnosing a production issue that lacks observability data
- Reviewing a service's observability coverage

## Quick Instrument (5 minutes)

**Don't write OTel boilerplate from scratch.** Drop the one-line template into your project:

Copy-paste templates, the 7-dimension enforcer output, and template source line counts: `references/code-examples.md`.

## Four Pillars

Every service must have four observability pillars. If one is missing, the service is not production-ready.

| Pillar | Question It Answers |
|--------|-------------------|
| Logging | What happened at this specific moment? |
| Metrics | How is the system behaving in aggregate? |
| Tracing | How did a single request flow through the system? |
| Alerting | What requires human attention right now? |

## 1. Structured Logging

Always structured (JSON). Never plain text.

**Minimum fields per log entry:**

> Example JSON entry: `references/code-examples.md`.

**Field conventions:**
- `timestamp`: ISO 8601 with milliseconds, UTC
- `level`: DEBUG / INFO / WARN / ERROR / FATAL
- `service`: consistent service name across all logs from this process
- `trace_id`: propagated from incoming request headers; generated if missing
- `message`: human-readable, one sentence, never includes variable data (that goes in fields)
- All business-specific fields (`order_id`, `user_id`) in snake_case

**Log levels:**
| Level | Use When |
|-------|----------|
| ERROR | Something failed that needs human attention. A pagable event. |
| WARN | Something unexpected but the system recovered. Degraded but not broken. |
| INFO | Key business events: order created, payment processed, user registered. |
| DEBUG | Developer-level detail. Off in production. |

**Anti-patterns:** see `references/code-examples.md`.

**Request logging convention:** every HTTP request produces exactly one log line at completion — example: `references/code-examples.md`.

## 2. Metrics

### RED Method (for every endpoint)

| Metric | What | Alert When |
|--------|------|------------|
| Rate | Requests per second | Sudden drop to 0 or spike >3x baseline |
| Errors | Percentage of 5xx responses | >1% for 5 minutes |
| Duration | p50, p95, p99 latency | p95 > 2x baseline for 5 minutes |

### USE Method (for every resource)

| Metric | What | Alert When |
|--------|------|------------|
| Utilization | CPU, memory, disk, connection pool % | >80% for 10 minutes |
| Saturation | Queue depth, goroutines, thread pool wait | Queue growing (not draining) |
| Errors | Resource-level errors (connection refused, OOM) | Any occurrence |

### Business Metrics

These are service-specific and map directly to acceptance criteria:
- Orders created per minute
- Payments processed, payment failure rate
- User signups, signup completion rate
- Background job completion rate and latency

Implementation (Python with prometheus_client): full code in `references/code-examples.md`.

## 3. Distributed Tracing

Propagate `trace_id` across all service boundaries.

**Header propagation:**
- Incoming: read `X-Trace-Id` or `traceparent` (W3C)
- Outgoing: forward the same header to all downstream calls
- Generated: if no incoming header, generate a UUID

> Full code: `references/code-examples.md`.

**Span conventions:**
- Every external call (database query, HTTP to another service, message queue publish) is a span
- Span name = operation: `db.query.select_orders`, `http.get.user_service`
- Span attributes = key parameters: `order_id`, `user_id`, `query_timeout_ms`

## 4. Alerting

### Alert Severity

| Severity | Response | Example |
|----------|----------|---------|
| P0 - Critical | Page on-call immediately. Wake them up. | Service down, payments failing, data loss |
| P1 - High | Page on-call during business hours. | Error rate >5%, p95 latency >10s |
| P2 - Medium | Create ticket. Resolve within 24h. | Disk >80%, minor feature broken |
| P3 - Low | Note in dashboard. Fix when convenient. | Non-critical deprecation warning |

### Alert Definition Template

Every alert must be defined BEFORE it fires:

> Full template: `references/code-examples.md`.

**Rules:**
- Every alert links to a runbook
- Thresholds have both a value AND a duration (to avoid flapping)
- P0 alerts wake someone up — be sure they deserve it
- Alerts that fire and self-resolve within the duration window are suppressed

### Alert Hygiene

- After any alert fires and is resolved, update the runbook
- Alerts that fired but required no action → adjust threshold or remove
- Alerts that didn't fire during a real incident → threshold is too loose
- Review alert effectiveness monthly: which fired, which were actionable, which are noise

## 5. Health Checks

Three endpoints:

| Endpoint | Purpose | Checks |
|----------|---------|--------|
| `/health` | Load balancer liveness | Process is running. Always returns 200. |
| `/ready` | Readiness probe | Can serve traffic. Checks DB connection, cache, critical deps. |
| `/health/deep` | Internal diagnostics | Full dependency check, disk space, queue depth. Not exposed to LB. |

> Full code: `references/code-examples.md`.

## Observability Review Checklist (for dual-review / final-verification)

- [ ] All logs are structured JSON with timestamp, level, service, trace_id
- [ ] Every HTTP endpoint has request count, error rate, and duration metrics
- [ ] Business metrics exist for key acceptance criteria
- [ ] Trace IDs propagate across all service boundaries
- [ ] Alerts have defined thresholds, durations, severity, and linked runbooks
- [ ] `/health`, `/ready`, and `/health/deep` endpoints exist
- [ ] Health checks fail realistically — a dead database returns 503 from `/ready`

## Observability Enforcer (v2.7)

Before claiming observability readiness, **MUST run** `scripts/observability_enforcer.py` with the appropriate level. Returns structured JSON with SATISFIED/UNSATISFIED verdict — do not substitute human judgment.

> Commands: `references/code-examples.md`.

## Team SLA Tracking (v3.1)

For multi-developer teams, use `team-coordination/scripts/sla_tracker.py` to track
review latency, merge latency, task velocity, and blocker resolution against
configurable SLO thresholds:

> Commands: `references/code-examples.md`.

The SLA tracker logs events to `.hermes/state/sla_events.jsonl`. Pair with
`review_notifier.py` for automated review-request alerts. Integrate both into
CI via cron jobs (see `team-coordination/references/async-task-pattern.md`).

Checks per level:
- **L0 (minimal):** structured logging detection, health endpoint exists
- **L1 (standard):** L0 + metrics endpoint (prometheus_client), alert definitions
- **L2 (production):** L1 + trace ID propagation across service boundaries

If UNSATISFIED, the observability surface is not production-ready — fix the missing checks before final-verification.

## Pitfalls

1. **Logging variable data in the message field.** "Order 123 created for user 456" vs `message: "Order created"` with `order_id: 123, user_id: 456`. The second is queryable; the first requires regex.

2. **Alerting on symptoms without a runbook.** If the alert fires at 3 AM and the runbook says "investigate," the on-call engineer is now debugging from scratch. Every alert must have a documented first response.

3. **Not testing health checks under failure.** A `/ready` that always returns 200 even when the database is down defeats the purpose. Test by killing the DB and confirming the probe fails.

4. **Metrics without percentiles.** Average latency hides the 1% of requests taking 30 seconds. Always report p50, p95, p99.

5. **Alert fatigue.** Too many low-severity alerts → people ignore all alerts. Every alert that isn't actionable should be removed or downgraded.

## Do Not

- Ship a service without `/health` and `/ready` endpoints
- Use `print()` or plain-text logging in production code
- Create an alert without a linked runbook
- Report average latency without percentiles
- Let a service pass `final-verification` without observability evidence for its acceptance criteria

## Templates

- `templates/alerting-reference.md`: Alert severity definitions, threshold recommendations, escalation paths, and runbook template link. Scannable by `observability_enforcer.py`.
- `templates/otel-integration-example.md`: OpenTelemetry setup examples for Python/FastAPI and Node.js/Express with trace propagation and correlation ID logging.
- `templates/slo-template.md`: Service Level Objective (SLO) definition template. Covers SLI definitions (availability, latency, error rate, custom business metrics), SLO targets, error budgets, burn rate alerts, and implementation examples. One file per service at `docs/slos/<service>.md`.
- `templates/dashboard-template.md`: Grafana and Datadog dashboard JSON templates. Pre-configured panels for request rate, error rate, latency percentiles, availability SLO, error budget, resource utilization, DB connection pool, business metrics, and active alerts. Copy and customize per service.
- `templates/alert-runbook-template.md`: Production alert runbook template. Covers trigger conditions, impact assessment, first response (5 min), diagnosis (15 min), mitigation options (rollback/flag/drain/manual fix), verification steps, escalation path, post-incident actions, and incident history log. One file per alert at `docs/runbooks/<alert>.md`.