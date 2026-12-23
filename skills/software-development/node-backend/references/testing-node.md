# Node.js Testing

Load on demand for deep testing patterns. SKILL.md keeps the summary checklist.

## Test Runner: Vitest vs Jest

| Aspect | Vitest | Jest |
|--------|--------|------|
| Speed | Fast (ESM native, esbuild) | Slower (babel) |
| TS support | Native (esbuild) | Via babel/ts-jest |
| API | Jest-compatible | — |
| Default | New projects | Legacy / React Native |

**Default:** Vitest for new Node/TS projects (Jest-compatible API, faster, native ESM). `node:test` (built-in) for zero-dependency minimal cases.

```typescript
// vitest.config.ts
import { defineConfig } from "vitest/config";
export default defineConfig({
  test: {
    environment: "node",
    coverage: { provider: "v8", reporter: ["text", "json-summary"] },
    // fake timers, globals, setup files, etc.
  },
});
```

## Unit Test Patterns

```typescript
import { describe, it, expect, vi, beforeEach } from "vitest";
import { OrderService } from "./orders.service";

describe("OrderService", () => {
  it("calculates total from items", () => {
    const svc = new OrderService();
    expect(svc.calcTotal([{ price: 10, qty: 2 }])).toBe(20);
  });
});
```

### Mocking

```typescript
// Mock a module
vi.mock("./prisma", () => ({
  prisma: { order: { findMany: vi.fn() } },
}));

// Spy on a method
const spy = vi.spyOn(repo, "save");
expect(spy).toHaveBeenCalledWith(expect.objectContaining({ id: 1 }));

// Mock a function with a return value
vi.fn().mockResolvedValue({ id: 1, status: "PENDING" });

// Reset between tests
beforeEach(() => vi.clearAllMocks());
```

**Rules:** mock at the boundary (DB client, HTTP, external services), never your own service logic; assert on calls (`toHaveBeenCalledWith`), not just "no error"; `vi.clearAllMocks()` in `beforeEach` to avoid cross-test leakage.

## HTTP Integration Tests

```typescript
// Fastify — inject (no real socket)
import { buildApp } from "../src/app";

it("creates an order", async () => {
  const app = buildApp();
  const res = await app.inject({
    method: "POST",
    url: "/api/v1/orders",
    payload: { productId: "p1", quantity: 2 },
  });
  expect(res.statusCode).toBe(201);
  expect(res.json()).toMatchObject({ status: "PENDING" });
});

// supertest (Express/NestJS)
import request from "supertest";
const res = await request(app).post("/api/v1/orders").send({ productId: "p1", quantity: 2 });
expect(res.status).toBe(201);
```

**Rules:** prefer `app.inject` (Fastify) / `supertest` (Express) for route tests — real routing + middleware, no network; reserve full e2e (Playwright) for browser journeys.

## Test Doubles for the Database

| Strategy | Speed | Fidelity | Use when |
|----------|-------|----------|----------|
| In-memory SQLite (Prisma `sqlite`) | Fast | Medium | Unit/integration, fast CI |
| `testcontainers` (real Postgres) | Slow | High | Migration/edge-case verification |
| Mock Prisma client | Fastest | Low | Pure unit, service logic only |

**Rules:** default to in-memory SQLite for integration; run a smaller `testcontainers`-Postgres suite in CI for schema/migration truth; never mock the DB for tests that claim to test SQL.

```typescript
// testcontainers (real Postgres)
import { PostgreSqlContainer } from "@testcontainers/postgresql";
const container = await new PostgreSqlContainer().start();
process.env.DATABASE_URL = container.getConnectionUri();
```

## Fake Timers & Async

```typescript
import { vi } from "vitest";

vi.useFakeTimers();
const promise = retryWithBackoff();  // uses setTimeout
await vi.advanceTimersByTimeAsync(3000);
await promise;
vi.useRealTimers();

// Flush pending microtasks / promises
await new Promise((r) => setImmediate(r));
```

**Rules:** use fake timers for retry/backoff/debounce tests (fast, deterministic); always `vi.useRealTimers()` in `afterEach`.

## Coverage & Organization

```json
// vitest.config.ts coverage thresholds
"coverage": { "thresholds": { "lines": 80, "branches": 70 } }
```

```
src/modules/orders/
├── orders.service.ts
├── orders.service.test.ts     # colocated unit tests
└── orders.routes.ts
tests/
└── integration/
    └── orders.api.test.ts     # route-level integration
tests/
└── e2e/
    └── checkout.e2e.test.ts   # Playwright (separate runner)
```

**Rules:** colocate unit tests with source (`.test.ts` next to module); keep integration tests in a `tests/integration/` tree; run e2e separately (slower, browser). Fail CI below coverage threshold.

## Pitfalls

1. **Testing the mock, not the code.** Mocking the DB and asserting the mock was called proves nothing about SQL — use real (in-memory) DB for SQL-touching tests.
2. **Cross-test leakage.** Shared mutable fixtures without `beforeEach` reset → order-dependent failures.
3. **`toHaveBeenCalled` without args.** Assert args (`toHaveBeenCalledWith(...)`) to catch wrong-parameter bugs.
4. **Real timers in retry tests.** Non-deterministic + slow — use fake timers.
5. **`app.listen` in tests.** Binds a real port (conflicts, leaks) — use `inject`/`supertest`.
