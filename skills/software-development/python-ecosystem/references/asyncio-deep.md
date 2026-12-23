# Asyncio Deep Patterns

Load on demand for advanced concurrency. SKILL.md keeps the summary.

## Task Lifecycle & Event Loop

- One event loop per thread; `asyncio.run()` creates/closes it and must be the only entry point.
- A task is a coroutine scheduled on the loop; `create_task` schedules it immediately.
- Un-retrieved exceptions in tasks are only raised when the task is awaited/`gather`ed — always collect task references.

```python
async def main():
    tasks = [asyncio.create_task(worker(i)) for i in range(5)]
    # keep references + await all (propagates the first exception)
    await asyncio.gather(*tasks)
```

## Timeout & Cancellation

```python
# Timeout a block (3.11+ asyncio.timeout; use async_timeout on 3.10)
async with asyncio.timeout(5.0):
    await slow_call()

# Per-task timeout
try:
    await asyncio.wait_for(fetch(url), timeout=3.0)
except asyncio.TimeoutError:
    ...

# Shield a critical section from cancellation
await asyncio.shield(critical_write())

# Cleanup on cancellation
async def worker():
    try:
        await long_work()
    except asyncio.CancelledError:
        await cleanup()
        raise  # MUST re-raise CancelledError
```

**Rules:** always re-raise `CancelledError` after cleanup; `CancelledError` is `BaseException` (3.8+) so a bare `except Exception` won't swallow it; shield sparingly (it can leak resources).

## Concurrency Primitives

```python
lock = asyncio.Lock()            # mutual exclusion
sem = asyncio.Semaphore(10)      # limit concurrent work
event = asyncio.Event()          # one-shot signal
queue: asyncio.Queue[Item] = asyncio.Queue(maxsize=100)  # producer/consumer with backpressure
```

```python
# Backpressure via bounded queue
async def producer(queue: asyncio.Queue):
    for item in items:
        await queue.put(item)  # blocks when full -> natural backpressure
    await queue.put(SENTINEL)  # signal end

async def consumer(queue: asyncio.Queue):
    while True:
        item = await queue.get()
        if item is SENTINEL:
            break
        await process(item)
        queue.task_done()
```

## Structured Concurrency — TaskGroup (3.11+)

```python
async def process_batch(items: list[Item]) -> None:
    async with asyncio.TaskGroup() as tg:      # one child fails -> all cancelled
        for item in items:
            tg.create_task(process_one(item))
    # block exits only after ALL children complete (or all cancelled)
```

**Rules:** TaskGroup guarantees no orphaned tasks and propagates child errors — prefer it over manual `create_task` + `gather` for spawning a dynamic set. `gather` is still right for a fixed list of awaited results.

## gather vs wait vs as_completed

| API | Behavior | Use when |
|-----|----------|----------|
| `asyncio.gather(*tasks)` | Concurrent, returns results in order, propagates first error | Fixed set, need all results |
| `asyncio.wait(tasks, FIRST_COMPLETED)` | Returns done/pending sets | Race conditions, timeouts |
| `asyncio.as_completed(tasks)` | Iterator yielding results as they finish | Process results in completion order |
| `asyncio.wait_for(coro, timeout)` | Single coroutine with timeout | One call, timeout |

```python
# Process results as they complete (lowest latency)
for coro in asyncio.as_completed([fetch(u) for u in urls]):
    result = await coro
    handle(result)

# gather with per-task exception isolation
results = await asyncio.gather(*tasks, return_exceptions=True)
for r in results:
    if isinstance(r, Exception):
        log_error(r)
```

## Offloading Blocking Code

```python
# CPU-bound / blocking call -> run in a thread, don't block the loop
result = await asyncio.to_thread(cpu_bound_fn, arg)

# Or a custom executor for a dedicated pool
loop = asyncio.get_running_loop()
result = await loop.run_in_executor(pool, blocking_io_fn, arg)
```

**Rules:** never call blocking I/O (sync DB driver, `requests`, `time.sleep`) inside `async def` — offload to a thread. `asyncio.to_thread` is the simplest correct choice for one-offs.

## AnyIO / Trio

- `anyio` is a compatibility layer over asyncio + Trio — the structured-concurrency primitives (`task groups`, `timeouts`, `cancel scopes`) work on both backends.
- `trio` is the reference structured-concurrency implementation (nurseries, cancel scopes).
- Use `anyio` in libraries that must support both backends; use plain `asyncio` in apps locked to asyncio.

```python
import anyio

async def main():
    async with anyio.create_task_group() as tg:
        tg.start_soon(worker, 1)
    async with anyio.move_on_after(5):  # timeout (non-cancelling)
        await slow_call()
```

## Production Patterns

```python
# Retry with exponential backoff + jitter
async def fetch_with_retry(url: str, retries: int = 3) -> Response:
    for attempt in range(retries):
        try:
            return await fetch(url)
        except TransientError:
            if attempt == retries - 1:
                raise
            await asyncio.sleep(2 ** attempt + random.uniform(0, 1))

# Graceful shutdown — cancel in-flight work, wait for drain
async def shutdown(tasks: list[asyncio.Task]):
    for t in tasks:
        t.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
```

## Pitfalls

1. **Blocking the loop.** `time.sleep` / sync DB in `async def` freezes the whole service — offload with `asyncio.to_thread`.
2. **Forgotten `await`.** A bare `fetch(url)` returns a coroutine, never runs — enable `ruff` rule `ASYNC` (`RUF006` for missing await on async calls).
3. **Un-retrieved task exceptions.** A task whose exception is never awaited/gathered is silently lost — keep task references and `gather(return_exceptions=True)`.
4. **Swallowing `CancelledError`.** Cleanup blocks that `except Exception` (not `CancelledError`) break cancellation — re-raise.
5. **Unbounded concurrency.** `gather` over 10k URLs without a semaphore exhausts file descriptors — bound with `Semaphore`.
6. **`asyncio.run()` inside an existing loop.** Nested `asyncio.run` raises `RuntimeError` — pass the loop down or use `asyncio.run` only at the entry point.
