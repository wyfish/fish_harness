from pathlib import Path


PACK_ROOT = Path(__file__).resolve().parents[2]


def test_canonical_review_policy_is_bounded_and_timeout_safe():
    independent_review = (PACK_ROOT / "independent-review" / "SKILL.md").read_text()
    dual_review = (PACK_ROOT / "dual-review" / "SKILL.md").read_text()
    packet = (PACK_ROOT / "dual-review" / "templates" / "review-packet-template.md").read_text()
    timeout_ref = (
        PACK_ROOT
        / "workflow-pack-acceptance-suite"
        / "references"
        / "independent-review-timeout-and-exact-tag.md"
    ).read_text()

    required_policy_terms = [
        "one coherent acceptance slice",
        "6 material acceptance criteria",
        "15 changed files",
        "one narrow compile",
        "one focused runtime probe",
        "240 seconds",
        "NO VERDICT",
    ]
    for term in required_policy_terms:
        assert term in independent_review, f"{term} should be in independent-review"
    # dual-review should reference independent-review for scope/budget
    assert "independent-review" in dual_review

    for field in [
        "acceptance_criteria_count",
        "changed_files_count",
        "command_budget",
        "time_budget_seconds",
        "precomputed_evidence",
    ]:
        assert field in packet, field

    assert "Do not repeatedly dispatch the same monolithic review" in timeout_ref
    assert "retry once" in timeout_ref
    assert "split into a smaller packet" in timeout_ref


def test_portable_and_generator_surfaces_state_bounded_review_policy():
    portable_root = Path("/Users/yuwang/ai_tools/portable-dev-pack")
    portable_method = (portable_root / "METHODOLOGY.md").read_text()
    portable_method_zh = (portable_root / "METHODOLOGY.zh-CN.md").read_text()
    portable_template = (portable_root / "templates" / "review-template.md").read_text()
    generator = Path(
        "/Users/yuwang/ai_tools/create-hermes-project/create-hermes-project.sh"
    ).read_text()

    assert "6 material acceptance criteria" in portable_method
    assert "15 changed files" in portable_method
    assert "240-second" in portable_method
    assert "6 条实质验收标准" in portable_method_zh
    assert "15 个变更文件" in portable_method_zh
    assert "240 秒" in portable_method_zh
    assert "Time budget" in portable_template
    assert "Scope budget" in portable_template
    assert "<=6 material criteria / <=15 changed files" in generator
    assert "240s target" in generator


def test_review_budget_projection_cannot_drift() -> None:
    """Static projections of the packet budget must match canon.

    Runtime enforcement of the same limits is covered by test_gate_enforcer.py
    (packet counts) and test_boundary_coverage_budget_follows_canon (boundary
    registry); this test pins the surfaces those tests cannot see.
    """
    import json

    canon = json.loads(
        (PACK_ROOT / "workflow-shared-references" / "references" / "route-contracts.json").read_text()
    )
    contract = canon["review_boundary_contract"]
    assert contract["max_material_criteria"] == 6
    assert contract["max_covered_files"] == 15
    assert "15-file budget" in json.dumps(contract)

    enforcer_source = (PACK_ROOT / "workflow-shared-references" / "scripts" / "gate_enforcer.py").read_text()
    assert '["max_material_criteria"]' in enforcer_source
    assert '["max_covered_files"]' in enforcer_source
    assert "exceeds 3 acceptance criteria" not in enforcer_source
    assert "exceeds 5 changed files" not in enforcer_source

    independent_review = (PACK_ROOT / "independent-review" / "SKILL.md").read_text()
    assert ">5 files" not in independent_review

    packet_schema = (PACK_ROOT / "dual-review" / "templates" / "review-packet-template.md").read_text()
    for term in (
        "acceptance_criteria_count: <1-6",
        "changed_files_count: <1-15",
        "`acceptance_criteria_count` ≤ 6",
        "`changed_files_count` ≤ 15",
    ):
        assert term in packet_schema, term

    portable_root = Path("/Users/yuwang/ai_tools/portable-dev-pack")
    shared_defs = (portable_root / "scripts" / "shared_defs.py").read_text()
    assert "('acceptance_criteria_count', 6), ('changed_files_count', 15)" in shared_defs
    assert "('acceptance_criteria_count', 3)" not in shared_defs
    for adapter in ("claude-code.md", "codex.md", "gemini.md"):
        text = (portable_root / "tools" / adapter).read_text()
        assert "≤6 AC and ≤15 changed files" in text, adapter
