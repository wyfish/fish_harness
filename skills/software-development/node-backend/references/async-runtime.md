# Async & Runtime Deep Patterns

Load on demand for Node runtime/concurrency patterns. SKILL.md keeps the summary.

## Event Loop

- One thread runs JS; the event loop drives async I/O via libuv (thread pool for fs/crypto/DNS).
- **Microtasks** (`process.nextTick`, resolved promises) run *between* macrotasks — `process.nextTick` runs before promises.
- **Macrotasks**: timers (`setTimeout`/`setInterval`), I/O callbacks, `setImmediate`.

```typescript
// Order matters:
setImmediate(() => console.log("immediate"));   // macrotask, after I/O
process.nextTick(() => console.log("nextTick")); // microtask, FIRST
Promise.resolve().then(() => console.log("promise")); // microtask, after nextTick
// prints: nextTick, promise, immediate
```

**Rules:** don't starve the loop — long sync work (`JSON.parse` on 100MB, `pbkdf2Sync`, tight loops) blocks ALL requests; offload CPU-bound work to worker threads or `worker_threads`/`child_process`.

## Streams & Backpressure

```typescript
import { pipeline } from "node:stream/promises";
import { createReadStream, createWriteStream } from "node:fs";
import { Transform } from "node:stream";

// pipe with backpressure + error propagation
await pipeline(
  createReadStream("big.csv"),
  new Transform({  // line transform
    transform(chunk, _enc, cb) { cb(null, chunk.toString().toUpperCase()); },
  }),
  createWriteStream("out.csv"),
);

// Readable.from / async generators (memory-safe over huge data)
async function* rows() {
  for await (const line of readlineInterface) yield parse(line);
}
```

**Rules:** use `pipeline` (not `.pipe()`) — it propagates errors and cleans up; never buffer a full stream into memory (`readFile` on a large file) — stream it; respect backpressure (a slow consumer should pause the producer, not queue unboundedly).

## Worker Threads / Cluster / child_process

```typescript
// worker_threads — CPU-bound work off the main thread
import { Worker } from "node:worker_threads";
const worker = new Worker("./cpu-heavy.js", { workerData: { n: 1000 } });
worker.on("message", (result) => { ... });

// child_process — run external commands / isolate untrusted code
import { execFile } from "node:child_process";
const { stdout } = await promisify(execFile)("ffmpeg", ["-i", "in.mp4", "out.webm"]);

// cluster — multi-process on one machine (or just run N instances + a proxy)
import cluster from "node:cluster";
```

**Rules:** worker threads for CPU-bound JS (shared memory via `SharedArrayBuffer`); `child_process` for external binaries / isolation; `cluster` is largely superseded by running multiple instances behind a load balancer / container orchestrator — prefer horizontal scaling.

## Error Handling

```typescript
// Custom error hierarchy
class AppError extends Error {
  constructor(public code: string, message: string, public statusCode = 500) {
    super(message); this.name = "AppError";
  }
}
class NotFoundError extends AppError { constructor(m: string) { super("NOT_FOUND", m, 404); } }

// Async error propagation — NEVER swallow without handling
async function handler() {
  try {
    await riskyOp();
  } catch (err) {
    if (err instanceof NotFoundError) return reply.code(404).send({ error: err.code });
    throw err;  // let the global handler deal with unexpected errors
  }
}

// Global safety net
process.on("unhandledRejection", (reason) => { logger.error("unhandled rejection", reason); process.exitCode = 1; });
process.on("uncaughtException", (err) => { logger.fatal("uncaught exception", err); gracefulShutdown(); });
```

**Rules:** Node 16+ terminates on `unhandledRejection` — always `.catch()` / `try/catch` async work; `uncaughtException` handler should log + shut down (process state is unknown), never continue silently; prefer a structured error type with `code` + `statusCode` for HTTP mapping.

## Graceful Shutdown

```typescript
const shutdown = async (signal: string) => {
  logger.info(`${signal} received, draining...`);
  server.close(() => logger.info("http closed"));   // stop accepting new conns
  await prisma.$disconnect();                        // close DB pool
  process.exit(0);
};
process.on("SIGTERM", () => shutdown("SIGTERM"));
process.on("SIGINT", () => shutdown("SIGINT"));
```

**Rules:** drain in-flight requests (`server.close`), then close DB/queue connections, then exit; add a force-exit timeout (`setTimeout(() => process.exit(1), 10_000).unref()`) so a hung connection can't block shutdown forever.

## Performance & Memory

| Signal | Tool | Catches |
|--------|------|---------|
| Event-loop lag | `toobusy-js`, `perf_hooks` | Blocked loop |
| Memory leak | `--inspect` + heap snapshots, `clinic` | Retained objects, growing RSS |
| Slow queries | APM (Datadog/New Relic) | DB/HTTP hotspots |
| CPU profile | `--cpu-prof`, `clinic doctor` | Hot functions |

**Connection pools:** tune per service (Postgres default 10, `connection_limit` in Prisma URL); too low = queueing, too high = DB overload. Cache at the boundary (Redis), not per-request global state (leaks in serverless).

## Pitfalls

1. **Blocking the loop.** Sync `JSON.parse`/`pbkdf2Sync`/`readFileSync` in a handler stalls every request — use async variants / offload to workers.
2. **Unbounded stream buffering.** `readFile` on a 1GB file, or collecting a stream into an array — stream it with backpressure.
3. **Swallowed async errors.** `.catch(() => {})` hides failures; `unhandledRejection` crash is the symptom — handle or rethrow.
4. **`.pipe()` instead of `pipeline`.** `.pipe()` doesn't propagate errors or clean up reliably — use `stream/promises.pipeline`.
5. **No graceful shutdown.** `process.exit()` on SIGTERM drops in-flight requests — drain then close.
6. **Per-request global state in serverless.** Warm containers reuse global scope — don't cache user data there.
