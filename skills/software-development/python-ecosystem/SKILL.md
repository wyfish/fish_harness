---
name: python-ecosystem
description: "Build Python apps with asyncio, Pydantic, pytest, Poetry."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [python, asyncio, pydantic, fastapi, pytest, poetry, packaging]
    related_skills: [node-backend, frontend-standards, ci-cd-integration, database-migration, security-review, error-handling-patterns, test-driven-development]
---

# Python Ecosystem

## Role

Python ecosystem patterns: asyncio concurrency, Pydantic data validation, project structure and packaging (Poetry/uv), pytest advanced patterns, FastAPI deep patterns, and type system mastery. Complements `database-migration` (Alembic) and `ci-cd-integration` (Python CI).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing async/concurrent Python applications
- Setting up Python project with modern tooling (Poetry/uv)
- Building FastAPI/Django applications
- Mastering pytest fixtures, parametrize, and plugins
- Choosing between Pydantic v1/v2 patterns
- Reviewing Python code during dual-review

---

## Project Structure

```
myapp/
├── pyproject.toml          # Poetry/uv -- single source of truth
├── src/
│   └── myapp/              # src-layout (PEP 517)
│       ├── __init__.py
│       ├── py.typed         # PEP 561 marker
│       ├── core/
│       │   ├── config.py    # Pydantic Settings
│       │   └── logging.py
│       ├── features/
│       │   └── orders/
│       │       ├── router.py    # FastAPI router
│       │       ├── service.py
│       │       ├── models.py    # Pydantic/SQLAlchemy
│       │       └── repository.py
│       └── main.py
├── tests/
│   ├── conftest.py          # Shared fixtures
│   ├── unit/
│   └── integration/
├── alembic/
├── Dockerfile
└── .env.example
```

**Rules:** `src/` layout (not flat). `py.typed` marker. Single `pyproject.toml`. `.env` never committed.

---

## Packaging -- Poetry vs uv

| Tool | Speed | Best for |
|------|-------|----------|
| **Poetry** | Medium | Libraries + apps |
| **uv** | Fast (Rust) | Apps, CI speed |
| **pip + venv** | Slow | Legacy, minimal |

**Default:** Poetry for libraries, uv for applications. Deep patterns (build backends, versioning, PyPI publishing, lockfiles, release checklist): `references/packaging-release.md`.

> **Version currency:** pinned versions in examples (FastAPI, SQLAlchemy,
> pytest) are snapshots from when this skill was last updated. Always check for
> the latest stable release before adopting them in a new project.

```toml
# pyproject.toml
[project]
name = "myapp"
version = "0.1.0"
requires-python = ">=3.11"

[tool.poetry.dependencies]
python = "^3.11"
fastapi = "^0.115"
sqlalchemy = {extras = ["asyncio"], version = "^2.0"}
pydantic-settings = "^2.0"

[tool.poetry.group.dev.dependencies]
pytest = "^8.0"
pytest-asyncio = "^0.24"
ruff = "^0.6"
mypy = "^1.11"

[tool.ruff]
target-version = "py311"
select = ["E", "F", "I", "N", "W", "UP", "B", "SIM"]

[tool.mypy]
strict = true
```

---

## asyncio Concurrency

### Core Patterns
```python
import asyncio

# Gather -- parallel execution
async def fetch_all(urls: list[str]) -> list[Response]:
    async with aiohttp.ClientSession() as session:
        tasks = [session.get(url) for url in urls]
        return await asyncio.gather(*tasks, return_exceptions=True)

# TaskGroup (3.11+) -- structured concurrency
async def process_batch(items: list[Item]) -> None:
    async with asyncio.TaskGroup() as tg:
        for item in items:
            tg.create_task(process_one(item))

# Semaphore -- concurrency limit
sem = asyncio.Semaphore(10)
async def rate_limited(url: str) -> Response:
    async with sem:
        return await fetch(url)
```

### FastAPI async
```python
@app.get("/api/v1/orders")
async def list_orders(db: AsyncSession = Depends(get_db)) -> list[OrderResponse]:
    orders = await db.execute(select(Order).limit(100))
    return [OrderResponse.model_validate(o) for o in orders.scalars()]

@app.post("/api/v1/orders")
async def create_order(
    req: CreateOrderRequest,
    bg: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> OrderResponse:
    order = await order_service.create(db, req)
    bg.add_task(send_confirmation_email, order.id)
    return OrderResponse.model_validate(order)
```

### Async Pitfalls
1. **Blocking event loop.** `time.sleep()`, sync DB in async def -> use `asyncio.to_thread()`.
2. **Forgotten `await`.** Coroutine not awaited -> silent no-op.
3. **No connection pool.** `create_async_engine(pool_size=20, max_overflow=10)`.
4. **Mixing sync/async sessions.** Use `async_sessionmaker` consistently.

Deep patterns (TaskGroup, timeout/cancellation, primitives, backpressure, offloading, AnyIO/Trio): `references/asyncio-deep.md`.

---

## Pydantic v2

```python
from pydantic import BaseModel, Field, model_validator
from typing import Annotated

class CreateOrderRequest(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    product_id: Annotated[str, Field(min_length=1, max_length=64)]
    quantity: Annotated[int, Field(ge=1, le=999)]
    email: str | None = None

    @model_validator(mode="after")
    def validate_bulk(self) -> "CreateOrderRequest":
        if self.quantity > 100 and not self.email:
            raise ValueError("Email required for bulk orders")
        return self

class OrderResponse(BaseModel):
    model_config = {"from_attributes": True}  # ORM mode
    id: int; status: str; total: float; created_at: str
```

### Settings (pydantic-settings)
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    model_config = {"env_file": ".env"}
    database_url: str = "postgresql+asyncpg://localhost/myapp"
    secret_key: str  # Required, no default
    debug: bool = False
```

---

## pytest Advanced

### Fixtures + conftest
```python
# tests/conftest.py
import pytest_asyncio

@pytest_asyncio.fixture(scope="session")
async def engine():
    engine = create_async_engine("sqlite+aiosqlite://")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()

@pytest_asyncio.fixture
async def db_session(engine):
    async with AsyncSession(engine) as session:
        async with session.begin():
            yield session
            await session.rollback()  # Auto-cleanup

@pytest.fixture
def client(db_session) -> TestClient:
    app.dependency_overrides[get_db] = lambda: db_session
    return TestClient(app)
```

### Parametrize
```python
@pytest.mark.parametrize("quantity,expected", [
    (0, 422), (1, 201), (999, 201), (1000, 422),
])
async def test_quantity_validation(client, quantity, expected):
    resp = client.post("/api/v1/orders", json={"product_id": "p1", "quantity": quantity})
    assert resp.status_code == expected
```

Deep patterns (fixture scopes, factory-as-fixture, parametrize advanced, plugins, mock strategy, async testing): `references/pytest-advanced.md`.

---

## Type System

```python
from typing import Protocol, TypedDict, TypeVar

# Protocol -- structural subtyping
class OrderRepository(Protocol):
    async def find_by_id(self, id: int) -> Order | None: ...
    async def save(self, order: Order) -> Order: ...

# TypedDict
class OrderFilter(TypedDict, total=False):
    status: str; min_total: float

# Generic
T = TypeVar("T")
class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]; total: int; page: int
```

Deep patterns (Protocol, variance, overload, TypeGuard/TypeIs, ParamSpec, TypedDict, recursive types): `references/type-system-mastery.md`.

---

## Review Checklist

- [ ] `src/` layout with `py.typed` marker
- [ ] Single `pyproject.toml` for all tools
- [ ] Async: no blocking calls in async context; connection pool tuned
- [ ] Pydantic: `extra = "forbid"`; `from_attributes=True` for ORM
- [ ] Settings via pydantic-settings, secrets from env
- [ ] Tests: `conftest.py`; `parametrize` for edge cases
- [ ] Type hints on ALL public functions; `mypy --strict` passing
- [ ] Ruff: E, F, I, N, UP, B, SIM

## Pitfalls

1. **Blocking event loop.** `time.sleep()` in async def -> use `asyncio.to_thread()`.
2. **Forgotten `await`.** Coroutine not awaited -> silent no-op.
3. **Pydantic v1/v2 confusion.** `@validator`->`@field_validator`, `orm_mode`->`from_attributes`.
4. **No `extra = "forbid"`.** Unknown fields silently dropped -> hidden bugs.
5. **Flat project layout.** Use `src/` layout to prevent accidental dev imports.
6. **Settings in code.** Use pydantic-settings + `.env`.

## Do Not

- Block the event loop in async code
- Use Pydantic without `extra = "forbid"` for API models
- Commit `.env` files with real secrets
- Mix sync and async DB sessions
- Skip type hints on public API surfaces

## References

- `references/pytest-advanced.md` — fixture scopes, factory-as-fixture, parametrize, plugins, mock strategy, async testing
- `references/type-system-mastery.md` — Protocol, variance, overload, TypeGuard/TypeIs, ParamSpec, TypedDict, recursive types
- `references/packaging-release.md` — build backends, versioning, PyPI publishing, lockfiles, release checklist
- `references/asyncio-deep.md` — TaskGroup, timeout/cancellation, primitives, backpressure, offloading, AnyIO/Trio
