# Type System Mastery

Load on demand for advanced typing. SKILL.md keeps the summary checklist.

## Core Building Blocks

| Construct | Purpose | Example |
|-----------|---------|---------|
| `Protocol` | Structural subtyping (duck typing with types) | `class Repo(Protocol): ...` |
| `Generic[T]` + `TypeVar` | Reusable generic classes/functions | `class Page[T]: ...` |
| `overload` | Multiple signatures for one function | `def get(id: int) -> User; def get(ids: list[int]) -> list[User]` |
| `TypeGuard` / `TypeIs` | User-defined type narrowing | `def is_user(x: object) -> TypeGuard[User]` |
| `ParamSpec` | Preserve decorator argument types | `P = ParamSpec("P")` |
| `TypedDict` | Dict shape with typed keys | `class Filter(TypedDict, total=False)` |
| `Literal` | Exact value union | `Literal["pending", "shipped"]` |
| `Final` / `NewType` | Constants / distinct nominal types | `UserId = NewType("UserId", int)` |

## Protocol (structural subtyping)

```python
from typing import Protocol, runtime_checkable

class OrderRepository(Protocol):
    async def find_by_id(self, id: int) -> Order | None: ...
    async def save(self, order: Order) -> Order: ...

# Any class with these methods satisfies the protocol — no inheritance needed
class PostgresRepo:  # implicitly satisfies OrderRepository
    async def find_by_id(self, id: int) -> Order | None: ...
    async def save(self, order: Order) -> Order: ...

def checkout(repo: OrderRepository) -> None: ...
```

**Rules:** use Protocol for "what I need" (dependency injection), ABC only when shared *implementation* matters. Don't over-abstract single-use interfaces.

## Generic + TypeVar

```python
from typing import TypeVar, Generic

T = TypeVar("T")
T_co = TypeVar("T_co", covariant=True)
T_contra = TypeVar("T_contra", contravariant=True)
T_bound = TypeVar("T_bound", bound=BaseModel)  # constrained upper bound

class PaginatedResponse(Generic[T]):
    items: list[T]
    total: int
    page: int

def first(items: list[T]) -> T | None:
    return items[0] if items else None
```

**Variance:** read-only containers are covariant (`T_co`); write-only sinks are contravariant (`T_contra`); mutable containers are invariant (default). Getting this wrong yields false `mypy` errors — don't force variance with `# type: ignore`.

## overload

```python
from typing import overload

@overload
def get_order(order_id: int) -> Order: ...
@overload
def get_order(order_ids: list[int]) -> list[Order]: ...
def get_order(order_id: int | list[int]) -> Order | list[Order]:
    ...  # single runtime implementation
```

**Rules:** overloads are for the *type checker*; the implementation signature is not visible to callers. Match overload order (most specific first). Don't overload when a single `TypeVar` or union suffices.

## TypeGuard / TypeIs (narrowing)

```python
from typing import TypeGuard, TypeIs

# TypeGuard (3.10+): narrows the argument in the True branch
def is_user(x: object) -> TypeGuard[User]:
    return isinstance(x, User) and x.id > 0

# TypeIs (3.13+): narrows BOTH branches (recommended when available)
def is_user(x: object) -> TypeIs[User]:
    return isinstance(x, User)
```

## ParamSpec + Concatenate (decorators that keep types)

```python
from typing import ParamSpec, Concatenate, Callable, TypeVar

P = ParamSpec("P")
R = TypeVar("R")

def log_calls(fn: Callable[P, R]) -> Callable[P, R]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print(f"calling {fn.__name__}")
        return fn(*args, **kwargs)
    return wrapper

# Concatenate: prepend a fixed arg before the callable's params
def with_session(fn: Callable[Concatenate[Session, P], R]) -> Callable[P, R]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        with Session() as s:
            return fn(s, *args, **kwargs)
    return wrapper
```

## TypedDict

```python
from typing import TypedDict, Required, NotRequired

class OrderFilter(TypedDict, total=False):  # all keys optional
    status: str
    min_total: float

class OrderCreate(TypedDict):
    product_id: Required[str]
    quantity: Required[int]
    note: NotRequired[str]  # 3.11+; explicit over total=True
```

**Rules:** TypedDict for dict shapes (JSON payloads, kwargs bundles); use `@dataclass`/Pydantic for objects with behavior. TypedDict keys are checked structurally at type-check time only — validate at runtime with Pydantic.

## Literal, Final, NewType

```python
from typing import Literal, Final, NewType

Status = Literal["pending", "shipped", "cancelled"]
MAX_RETRIES: Final = 3
UserId = NewType("UserId", int)  # distinct nominal type, prevents mixing with int

def activate(uid: UserId) -> None: ...
activate(UserId(42))   # ok
activate(42)           # mypy error — prevents accidental int misuse
```

## Recursive Types

```python
from __future__ import annotations

class TreeNode:
    value: int
    children: list[TreeNode]  # forward ref via future annotations
```

## Type Checker Config

```toml
# mypy (strict)
[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]

# pyright (fast, editor-native) — alternative
[tool.pyright]
typeCheckingMode = "strict"
```

**Rules:** `strict = true` for new projects; type ALL public functions; use `typing_extensions` for forward-compat (3.10/3.11 features on 3.9); add runtime validation (Pydantic/`typeguard`/`beartype`) at trust boundaries — type hints alone don't validate.

## Pitfalls

1. **`Any` leaks.** One `Any` in a return type silently disables checking downstream — use `unknown` (pyright) / `object` + narrowing.
2. **Covariance/contravariance confusion.** Mutable containers are invariant; forcing variance causes false positives.
3. **`@overload` with a public implementation signature.** Callers see the overloads, not the impl — keep the impl signature broad and unannotated if needed.
4. **Type hints as runtime validation.** Hints are erased at runtime; validate at boundaries.
5. **`Optional` vs `| None`.** Both valid; be consistent within a codebase. Prefer `X | None` on 3.10+.
