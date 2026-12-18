"""Budgeted repository symbol map (Aider-style, stdlib only).

Extracts classes/functions/signatures from Python files with ``ast``, ranks
files by inbound imports and packs the outline under a token budget.
"""
from __future__ import annotations

import ast
import pathlib

IGNORED_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
                ".mypy_cache", ".pytest_cache", ".hermes", ".fish_harness", "sessions",
                ".idea", ".vscode", "artifacts"}


def _iter_python_files(root: pathlib.Path, max_files: int = 300) -> list[pathlib.Path]:
    found: list[pathlib.Path] = []
    for path in sorted(root.rglob("*.py")):
        try:
            rel_parts = path.relative_to(root).parts
        except ValueError:
            continue
        if any(part in IGNORED_DIRS or part.startswith(".") for part in rel_parts[:-1]):
            continue
        found.append(path)
        if len(found) >= max_files:
            break
    return found


def _format_args(args: ast.arguments) -> str:
    parts: list[str] = []
    positional = list(args.posonlyargs) + list(args.args)
    for index, arg in enumerate(positional):
        name = arg.arg
        if index == 0 and positional and positional[0].arg in ("self", "cls"):
            continue
        parts.append(name)
    if args.vararg:
        parts.append("*" + args.vararg.arg)
    if args.kwarg:
        parts.append("**" + args.kwarg.arg)
    return ", ".join(parts[:6])


def _outline_tree(node: ast.AST, depth: int = 0) -> list[str]:
    lines: list[str] = []
    indent = "  " * depth
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.ClassDef):
            bases = ", ".join(ast.unparse(base) for base in child.bases[:2])
            suffix = f"({bases})" if bases else ""
            lines.append(f"{indent}class {child.name}{suffix}")
            lines.extend(_outline_tree(child, depth + 1))
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            prefix = "async def" if isinstance(child, ast.AsyncFunctionDef) else "def"
            lines.append(f"{indent}{prefix} {child.name}({_format_args(child.args)})")
            if depth < 2:
                lines.extend(_outline_tree(child, depth + 1))
    return lines


def _imports(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.name.split(".")[-1])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                names.add(node.module.split(".")[-1])
            for alias in node.names:
                names.add(alias.name)
    return names


def build_repo_map(root, budget_tokens: int = 400, max_files: int = 300) -> str:
    """Return a compact symbol outline for Python files under ``root``."""
    root = pathlib.Path(root)
    if budget_tokens <= 0 or not root.is_dir():
        return ""
    entries = []
    for path in _iter_python_files(root, max_files=max_files):
        try:
            source = path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(source)
        except (OSError, SyntaxError, ValueError):
            continue
        symbols = _outline_tree(tree)
        if not symbols:
            continue
        entries.append({"rel": path.relative_to(root).as_posix(), "symbols": symbols,
                        "imports": _imports(tree), "stem": path.stem})
    if not entries:
        return ""
    stems = {entry["stem"]: entry["rel"] for entry in entries}
    inbound = {entry["rel"]: 0 for entry in entries}
    for entry in entries:
        for imported in entry["imports"]:
            target = stems.get(imported)
            if target and target != entry["rel"]:
                inbound[target] += 1
    entries.sort(key=lambda item: (-(1 + 3 * inbound[item["rel"]]), item["rel"]))
    char_budget = max(80, int(budget_tokens) * 4)
    lines = ["# Repository map"]
    used = len(lines[0]) + 1
    truncated = False
    for entry in entries:
        block = [entry["rel"] + ":"] + ["  " + line for line in entry["symbols"]]
        block_text = "\n".join(block) + "\n"
        if used + len(block_text) > char_budget:
            remaining = char_budget - used - 12
            if remaining > 40:
                lines.append(block_text[:remaining].rstrip())
                used += min(len(block_text), remaining + 12)
            truncated = True
            break
        lines.append(block_text.rstrip())
        used += len(block_text)
    if truncated:
        lines.append("… (map truncated)")
    text = "\n".join(lines)
    if len(text) > char_budget + 32:
        text = text[:char_budget] + "\n…"
    return text
