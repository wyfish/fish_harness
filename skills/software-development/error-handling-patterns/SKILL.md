---
name: error-handling-patterns
description: "Use when designing error handling, retry, circuit breakers."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [error-handling, retry, circuit-breaker, resilience, patterns]
    related_skills: [systematic-debugging, observability-standards, dependency-migration]
---

# Error Handling Patterns

## Role

Error handling, retry, and resilience patterns. Use when designing error taxonomy, implementing retry logic, adding circuit breakers, or reviewing error handling during `dual-review`. Complements `systematic-debugging` (investigation) and `observability-standards` (monitoring).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Designing application error taxonomy
- Implementing retry logic for external calls
- Adding circuit breakers for fragile dependencies
- Reviewing error handling during dual-review
- Diagnosing cascading failures

## Error Taxonomy

| Category | Retry? | User-Visible? | Example |
|----------|--------|---------------|---------|
| **Transient** | Yes, with backoff | No (retry hides it) | Network timeout, DB deadlock |
| **Client Error** | No | Yes (fix input) | Validation failure |
| **Dependency Down** | After circuit opens | Yes (degrade) | Upstream 503 |
| **Data Corruption** | No | Yes (alert + repair) | Invariant violation |
| **Panic/Fatal** | No | Yes (500) | OOM, unrecoverable state |

## Retry: Exponential Backoff + Jitter

```python
import time, random

def retry_with_backoff(max_attempts=3, base_delay=1.0, max_delay=60.0):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            for attempt in range(max_attempts):
                try:
                    return fn(*args, **kwargs)
                except TransientError as e:
                    if attempt == max_attempts - 1:
                        raise
                    delay = min(base_delay * (2 ** attempt), max_delay)
                    jitter = delay * random.uniform(0.5, 1.5)
                    time.sleep(jitter)
        return wrapper
    return decorator
```

## Idempotency Key (non-retry-safe ops)

```python
def create_order(data, idempotency_key):
    existing = db.find_by_idempotency_key(idempotency_key)
    if existing:
        return existing  # Return cached result, no duplicate
    order = db.create(data)
    db.save_idempotency_key(idempotency_key, order.id)
    return order
```

## Circuit Breaker

Three states: **CLOSED** (normal) → **OPEN** (fail fast) → **HALF_OPEN** (probe).

```python
class CircuitBreaker:
    def __init__(self, failure_threshold=5, recovery_timeout=30):
        self.failures = 0
        self.state = "CLOSED"
        self.last_failure_time = None

    def call(self, fn, *args, **kwargs):
        if self.state == "OPEN":
            if time.time() - self.last_failure_time > self.timeout:
                self.state = "HALF_OPEN"
            else:
                raise CircuitOpenError()
        try:
            result = fn(*args, **kwargs)
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failures = 0
            return result
        except Exception:
            self.failures += 1
            self.last_failure_time = time.time()
            if self.failures >= self.threshold:
                self.state = "OPEN"
            raise
```

**Use for:** external APIs, DB connections, message queues. **Not for:** in-memory ops, local I/O.

## Graceful Degradation

```python
def get_recommendations(user_id):
    try:
        return rec_service.get(user_id)
    except RecServiceUnavailable:
        logger.warning("Recommendations unavailable, fallback to popular")
        return get_popular_items()  # Degraded but functional
```

**Hierarchy:** full feature → reduced → cached → static fallback → empty response.

## Error Logging

Every ERROR log must include: `error_type`, `retry_count`, `circuit_state`, `user_impact`, `request_id`.

```json
{
  "level": "ERROR",
  "message": "Payment service unavailable",
  "error_type": "dependency",
  "retry_count": 3,
  "circuit_state": "OPEN",
  "user_impact": "degraded",
  "request_id": "req_abc123"
}
```

## Review Checklist

- [ ] Transient errors retried with backoff + jitter
- [ ] Non-retry-safe ops use idempotency keys
- [ ] External deps have circuit breakers
- [ ] Non-critical deps have graceful degradation
- [ ] User errors don't leak stack traces or SQL
- [ ] Error codes are machine-readable and consistent

## Pitfalls

1. **Retrying without backoff** — thundering herd. Always exponential + jitter.
2. **Retrying non-idempotent ops** — double charge > failed charge.
3. **Circuit breaker on wrong layer** — only on external I/O, not in-memory.
4. **Swallowing errors** — `except: pass` hides failures. At minimum, log.
5. **Leaking internals to users** — "FK violation on orders.user_id" → "Please try again."

## Do Not

- Retry non-idempotent operations without idempotency keys
- Use blanket `except Exception: pass`
- Circuit-break in-memory operations
- Leak stack traces to users
- Retry without backoff + jitter
