---
name: performance-testing
description: "Load tests, benchmarking, profiling, performance baselines."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [performance, load-testing, benchmarking, profiling, latency, throughput]
    related_skills: [observability-standards, ci-cd-integration, final-verification]
---

# Performance Testing

## Role

Performance test design and execution standards. Use when adding load tests, profiling a slow endpoint, or setting performance acceptance criteria. Complements `observability-standards` — this skill covers intentional testing, not production monitoring.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Adding a load test for a new or changed endpoint
- Diagnosing a performance regression
- Setting performance budgets for acceptance criteria
- Profiling a slow code path
- Adding performance checks to CI

## Four Load Test Patterns

| Pattern | What It Tests | Duration | Ramp |
|---------|--------------|----------|------|
| **Ramp-up** | Find breaking point. Increase load until errors appear. | Until break | Gradual |
| **Soak** | Memory leaks, connection pool exhaustion. Sustained moderate load. | 2-24 hours | Immediate to target |
| **Spike** | Recovery from sudden traffic surge. Jump from idle to peak. | 5-15 min | Instant |
| **Stress** | Behavior beyond expected peak. How does it degrade? | Until break | Fast |

Start with ramp-up. That tells you where the system breaks. Then soak test at 70% of the breaking point.

## Load Test Design

Define these BEFORE running any test:

```
Target: POST /api/v1/orders
Expected peak: 100 req/s
Test levels:
  - Baseline: 10 req/s (idle)
  - Target:  100 req/s (peak)
  - Stress:  200 req/s (2x peak)
  - Soak:    70 req/s for 4 hours

Acceptance criteria:
  - p95 latency < 200ms at target load
  - p99 latency < 500ms at target load
  - Error rate < 0.1% at target load
  - No memory growth > 10MB/hour during soak
  - CPU < 70% at target load
```

### Tools by Language

**Python:**
```bash
pip install locust
# locustfile.py
from locust import HttpUser, task, between

class OrderUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def create_order(self):
        self.client.post("/api/v1/orders", json={
            "items": [{"product_id": "prod_123", "quantity": 1}],
            "shipping_address_id": "addr_456"
        })
```
Run:
```bash
locust -f locustfile.py --host https://staging.example.com --users 100 --spawn-rate 10
```

**Node.js:**
```bash
npm i -D k6
# or: brew install k6 (for CLI usage)
```
```javascript
// k6-script.js
import http from 'k6/http';
import { check, sleep } from 'k6';

export const options = {
    stages: [
        { duration: '30s', target: 10 },   // ramp to 10 users
        { duration: '1m',  target: 100 },  // ramp to 100 users
        { duration: '1m',  target: 100 },  // stay at 100
        { duration: '30s', target: 0 },    // ramp down
    ],
    thresholds: {
        'http_req_duration': ['p(95)<200', 'p(99)<500'],
        'http_req_failed': ['rate<0.001'],
    },
};

export default function () {
    const res = http.post('https://staging.example.com/api/v1/orders', JSON.stringify({
        items: [{ product_id: 'prod_123', quantity: 1 }],
    }), { headers: { 'Content-Type': 'application/json' } });
    check(res, { 'status is 201': (r) => r.status === 201 });
    sleep(1);
}
```
Run:
```bash
k6 run k6-script.js
```

**Go:**
Use built-in `testing.B` for benchmarks:
```go
func BenchmarkCreateOrder(b *testing.B) {
    for i := 0; i < b.N; i++ {
        createOrder(orderRequest{...})
    }
}
```
```bash
go test -bench=. -benchmem -benchtime=10s ./...
```

## Profiling

### Python
```bash
# CPU profile
python -m cProfile -o output.prof script.py
# View with snakeviz
pip install snakeviz && snakeviz output.prof

# Memory: use memray or tracemalloc
python -m memray run --output memory.bin script.py
python -m memray flamegraph memory.bin
```

### Node.js
```bash
# CPU profile
node --cpu-prof --cpu-prof-dir=/tmp script.js
# View in Chrome DevTools → Performance → Load Profile

# Heap snapshot
node --heapsnapshot --heapsnapshot-dir=/tmp script.js
```

### Go
```bash
# CPU profile
go test -bench=. -cpuprofile=cpu.prof
go tool pprof cpu.prof

# Memory
go test -bench=. -memprofile=mem.prof
go tool pprof mem.prof
```

## Performance in CI

Add a performance benchmark step that compares against the baseline:

```yaml
# In .github/workflows/ci.yml
perf:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - name: Run benchmarks
      run: go test -bench=. -benchmem -count=5 ./... | tee bench.txt
    - name: Check for regression
      run: benchstat base-bench.txt bench.txt
      # benchstat reports if any benchmark is significantly slower
```

**Performance regression definition:**
- >10% slower on any benchmark → BLOCK merge
- >5% slower → FILE issue, approved merge allowed
- <5% slower → note in PR

## SLO-Based Acceptance Criteria

Tie performance tests to SLOs:

```
SLO: POST /api/v1/orders
  latency_p95: 200ms
  latency_p99: 500ms
  availability: 99.9%
  error_budget_per_month: 43m (0.1% of 720h)

Acceptance criteria for this release:
  - Locust test at 100 req/s: p95 < 200ms, p99 < 500ms
  - Soak test at 70 req/s for 4h: no memory leak, CPU < 70%
  - CI benchmark vs baseline: <5% regression
```

## Pitfalls

1. **Running load tests against production without throttling.** Always test against staging with production-scale data. If you must test against production, use <1% of traffic.

2. **Testing with 10 concurrent users when peak is 10,000.** Load tests must match real traffic patterns. 10 users on a dev laptop tells you nothing about production behavior.

3. **Ignoring the database in performance tests.** The database is usually the bottleneck. Test with production-scale data volume, not a dev DB with 100 rows.

4. **Not warming up before measuring.** JIT compilation, connection pool filling, and cache warming all affect initial measurements. Discard the first 30 seconds of load test data.

5. **Average latency as the only metric.** p95 and p99 are what users actually experience. One slow request in a thousand ruins the experience for that user even if the average looks fine.

## Do Not

- Ship a new endpoint without performance acceptance criteria
- Rely on "it felt fast in dev" as performance evidence
- Run soak tests for less than 2 hours (memory leaks need time to surface)
- Ignore a 5% benchmark regression because "it's just 5%"
- Test performance without monitoring: always have dashboards up during the test