# Pytest Advanced Patterns

Load on demand for deep pytest patterns. SKILL.md keeps the summary checklist.

## Fixture Scopes

| Scope | Lifecycle | Use for |
|-------|-----------|---------|
| `function` (default) | Fresh per test | Isolated state |
| `class` | Per test class | Grouped setup |
| `module` | Per module | Expensive read-only setup |
| `package` | Per package | Directory-wide setup |
| `session` | Once per run | DB engine, global config |

```python
# session-scoped async engine (pytest-asyncio)
@pytest_asyncio.fixture(scope="session")
async def engine():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()

# function-scoped transaction rollback (fast isolation)
@pytest_asyncio.fixture
async def db_session(engine):
    async with AsyncSession(engine) as session:
        async with session.begin():
            yield session
            await session.rollback()  # never commits -> auto-cleanup
```

**Rules:** prefer a session-scoped engine + function-scoped transaction rollback over dropping/recreating the schema per test (10-100x faster). Scope fixtures as narrowly as the test needs; a session fixture with mutable state is a cross-test coupling bug.

## Factory-as-Fixture

Return a *factory* instead of a value when tests need to vary the constructed object:

```python
@pytest.fixture
def make_order(db_session):
    created: list[Order] = []
    def _make(**overrides) -> Order:
        defaults = {"product_id": "p1", "quantity": 1}
        order = order_service.create(db_session, {**defaults, **overrides})
        created.append(order)
        return order
    yield _make
    for o in created:  # optional teardown
        db_session.delete(o)
```

## Parametrize

```python
# Basic
@pytest.mark.parametrize("quantity,expected", [(0, 422), (1, 201), (999, 201), (1000, 422)])
async def test_quantity_validation(client, quantity, expected):
    assert client.post("/api/v1/orders", json={"product_id": "p1", "quantity": quantity}).status_code == expected

# ids for readable failures
@pytest.mark.parametrize("status", ["pending", "shipped", "cancelled"], ids=lambda s: f"status={s}")

# stacking (cartesian product)
@pytest.mark.parametrize("role", ["admin", "user"])
@pytest.mark.parametrize("endpoint", ["/orders", "/users"])
def test_access(role, endpoint): ...

# indirect -> route param through a fixture
@pytest.mark.parametrize("user", ["alice"], indirect=True)
def test_user(user): ...  # uses the `user` fixture

# param on the fixture itself
@pytest.fixture(params=["sqlite", "postgres"])
def engine(request):
    return make_engine(request.param)
```

**Rules:** use `ids=` for readable failures; prefer parametrize over loops (one failure name per case); keep each case independent — no shared mutable state across parametrized cases.

## Built-in Fixtures

- `tmp_path` / `tmp_path_factory` — isolated temp dirs (prefer over `tmpdir`).
- `monkeypatch` — safe attribute/env patching with auto-undo (prefer over `unittest.mock.patch`).
- `capsys` / `capfd` — capture stdout/stderr.
- `caplog` — capture logging.
- `mocker` — `pytest-mock` wrapper around `unittest.mock`.

```python
def test_config(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setattr(settings, "debug", True)
    assert Settings().database_url == "sqlite://"
```

## Mock Strategy

| Situation | Tool |
|-----------|------|
| Patch an attribute/env with auto-undo | `monkeypatch` |
| Replace a dependency with a stub | `mocker.patch("app.service.send_email")` |
| Assert call args/count | `mock.assert_called_once_with(...)` |
| Fake an HTTP client | `respx` (httpx) / `aioresponses` (aiohttp) / `requests-mock` |
| Fake the whole API boundary | FastAPI `TestClient` + `dependency_overrides` |

**Rules:** mock at the boundary (I/O, external services), never your own domain logic; assert on calls (`assert_called_once_with`) not just "no error"; reset `dependency_overrides` in teardown to avoid cross-test leakage.

## Async Testing

```python
# pytest-asyncio (function-based)
@pytest.mark.asyncio
async def test_fetch():
    assert await fetch("x") == ...

# anyio (Trio + asyncio backends)
@pytest.mark.anyio
async def test_anyio():
    ...

# parametrize over asyncio + trio
@pytest.fixture(params=["asyncio", "trio"])
def anyio_backend(request):
    return request.param
```

**Rules:** mark the whole module `pytestmark = pytest.mark.asyncio` when every test is async; use `asyncio_mode = "auto"` in pytest-asyncio config to avoid per-test marks; for FastAPI use `httpx.AsyncClient` + `ASGITransport` instead of the sync `TestClient` in async tests.

## Plugin Ecosystem

| Plugin | Purpose |
|--------|---------|
| `pytest-cov` | Coverage (run once, not per test) |
| `pytest-xdist` | Parallel execution (`-n auto`) |
| `pytest-randomly` | Randomize order (catch order-dependence) |
| `pytest-sugar` / `pytest-rich` | Nicer output |
| `pytest-timeout` | Kill hanging tests |
| `pytest-mock` | `mocker` fixture |
| `pytest-asyncio` | Async test support |
| `hypothesis` | Property-based testing (not a pytest plugin but integrates) |

## Test Organization

```
tests/
├── conftest.py          # fixtures shared in this tree
├── unit/
│   └── test_service.py
├── integration/
│   └── test_api.py
└── e2e/
```

- `conftest.py` at each level injects fixtures downward (nearest wins).
- `pytest.ini` / `pyproject.toml [tool.pytest.ini_options]` for config.
- Mark slow tests: `@pytest.mark.slow` + `addopts = "-m 'not slow'"` default, run `-m slow` in CI nightly.
- `xfail(strict=True)` for known-broken (fail if it unexpectedly passes); `skip` for unavailable features.

## Pitfalls

1. **Session-scoped fixture with mutable state** leaks across tests — use function scope for anything mutated.
2. **DB reset per test** is slow — use transaction rollback.
3. **Mocking your own domain logic** hides the bug you're testing for.
4. **Looping instead of parametrize** — one failure name per case, early-exit impossible.
5. **Async test without `pytest.mark.asyncio`** — coroutine never awaited, test silently passes.
