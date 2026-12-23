#!/usr/bin/env python3
"""Dependency Resolver for multi-agent task plans.

Resolves task dependency DAGs, produces optimized phase schedules respecting:
  - Linear dependency chains (depends_on)
  - Cross-phase dependencies (tasks in later phases depend on earlier phase outputs)
  - Parallel execution windows (max concurrent tasks per phase)
  - Topological ordering guarantees (no task runs before its dependencies complete)

Usage:
  # Resolve plan phases from a plan.json
  python3 dependency_resolver.py resolve --plan-file .hermes/state/plan.json
  
  # Validate plan for cycles and consistency
  python3 dependency_resolver.py validate --plan-file .hermes/state/plan.json
  
  # Compute optimal phase schedule (respecting max_concurrent=3)
  python3 dependency_resolver.py schedule --plan-file .hermes/state/plan.json --max-concurrent 3 --format json
"""

import argparse
import json
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class Task:
    id: str
    name: str = ""
    objective: str = ""
    depends_on: list[str] = field(default_factory=list)
    parallel_eligible: bool = False
    phase: Optional[int] = None
    toolsets: list[str] = field(default_factory=lambda: ["terminal", "file", "web"])
    files: list[str] = field(default_factory=list)
    cross_phase_depends: list[str] = field(default_factory=list)  # depends on ALL tasks in prior phase
    role: str = "implementer"             # planner | reviewer | implementer | scout | verifier

    @classmethod
    def from_dict(cls, d: dict) -> "Task":
        role = d.get("role", "implementer")
        return cls(
            id=d.get("id", ""),
            name=d.get("name", d.get("objective", "")),
            objective=d.get("objective", ""),
            depends_on=d.get("depends_on", []),
            parallel_eligible=d.get("parallel_eligible", False),
            phase=d.get("phase"),
            toolsets=d.get("toolsets", ["terminal", "file", "web"]),
            files=d.get("files", d.get("changed_files", [])),
            cross_phase_depends=d.get("cross_phase_depends", []),
            role=role,
        )


# ---- Typed Edges (Graph Engineering P1) ----

EDGE_FAILURE_ACTIONS = ("block", "skip_nonblocking", "fallback_to_default", "escalate", "retry")


@dataclass
class Edge:
    """Typed edge between two tasks in a work graph.

    Extends the simple boolean `depends_on` with explicit coordination semantics:
      - schema: what data crosses the edge (e.g. {"class": "User", "fields": ["id", "email"]})
      - precondition: what must be true before the downstream task can start
      - on_failure: how to handle upstream failure
      - on_partial: how to handle partial upstream completion
      - on_handoff: hook to run when handoff occurs (e.g. "validate_t1_output")
      - output_filter: limit what context passes across the edge
    """
    from_id: str
    to_id: str
    schema: Optional[dict] = None          # expected artifact shape
    precondition: Optional[str] = None      # e.g. "T1.tests_passed >= 80%"
    on_failure: str = "block"              # block | skip_nonblocking | fallback_to_default | escalate | retry
    on_partial: Optional[str] = None       # how to handle partial completion
    on_handoff: Optional[str] = None       # hook name: "validate_output" | "strip_boilerplate" | "extract_contract"
    output_filter: Optional[list[str]] = None  # fields to pass: ["tests_passed", "changed_files"]
    label: str = ""                        # human-readable edge description

    def __post_init__(self):
        if self.on_failure not in EDGE_FAILURE_ACTIONS:
            raise ValueError(
                f"Edge {self.from_id}→{self.to_id}: invalid on_failure '{self.on_failure}'. "
                f"Must be one of: {EDGE_FAILURE_ACTIONS}"
            )

    @classmethod
    def from_dict(cls, d: dict) -> "Edge":
        return cls(
            from_id=d["from"],
            to_id=d["to"],
            schema=d.get("schema"),
            precondition=d.get("precondition"),
            on_failure=d.get("on_failure", "block"),
            on_partial=d.get("on_partial"),
            on_handoff=d.get("on_handoff"),
            output_filter=d.get("output_filter"),
            label=d.get("label", f"{d['from']}→{d['to']}"),
        )


def resolve_typed_edges(tasks: list[Task], edges_raw: Optional[list[dict]] = None) -> tuple[list[Edge], list[str]]:
    """Convert depends_on lists to typed edges, incorporating explicit edge definitions.

    Returns (typed_edges, warnings).
    """
    edges = []
    warnings = []
    task_ids = {t.id for t in tasks}

    # Process explicit typed edges first
    explicit_edges: dict[tuple[str, str], Edge] = {}
    if edges_raw:
        for e in edges_raw:
            try:
                edge = Edge.from_dict(e)
                if edge.from_id not in task_ids:
                    warnings.append(f"Edge {edge.from_id}→{edge.to_id}: 'from' task not found")
                if edge.to_id not in task_ids:
                    warnings.append(f"Edge {edge.from_id}→{edge.to_id}: 'to' task not found")
                explicit_edges[(edge.from_id, edge.to_id)] = edge
            except (KeyError, ValueError) as exc:
                warnings.append(f"Invalid edge definition: {exc}")

    # Convert depends_on to edges (only where not already explicitly defined)
    for t in tasks:
        for dep in t.depends_on:
            key = (dep, t.id)
            if key not in explicit_edges:
                edges.append(Edge(
                    from_id=dep,
                    to_id=t.id,
                    on_failure="block",
                    label=f"{dep}→{t.id}",
                ))
            else:
                edges.append(explicit_edges[key])

    return edges, warnings


def validate_typed_edges(edges: list[Edge], tasks: list[Task]) -> tuple[bool, list[str]]:
    """Validate typed edges for schema consistency and cycle safety.

    Returns (valid, errors).
    """
    errors = []
    task_ids = {t.id for t in tasks}

    # Check all edge endpoints exist
    for e in edges:
        if e.from_id not in task_ids:
            errors.append(f"Edge {e.label}: 'from' task '{e.from_id}' not in plan")
        if e.to_id not in task_ids:
            errors.append(f"Edge {e.label}: 'to' task '{e.to_id}' not in plan")

    # Check for cycles (same as validate_plan)
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {t.id: WHITE for t in tasks}
    adj = {t.id: [] for t in tasks}
    for e in edges:
        if e.from_id in adj:
            adj[e.from_id].append(e.to_id)

    def has_cycle(node: str, path: list[str]) -> bool:
        color[node] = GRAY
        for neighbor in adj.get(node, []):
            if color[neighbor] == GRAY:
                cycle_path = path + [node, neighbor]
                errors.append(f"Cycle detected in typed edges: {' → '.join(cycle_path)}")
                return True
            if color[neighbor] == WHITE:
                if has_cycle(neighbor, path + [node]):
                    return True
        color[node] = BLACK
        return False

    for tid in task_ids:
        if color[tid] == WHITE:
            has_cycle(tid, [])

    # Validate failure actions don't create dead ends
    for e in edges:
        if e.on_failure == "skip_nonblocking":
            # Check that no other task depends on this edge's to_id
            downstream = [oe for oe in edges if oe.from_id == e.to_id]
            if downstream:
                errors.append(
                    f"Edge {e.label}: on_failure='skip_nonblocking' but task '{e.to_id}' "
                    f"has downstream dependents: {[d.to_id for d in downstream]}"
                )

    return len(errors) == 0, errors


@dataclass
class Phase:
    index: int
    tasks: list[Task] = field(default_factory=list)
    label: str = ""

    @property
    def parallel_groups(self) -> list[list[Task]]:
        """Group tasks into parallel execution batches within this phase."""
        # Tasks without inter-dependencies can run in parallel
        # Tasks with dependencies on same-phase tasks must run sequentially
        
        # Build intra-phase dependency graph
        task_ids = {t.id for t in self.tasks}
        dep_graph: dict[str, set[str]] = {t.id: set() for t in self.tasks}
        
        for t in self.tasks:
            for dep in t.depends_on:
                if dep in task_ids:  # Only intra-phase deps matter here
                    dep_graph[t.id].add(dep)
        
        # Kahn's algorithm for topological levels
        in_degree = {tid: len(deps) for tid, deps in dep_graph.items()}
        task_map = {t.id: t for t in self.tasks}
        
        levels: list[list[Task]] = []
        current_level = [tid for tid, deg in in_degree.items() if deg == 0]
        
        while current_level:
            levels.append([task_map[tid] for tid in sorted(current_level)])
            next_level = []
            for tid in current_level:
                for other_tid, deps in dep_graph.items():
                    if tid in deps:
                        in_degree[other_tid] -= 1
                        if in_degree[other_tid] == 0:
                            next_level.append(other_tid)
            current_level = next_level
        
        return levels


def parse_plan(plan_file: Path) -> tuple[list[Task], dict]:
    """Parse a plan.json and return resolved tasks + metadata."""
    if not plan_file.exists():
        print(f"Error: Plan file not found: {plan_file}", file=sys.stderr)
        return [], {}

    try:
        raw = plan_file.read_text()
        plan = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in {plan_file}: {e}", file=sys.stderr)
        return [], {}
    except PermissionError as e:
        print(f"Error: Cannot read {plan_file}: {e}", file=sys.stderr)
        return [], {}

    # Schema validation
    if not isinstance(plan, dict):
        print(f"Error: {plan_file} is not a JSON object", file=sys.stderr)
        return [], {}
    if "tasks" not in plan or not isinstance(plan["tasks"], list):
        print(f"Error: {plan_file} missing 'tasks' array", file=sys.stderr)
        return [], {}

    tasks_raw = plan.get("tasks", [])
    tasks = []
    for i, t in enumerate(tasks_raw):
        try:
            tasks.append(Task.from_dict(t))
        except (KeyError, ValueError, TypeError) as e:
            print(f"Error: Invalid task at index {i} in {plan_file}: {e}", file=sys.stderr)
            # Continue with remaining tasks for partial validation

    meta = plan.get("meta", {})
    return tasks, meta


def validate_plan(tasks: list[Task]) -> tuple[bool, list[str]]:
    """Validate a plan for DAG correctness. Returns (valid, errors)."""
    errors = []
    task_ids = {t.id for t in tasks}
    
    # Check all dependency references exist
    for t in tasks:
        for dep in t.depends_on:
            if dep not in task_ids:
                errors.append(f"Task '{t.id}' depends on unknown task '{dep}'")
    
    # Detect cycles via DFS
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {t.id: WHITE for t in tasks}
    adj = {t.id: [d for d in t.depends_on if d in task_ids] for t in tasks}
    
    def has_cycle(node: str, path: list[str]) -> bool:
        color[node] = GRAY
        for neighbor in adj.get(node, []):
            if color[neighbor] == GRAY:
                cycle_path = path + [node, neighbor]
                errors.append(f"Cycle detected: {' → '.join(cycle_path)}")
                return True
            if color[neighbor] == WHITE:
                if has_cycle(neighbor, path + [node]):
                    return True
        color[node] = BLACK
        return False
    
    for tid in task_ids:
        if color[tid] == WHITE:
            has_cycle(tid, [])
    
    # Check cross-phase dependency validity
    phases_present = {t.phase for t in tasks if t.phase is not None}
    for t in tasks:
        if t.cross_phase_depends:
            if t.phase is None:
                errors.append(f"Task '{t.id}' has cross_phase_depends but no phase assigned")
    
    # Check parallel_eligible with depends_on
    for t in tasks:
        if t.parallel_eligible and t.depends_on:
            # It's valid to have both — means "can run in parallel WITH its dependencies resolved"
            pass
    
    return len(errors) == 0, errors


def topological_sort(tasks: list[Task]) -> list[Task]:
    """Topologically sort tasks respecting dependencies. Returns sorted list."""
    task_ids = {t.id for t in tasks}
    task_map = {t.id: t for t in tasks}
    
    # Build graph
    in_degree = {t.id: 0 for t in tasks}
    adj = {t.id: [] for t in tasks}
    
    for t in tasks:
        for dep in t.depends_on:
            if dep in task_ids:
                in_degree[t.id] += 1
                if dep in adj:
                    adj[dep].append(t.id)
    
    # Kahn's algorithm
    queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
    result = []
    
    while queue:
        tid = queue.popleft()
        result.append(task_map[tid])
        for neighbor in adj.get(tid, []):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)
    
    if len(result) != len(tasks):
        remaining = [t.id for t in tasks if t.id not in {r.id for r in result}]
        print(f"Warning: {len(remaining)} tasks not reachable (cycle or orphan): {remaining}", file=sys.stderr)
        result.extend([task_map[tid] for tid in remaining])
    
    return result


def schedule_phases(tasks: list[Task], max_concurrent: int = 3) -> list[Phase]:
    """Compute optimal phase schedule respecting dependencies and concurrency limits.
    
    Strategy:
    1. Topologically sort all tasks
    2. Group into phases where:
       - Tasks in a phase have all deps satisfied by prior phases
       - Max `max_concurrent` parallel tasks per phase
       - Tasks marked as parallel_eligible can run concurrently
    3. Tasks with depends_on relationships within same phase are serialized
    """
    if not tasks:
        return []
    
    # Auto-assign phases if not already set, using topological levels
    sorted_tasks = topological_sort(tasks)
    task_map = {t.id: t for t in tasks}
    
    # Compute topological level for each task (longest path from any root)
    levels: dict[str, int] = {}
    
    def compute_level(tid: str, visited: set[str]) -> int:
        if tid in levels:
            return levels[tid]
        if tid in visited:
            return 0  # Cycle handled by validate
        visited.add(tid)
        
        t = task_map.get(tid)
        if not t:
            return 0
        
        max_dep_level = 0
        for dep in t.depends_on:
            if dep in task_map:
                max_dep_level = max(max_dep_level, compute_level(dep, visited | {tid}))
        
        levels[tid] = max_dep_level + 1
        return levels[tid]
    
    for t in sorted_tasks:
        compute_level(t.id, set())
    
    # Group by level
    level_groups: dict[int, list[Task]] = defaultdict(list)
    for t in sorted_tasks:
        lvl = levels.get(t.id, 0)
        level_groups[lvl].append(t)
    
    # Build phases, splitting levels that exceed max_concurrent
    phases = []
    phase_idx = 0
    
    for lvl in sorted(level_groups.keys()):
        group = level_groups[lvl]
        
        # Parallel-eligible tasks can all go in one batch
        parallel_tasks = [t for t in group if t.parallel_eligible]
        sequential_tasks = [t for t in group if not t.parallel_eligible]
        
        # If group size <= max_concurrent, single phase
        if len(group) <= max_concurrent:
            phases.append(Phase(
                index=phase_idx,
                tasks=group,
                label=f"Phase {phase_idx + 1}: Level {lvl}"
            ))
            phase_idx += 1
        else:
            # Split into batches of max_concurrent, keeping parallel tasks together first
            batch_tasks = parallel_tasks.copy()
            
            # First batch: parallel tasks (up to max_concurrent)
            if batch_tasks:
                phases.append(Phase(
                    index=phase_idx,
                    tasks=batch_tasks[:max_concurrent],
                    label=f"Phase {phase_idx + 1}: Level {lvl} (parallel batch)"
                ))
                phase_idx += 1
                
                # Remaining parallel + sequential
                remaining = batch_tasks[max_concurrent:] + sequential_tasks
            else:
                remaining = sequential_tasks
            
            # Distribute remaining evenly
            for i in range(0, len(remaining), max_concurrent):
                batch = remaining[i:i + max_concurrent]
                if batch:
                    phases.append(Phase(
                        index=phase_idx,
                        tasks=batch,
                        label=f"Phase {phase_idx + 1}: Level {lvl} (batch {i // max_concurrent + 1})"
                    ))
                    phase_idx += 1
    
    return phases


def cmd_resolve(args):
    """Resolve plan dependencies and output phase schedule."""
    tasks, meta = parse_plan(Path(args.plan_file))
    if not tasks:
        return 1
    
    valid, errors = validate_plan(tasks)
    if not valid:
        print("Plan validation FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    # Resolve typed edges from plan (top-level or meta)
    plan_raw = json.loads(Path(args.plan_file).read_text())
    edges_raw = plan_raw.get("edges", plan_raw.get("meta", {}).get("edges", []))
    typed_edges, edge_warnings = resolve_typed_edges(tasks, edges_raw)
    edges_valid, edge_errors = validate_typed_edges(typed_edges, tasks)

    if not edges_valid:
        print("Typed edge validation FAILED:")
        for e in edge_errors:
            print(f"  - {e}")
        return 1

    # Topological sort
    sorted_tasks = topological_sort(tasks)
    
    # Assign dependency depth
    task_map = {t.id: t for t in tasks}
    depth: dict[str, int] = {}
    
    def compute_depth(tid: str, visited: set[str]) -> int:
        if tid in depth:
            return depth[tid]
        if tid in visited:
            return 0
        visited.add(tid)
        t = task_map.get(tid)
        if not t:
            return 0
        max_dep = 0
        for dep in t.depends_on:
            if dep in task_map:
                max_dep = max(max_dep, compute_depth(dep, visited | {tid}))
        depth[tid] = max_dep + 1
        return depth[tid]
    
    for t in tasks:
        compute_depth(t.id, set())
    
    max_concurrent = getattr(args, 'max_concurrent', 3)
    phases = schedule_phases(tasks, max_concurrent)
    
    output = {
        "plan_file": str(args.plan_file),
        "total_tasks": len(tasks),
        "total_phases": len(phases),
        "max_concurrent": max_concurrent,
        "topological_order": [t.id for t in sorted_tasks],
        "dependency_depths": {t.id: depth.get(t.id, 0) for t in sorted_tasks},
        "phases": [
            {
                "index": p.index,
                "label": p.label,
                "task_count": len(p.tasks),
                "tasks": [t.id for t in p.tasks],
                "parallel_groups": [
                    [t.id for t in group]
                    for group in p.parallel_groups
                ],
            }
            for p in phases
        ],
        "parallel_efficiency": round(
            len(tasks) / len(phases) / max_concurrent * 100, 1
        ) if phases else 0,
        "typed_edges": [
            {
                "from": e.from_id,
                "to": e.to_id,
                "schema": e.schema,
                "precondition": e.precondition,
                "on_failure": e.on_failure,
                "on_partial": e.on_partial,
                "on_handoff": e.on_handoff,
                "output_filter": e.output_filter,
            }
            for e in typed_edges
        ],
        "edge_warnings": edge_warnings,
    }
    
    if args.format == "json":
        print(json.dumps(output, indent=2))
    else:
        print(f"\nDependency Resolution Report")
        print(f"============================")
        print(f"Tasks: {output['total_tasks']}  |  Phases: {output['total_phases']}  |  Max Concurrent: {max_concurrent}")
        print(f"Topological Order: {' → '.join(output['topological_order'])}")
        print()
        for p in phases:
            print(f"  {p.label}:")
            for group in p.parallel_groups:
                parallel_mark = "∥" if len(group) > 1 else "→"
                task_names = [f"{t.id} ({t.name[:30]})" for t in group]
                print(f"    {parallel_mark} {', '.join(task_names)}")
        print()
        print(f"Parallel efficiency: {output['parallel_efficiency']}%")
    
    return 0


def cmd_validate(args):
    """Validate a plan file for dependency issues."""
    tasks, meta = parse_plan(Path(args.plan_file))
    if not tasks:
        return 1
    
    valid, errors = validate_plan(tasks)
    
    # Additional checks
    warnings = []
    
    # Check for isolated tasks without any dependencies
    has_deps = set()
    is_dep_of = set()
    for t in tasks:
        if t.depends_on:
            has_deps.add(t.id)
        for dep in t.depends_on:
            is_dep_of.add(dep)
    
    isolated = [t.id for t in tasks if t.id not in has_deps and t.id not in is_dep_of]
    if len(isolated) == len(tasks) and len(tasks) > 1:
        warnings.append(f"All tasks are isolated (no dependency edges). Consider parallel execution.")
    
    # Check for tasks with parallel_eligible but shared files
    for i, t1 in enumerate(tasks):
        for t2 in tasks[i+1:]:
            if t1.parallel_eligible and t2.parallel_eligible:
                shared = set(t1.files) & set(t2.files)
                if shared:
                    warnings.append(f"Tasks '{t1.id}' and '{t2.id}' are both parallel_eligible but share files: {shared}")
    
    if args.format == "json":
        print(json.dumps({
            "valid": valid,
            "errors": errors,
            "warnings": warnings,
            "task_count": len(tasks),
            "dependency_edges": sum(len(t.depends_on) for t in tasks),
        }, indent=2))
    else:
        if valid:
            print(f"✓ Plan valid: {len(tasks)} tasks, {sum(len(t.depends_on) for t in tasks)} dependency edges")
        else:
            print(f"✗ Plan invalid:")
            for e in errors:
                print(f"  ERROR: {e}")
        
        if warnings:
            for w in warnings:
                print(f"  WARN: {w}")
    
    return 0 if valid else 1


def cmd_schedule(args):
    """Optimize phase scheduling."""
    tasks, meta = parse_plan(Path(args.plan_file))
    if not tasks:
        return 1
    
    valid, errors = validate_plan(tasks)
    if not valid:
        print("Cannot schedule: plan validation failed", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    
    max_concurrent = args.max_concurrent
    phases = schedule_phases(tasks, max_concurrent)
    
    # Calculate efficiency metrics
    total_time_units = len(phases)  # simplified: each phase = 1 time unit
    sequential_time = len(tasks)     # if all serial
    speedup = sequential_time / total_time_units if total_time_units > 0 else 1
    
    schedule = {
        "plan_file": str(args.plan_file),
        "max_concurrent": max_concurrent,
        "total_phases": len(phases),
        "total_tasks": len(tasks),
        "sequential_time_units": sequential_time,
        "parallel_time_units": total_time_units,
        "speedup": round(speedup, 2),
        "schedule": [],
    }
    
    for p in phases:
        phase_entry = {
            "phase": p.index + 1,
            "label": p.label,
            "wave": [],
        }
        
        for group in p.parallel_groups:
            wave = {
                "parallel": len(group) > 1,
                "tasks": [
                    {
                        "id": t.id,
                        "name": t.name,
                        "depends_on": t.depends_on,
                        "files": t.files,
                    }
                    for t in group
                ],
            }
            phase_entry["wave"].append(wave)
        
        schedule["schedule"].append(phase_entry)
    
    if args.format == "json":
        print(json.dumps(schedule, indent=2))
    else:
        print(f"\nOptimized Phase Schedule ({max_concurrent} concurrent)")
        print(f"============================================")
        print(f"Sequential: {sequential_time} time units  →  Parallel: {total_time_units} time units")
        print(f"Speedup: {speedup:.1f}×")
        print()
        for p in phases:
            print(f"Phase {p.index + 1}:")
            for group in p.parallel_groups:
                if len(group) > 1:
                    task_strs = [f"{t.id}" for t in group]
                    print(f"  ∥ {' | '.join(task_strs)}")
                else:
                    print(f"  → {group[0].id}")
        print()
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="DAG Dependency Resolver for multi-agent task plans")
    
    sub = parser.add_subparsers(dest="command")
    
    p_resolve = sub.add_parser("resolve", help="Resolve dependencies and output phase schedule")
    p_resolve.add_argument("--plan-file", required=True, help="Path to plan.json")
    p_resolve.add_argument("--max-concurrent", type=int, default=3, help="Max concurrent tasks per phase")
    p_resolve.add_argument("--format", choices=["json", "text"], default="text")
    
    p_validate = sub.add_parser("validate", help="Validate plan for cycles and consistency")
    p_validate.add_argument("--plan-file", required=True)
    p_validate.add_argument("--format", choices=["json", "text"], default="text")
    
    p_schedule = sub.add_parser("schedule", help="Optimize phase schedule")
    p_schedule.add_argument("--plan-file", required=True)
    p_schedule.add_argument("--max-concurrent", type=int, default=3)
    p_schedule.add_argument("--format", choices=["json", "text"], default="text")
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    commands = {
        "resolve": cmd_resolve,
        "validate": cmd_validate,
        "schedule": cmd_schedule,
    }
    
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
