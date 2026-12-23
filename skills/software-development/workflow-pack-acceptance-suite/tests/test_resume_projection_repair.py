"""I3: executable checks of the flowchart's canonical review prerequisite."""
from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

PACK = Path(__file__).resolve().parents[2]
FLOWCHART = PACK / "claw-inspired-operator/references/dispatch-flowchart.md"
CANON = PACK / "workflow-shared-references/references/route-contracts.json"


def graph():
    text = FLOWCHART.read_text()
    diagram = text.split("```mermaid\n", 1)[1].split("```", 1)[0]
    nodes = dict(re.findall(r'(\w+)\["([^"\n]*)"\]', diagram))
    edges = []
    for line in diagram.splitlines():
        # Strip declarations/labels so a chained A --> B --> C is three nodes.
        line = re.sub(r'\["[^"\n]*"\]', '', line)
        line = re.sub(r'\|[^|]*\|', '', line)
        for source, target in re.findall(r'(\w+)\s*(?:-->|-\.->)\s*(?=(\w+))', line):
            edges.append((source, target))
    return text, diagram, nodes, edges


def test_missing_review_reenters_independent_not_dual():
    _, diagram, nodes, edges = graph()
    recovery = re.search(r'RESUME_GATE -->\|missing review\| (\w+)', diagram)
    assert recovery is not None, "missing-review recovery edge absent"
    target = recovery.group(1)
    assert "independent-review" in nodes[target], "missing review bypasses its independent prerequisite"
    canon = json.loads(CANON.read_text())["routes"]
    # The recovery dispatch must route to each lane's independent prerequisite,
    # not to their dual/final gate or one unconditional full-lane review.
    for lane, review_node in {"lean": "L4", "full": "FL4"}.items():
        assert canon[lane]["gates"].index("independent-review") < canon[lane]["gates"].index("dual-review")
        assert (target, review_node) in edges
        assert re.search(rf'{target} -->\|[^|]*{lane}[^|]*\| {review_node}\b', diagram)
        assert f'×{canon[lane]["independent_review_count"]}' in nodes[review_node]
    assert not any(source == target and "dual-review" in nodes.get(dest, "") for source, dest in edges)


@pytest.mark.parametrize("lane,node_ids", [
    ("lean", ["L1", "L2", "L4", "L5", "L6"]),
    ("full", ["FL1", "FL2", "FL4", "FL5", "FL6"]),
])
def test_review_chains_project_canonical_gate_order(lane, node_ids):
    _, _, nodes, edges = graph()
    route = json.loads(CANON.read_text())["routes"][lane]
    assert len(node_ids) == len(route["gates"])
    expected_labels = {"spec": "short spec", "plan": "bounded tasks", "independent-review": "independent review"}
    for gate, node in zip(route["gates"], node_ids):
        assert expected_labels.get(gate, gate) in nodes[node]
    # Implementation/TDD is between plan and independent review, never bypassed.
    expanded = node_ids[:2] + (["L3"] if lane == "lean" else ["FL3"]) + node_ids[2:]
    assert all(edge in edges for edge in zip(expanded, expanded[1:]))
    assert f'({route["verification_level"]}' in nodes[node_ids[-1]]


def test_graph_edges_resolve_and_all_canonical_routes_remain_present():
    text, _, nodes, edges = graph()
    assert edges
    assert all(source in nodes and target in nodes for source, target in edges)
    routes = json.loads(CANON.read_text())["routes"]
    table_routes = set(re.findall(r'^\| \*\*(\w+)\*\* \|', text, re.MULTILINE))
    assert table_routes == set(routes)
    route_nodes = {"fast": "FAST", "exploratory": "EXPLORE", "investigation": "INVESTIGATE", "lean": "LEAN", "full": "FULL", "hotfix": "HOTFIX", "ai_release": "AI", "audit": "AUDIT"}
    assert set(route_nodes) == set(routes)
    assert all(node in nodes for node in route_nodes.values())
