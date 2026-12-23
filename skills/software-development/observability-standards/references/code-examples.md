# Observability Code Examples

Complete copy-pasteable code for `observability-standards`. Load this reference only when you need the actual code/commands; the SKILL.md keeps the concepts, tables, and rules.

## Quick Instrument (5 minutes)

Don't write OTel boilerplate from scratch. Drop the one-line template into your project.

### Python (FastAPI/Flask)

```bash
# 1. Copy the template
cp observability-standards/templates/python/hermes_otel.py src/hermes_otel.py

# 2. Add one line to main.py
from hermes_otel import setup_observability
setup_observability(app, service_name="my-service")

# 3. Verify
python3 observability-standards/scripts/observability_enforcer.py --source-dir=src --level=L2
```

### Node.js (Express/Koa)

```bash
# 1. Copy the template
cp observability-standards/templates/node/hermes-otel.js src/hermes-otel.js

# 2. Add one line
const { setupObservability } = require('./hermes-otel');
setupObservability(app, { serviceName: 'my-service' });
```

What you get: JSON logging with trace_id, distributed tracing (OTLP), RED metrics (/metrics), health endpoints (/health + /ready), W3C context propagation. Graceful fallback if optional dependencies are missing.

Verification — `observability_enforcer.py` checks 7 dimensions at L1/L2:

```
✓ structured_logging    — structlog/pino/winston-json detected
✓ health_endpoints      — /health + /ready routes found
✓ metrics_endpoint      — prometheus_client/prom-client detected
✓ alert_definitions     — alert rules/config found
✓ trace_propagation     — trace_id/traceparent handling
✓ otel_sdk_integration  — OTel SDK imports + TracerProvider + instrumentation
  hermes_otel_usage     — template usage (advisory)
```

Template source: `observability-standards/templates/python/hermes_otel.py` (280+ lines) and `observability-standards/templates/node/hermes-otel.js` (250+ lines).

## Structured Logging Examples

Minimum fields per log entry:

```json
{
  "timestamp": "2025-06-15T10:30:00.123Z",
  "level": "INFO",
  "service": "order-service",
  "trace_id": "abc123def456",
  "message": "Order created",
  "order_id": "ord_789",
  "user_id": "usr_42",
  "duration_ms": 45
}
```

Anti-patterns:

```python
# Bad: unstructured, variable data in message
logger.info(f"User {user_id} created order {order_id}")

# Good: structured, message is static
logger.info("Order created", extra={"user_id": user_id, "order_id": order_id})
```

Request logging convention — every HTTP request produces exactly one log line at request completion:

```json
{
  "level": "INFO",
  "message": "Request completed",
  "method": "POST",
  "path": "/api/v1/orders",
  "status_code": 201,
  "duration_ms": 45,
  "user_id": "usr_42"
}
```

## Metrics Implementation (Python + prometheus_client)

```python
from prometheus_client import Counter, Histogram, Gauge, generate_latest

# RED metrics
request_count = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"]
)

request_duration = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration",
    ["method", "path"]
)

# USE metrics
db_connections_used = Gauge(
    "db_connections_used",
    "Active database connections"
)

# Business metric
orders_created = Counter(
    "orders_created_total",
    "Total orders created"
)
```

Expose at `/metrics`:

```python
@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type="text/plain")
```

## Distributed Tracing Code

```python
import uuid

def get_or_create_trace_id(request):
    trace_id = request.headers.get("X-Trace-Id")
    if not trace_id:
        trace_id = str(uuid.uuid4())
    return trace_id

# Attach to logging context for all log lines in this request
structlog.contextvars.bind_contextvars(trace_id=trace_id)
```

Span conventions: every external call is a span; span name = operation (`db.query.select_orders`, `http.get.user_service`); span attributes = key parameters (`order_id`, `user_id`, `query_timeout_ms`).

## Alert Definition Template

```yaml
alert: HighErrorRate
severity: P1
metric: rate(http_requests_total{status=~"5.."}[5m]) / rate(http_requests_total[5m])
threshold: "> 0.01 for 5 minutes"
runbook: docs/runbooks/high-error-rate.md
description: "{{ $labels.service }} error rate is {{ $value | humanizePercentage }}"
```

## Health Check Code

```python
@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
def ready():
    try:
        db.execute("SELECT 1")
        cache.ping()
        return {"status": "ready"}
    except Exception as e:
        return {"status": "not_ready", "reason": str(e)}, 503
```

## Enforcer Commands

```bash
# Standard production readiness check
python3 scripts/observability_enforcer.py --source-dir . --level L1 --json

# Minimal health-check only
python3 scripts/observability_enforcer.py --source-dir . --level L0

# Full production + SLA readiness
python3 scripts/observability_enforcer.py --source-dir . --level L2
```

## SLA Tracker Commands (multi-developer teams)

```bash
# Initialize SLA configuration
python3 team-coordination/scripts/sla_tracker.py init

# Full SLA report (7-day window)
python3 team-coordination/scripts/sla_tracker.py report --json

# Check specific SLO
python3 team-coordination/scripts/sla_tracker.py check --slo review_latency
```

The SLA tracker logs events to `.hermes/state/sla_events.jsonl`. Pair with `review_notifier.py` for automated review-request alerts; integrate into CI via cron (see `team-coordination/references/async-task-pattern.md`).
