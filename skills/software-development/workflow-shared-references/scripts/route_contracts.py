#!/usr/bin/env python3
from __future__ import annotations

"""Load and validate the canonical machine-readable route contract."""

import hashlib
import json
from pathlib import Path
from typing import Any


MANIFEST_PATH = Path(__file__).resolve().parents[1] / "references" / "route-contracts.json"
CANONICAL_ROUTES = {
    "fast", "exploratory", "investigation", "lean", "full", "hotfix", "ai_release", "audit",
}


FINGERPRINT_VERSION = 2
DEPENDENCY_FILES = (
    "workflow-shared-references/references/route-contracts.json",
    "workflow-shared-references/scripts/route_contracts.py",
    "workflow-shared-references/scripts/lane_contract_validator.py",
    "workflow-shared-references/scripts/gate_enforcer.py",
    "final-verification/scripts/green_contract_validator.py",
)


def dependency_context(*, pack_root: Path | None = None, runner_paths=()) -> dict:
    """Durable minimum content dependencies; not filesystem-time/cache proof."""
    root = (pack_root or Path(__file__).resolve().parents[2]).resolve()
    files = sorted(set(DEPENDENCY_FILES) | set(runner_paths))
    rows = {}
    for name in files:
        path = (root / name).resolve()
        if Path(name).is_absolute() or '..' in Path(name).parts or not path.is_relative_to(root):
            raise ValueError('Dependency must be pack-relative')
        rows[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    return dict(schema_version=1, fingerprint_version=FINGERPRINT_VERSION, dependencies=rows,
                digest=hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest())


def dependency_context_valid(context, *, pack_root: Path | None = None, runner_paths=()) -> bool:
    try:
        return context == dependency_context(pack_root=pack_root, runner_paths=runner_paths)
    except (OSError, ValueError, TypeError):
        return False


def load_route_contracts(path: Path | None = None) -> dict[str, Any]:
    path = path or MANIFEST_PATH
    data = json.loads(path.read_text())
    if data.get("schema_version") != 3 or not isinstance(data.get("routes"), dict):
        raise ValueError(f"Invalid route contract manifest: {path}")
    if set(data["routes"]) != CANONICAL_ROUTES:
        raise ValueError(f"routes must be exactly {sorted(CANONICAL_ROUTES)}")
    evidence_by_role = data.get("review_evidence_by_role")
    if not isinstance(evidence_by_role, dict) or set(evidence_by_role) != {"independent", "acceptance", "quality"}:
        raise ValueError("review_evidence_by_role must define independent, acceptance, and quality")
    levels = data.get("green_levels")
    if levels != ["L0", "L1", "L2", "L3", "L4"]:
        raise ValueError("green_levels must be ordered L0 through L4")
    for route, contract in data["routes"].items():
        required = {
            "entry", "gates", "required_artifacts", "tasks_required",
            "independent_review_count", "dual_review_roles", "verification_level",
            "final_verification_required", "exit",
        }
        missing = required - set(contract)
        if missing:
            raise ValueError(f"Route {route} missing fields: {sorted(missing)}")
        level = contract["verification_level"]
        if level is not None and level not in levels:
            raise ValueError(f"Route {route} has invalid verification level: {level}")
        mapping = contract.get("gate_checks", {})
        if set(mapping) != set(contract["gates"]) or any(not isinstance(keys, list) or not keys for keys in mapping.values()):
            raise ValueError(f"Route {route} requires explicit checks for every gate")
    if data.get("stages") != ["classification", "implementation", "release", "exit"]:
        raise ValueError("Invalid stage registry")
    modes = data.get("modes")
    if not isinstance(modes, dict) or not modes:
        raise ValueError("Invalid mode registry")
    for token, definition in modes.items():
        if not isinstance(token, str) or not token or token != token.strip() or not isinstance(definition, dict):
            raise ValueError("Invalid mode definition; tokens are never normalized")
        if definition.get("route") not in {None, *CANONICAL_ROUTES}:
            raise ValueError("Invalid mode route")
        if "allowed_routes" in definition:
            allowed = definition["allowed_routes"]
            if not isinstance(allowed, list) or not allowed or any(route not in CANONICAL_ROUTES for route in allowed):
                raise ValueError("Invalid mode allowed_routes")
        if definition.get("kind") == "overlay":
            obligations = definition.get("obligations")
            if not isinstance(obligations, list) or not obligations or any(not isinstance(item, str) or not item.strip() for item in obligations):
                raise ValueError("Overlay requires explicit obligations")
    return data


def resolve_mode_contract(route: str, mode: str, stage: str = "classification",
                          manifest: dict[str, Any] | None = None) -> dict[str, Any]:
    """Project an exact registered token without changing the primary route.

    Overlay obligations are controller requirements, not automatically executed
    domain gates. This helper never fabricates readiness or exit evidence.
    """
    from copy import deepcopy

    current = load_route_contracts()
    if manifest is not None and manifest != current:
        raise ValueError("STALE supplied route manifest; reload current canon before projection")
    data = current
    if not isinstance(route, str) or route not in data["routes"]:
        raise ValueError("Unknown route")
    if not isinstance(stage, str) or stage not in data["stages"]:
        raise ValueError("Unknown stage")
    if not isinstance(mode, str) or mode not in data["modes"]:
        raise ValueError("Unknown mode; preserve exact registered tokens")
    definition = data["modes"][mode]
    allowed = definition.get("allowed_routes", [definition["route"]] if "route" in definition else list(data["routes"]))
    if mode == "refactor":
        allowed = ["lean", "full"]
    if route not in allowed or (route == "fast" and mode not in {"normal", "ultra"}):
        raise ValueError("Mode not allowed for selected primary route")
    result = deepcopy(data["routes"][route])
    result.update(route=route, mode=mode, stage=stage,
                  kind=definition.get("kind", "primary"),
                  obligations=deepcopy(definition.get("obligations", [])),
                  mode_contract=deepcopy(definition))
    result["dependency_context"] = dependency_context()
    return result


def read_context(path: Path) -> tuple[dict[str, Any], str | None]:
    """Read a strict YAML mapping; only an absent file is legacy no-context.

    Reuse the pack's PyYAML dependency. Reject duplicate keys at every depth
    rather than silently losing declarations. Errors never echo context values.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        if not path.is_symlink():
            return {}, None
        return {}, "Invalid context.yaml: dangling symlink"
    except (OSError, UnicodeError):
        return {}, "Invalid context.yaml: unreadable or invalid UTF-8"
    try:
        import yaml
    except ImportError:
        return {}, "Invalid context.yaml: YAML parser unavailable"
    try:
        class StrictContextLoader(yaml.SafeLoader):
            def flatten_mapping(self, node):
                # SafeLoader recursively flattens merge sources before their
                # construction. Check each raw node once, before mutation, so
                # inherited overlaps retain YAML precedence, not duplicates.
                if not hasattr(self, "_checked_mappings"):
                    self._checked_mappings = set()
                if id(node) not in self._checked_mappings:
                    seen = set()
                    merge_key = object()
                    for key_node, _ in node.value:
                        if key_node.tag == "tag:yaml.org,2002:merge":
                            key = merge_key
                        elif key_node.tag == "tag:yaml.org,2002:value":
                            key = key_node.value
                        else:
                            key = self.construct_object(key_node)
                        try:
                            duplicate = key in seen
                            seen.add(key)
                        except TypeError:
                            raise yaml.constructor.ConstructorError(None, None, "invalid mapping key", key_node.start_mark)
                        if duplicate:
                            raise yaml.constructor.ConstructorError(None, None, "duplicate mapping key", key_node.start_mark)
                    self._checked_mappings.add(id(node))
                return super().flatten_mapping(node)

        data = yaml.load(text, Loader=StrictContextLoader)
        if not isinstance(data, dict):
            return {}, "Invalid context.yaml: root must be a mapping"
        if "route" in data and not isinstance(data["route"], str):
            return {}, "Invalid context.yaml: route must be a string"
        return data, None
    except (yaml.YAMLError, ValueError, TypeError, RecursionError) as exc:
        mark = getattr(exc, "problem_mark", None)
        location = f" at line {mark.line + 1}, column {mark.column + 1}" if mark else ""
        return {}, "Invalid context.yaml: malformed or ambiguous YAML" + location


def level_at_least(observed: str, required: str, manifest: dict[str, Any]) -> bool:
    levels = manifest["green_levels"]
    return observed in levels and required in levels and levels.index(observed) >= levels.index(required)
