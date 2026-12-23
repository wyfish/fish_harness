# Packaging & Release

Load on demand for deep packaging patterns. SKILL.md keeps the summary.

## pyproject.toml (PEP 621)

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "myapp"
version = "0.1.0"
description = "Order management service"
requires-python = ">=3.11"
dependencies = [
    "fastapi>=0.115",
    "sqlalchemy[asyncio]>=2.0",
    "pydantic-settings>=2.0",
]

[project.optional-dependencies]
dev = ["pytest>=8", "pytest-asyncio>=0.24", "ruff>=0.6", "mypy>=1.11"]
docs = ["mkdocs-material"]

[project.scripts]
myapp = "myapp.cli:main"          # console_scripts entry point

[tool.ruff]
target-version = "py311"
select = ["E", "F", "I", "N", "W", "UP", "B", "SIM"]

[tool.mypy]
strict = true
```

## Build Backends

| Backend | Strength | Use when |
|---------|----------|----------|
| `hatchling` | Fast, modern, zero-config | New projects (default) |
| `poetry-core` | Lockfile + packaging | Poetry-managed projects |
| `setuptools` | Maximum compatibility | Legacy / C-extensions |
| `flit-core` | Minimal, pure-python | Simple libraries |

**Rules:** one build backend; declare it in `[build-system]`; `requires-python` pinned; `src/` layout (PEP 517).

## Dependency Management

```bash
# uv (fast, Rust) — recommended for apps + CI
uv lock                        # generate uv.lock
uv sync                        # install from lock
uv add fastapi                 # add dep
uv add --dev pytest            # add dev dep

# Poetry — recommended for libraries
poetry lock                    # poetry.lock
poetry install
poetry add fastapi
poetry add --group dev pytest
```

**Lockfile strategy:** apps commit the lockfile (reproducible CI); libraries commit it too (reproducible dev env) but declare loose ranges in `[project].dependencies`.

## Versioning

- **SemVer** (`MAJOR.MINOR.PATCH`) for public APIs.
- Single source of truth: `[project].version`; derive with `importlib.metadata.version("myapp")`.
- Dynamic version from git tags: `hatch-vcs` / `setuptools-scm`.
- Keep `CHANGELOG.md` (`Keep a Changelog` format) + annotated git tags.

```python
from importlib.metadata import version
__version__ = version("myapp")
```

## Publishing to PyPI

```bash
# 1. Build sdist + wheel
python -m build            # or: uv build

# 2. Verify the artifacts (twine check catches packaging errors)
python -m twine check dist/*

# 3. Upload (API token, NOT username/password)
python -m twine upload dist/*        # .pypirc or keyring holds the token
```

**Trusted publishing (OIDC):** configure PyPI to accept GitHub Actions OIDC — no token stored anywhere; add a publish job to CI. Prefer this over API tokens for public repos.

**Rules:** never commit secrets; use scoped API tokens (project-specific); `twine check` before every upload; test with `twine upload --repository testpypi` first for new packages.

## Editable Install

```bash
pip install -e ".[dev]"      # editable, dev extras
uv pip install -e ".[dev]"
```

## Dependency Groups

| Group | Contents | Installed |
|-------|----------|-----------|
| main | runtime deps | always |
| `dev` | pytest, ruff, mypy | `uv sync` (dev) |
| `test` | test-only | CI |
| `docs` | mkdocs/sphinx | docs build |
| `lint` | ruff, mypy | pre-commit |

**Rules:** separate `dev` (local tooling) from `test` (CI-only) so production images stay slim; extras map to `optional-dependencies`.

## Release Checklist

- [ ] Version bumped in `[project].version` + `CHANGELOG.md`
- [ ] `python -m build` succeeds; `twine check dist/*` clean
- [ ] `uv sync --locked` reproduces the environment
- [ ] Full test suite passes with `--strict` typing + lint
- [ ] `git tag -a vX.Y.Z` on the release commit
- [ ] (public) trusted-publishing CI job uploaded to PyPI

## Pitfalls

1. **Committing `.env` or secrets.** Use `.env.example` + env vars; add `.env` to `.gitignore`.
2. **Unpinned `requires-python`.** A missing upper bound lets installers pick an incompatible interpreter.
3. **Lockfile drift.** `uv sync` without `--locked` in CI silently resolves different versions — always `--locked`.
4. **`__version__` hardcoded in two places.** Derive from `importlib.metadata`.
5. **Uploading without `twine check`.** Broken metadata (bad long_description rendering) ships and can't be edited on PyPI (only yanked).
