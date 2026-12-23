# Score Improvement Methodology: P1→P2→P3 Priority-Driven Optimization

This reference documents the repeatable pattern for improving workflow pack scores by priority tier. Used in the v2.7.0→v2.8.0→v2.9.0 optimization (93.3→95.0→95.2).

## Phase Structure

### Analysis Phase (before coding)

1. Run `./scripts/run-pack-audit.sh` once to get the current pack-local structural/hardening and integrity state
2. Read `last-known-acceptance-status.md` for dimension scores and known gaps
3. Identify dimensions below target threshold (≤90 for P1, ≤93 for P2)
4. Classify gaps by impact-to-effort ratio:

| Priority | Threshold | Impact | Typical actions |
|----------|-----------|--------|-----------------|
| P1 | Score ≤90 | Blocks adoption | Missing docs, missing automate-able workflows |
| P2 | Score ≤93 | Near-commercial | Missing scripts, incomplete integration |
| P3 | Score ≤95 | Polish gap | Advanced patterns, real-time systems |

### Implementation Phase

For each priority tier, follow this pattern per dimension:

1. **Identify the gap** — What CONCRETE capability is missing? (not "score is low")
2. **Design the narrowest fix** — Prefer a single script + skill update over multi-file refactors
3. **Implement** — Create script/template/reference + update SKILL.md
4. **Verify** — Run the script with real inputs, confirm it works
5. **Document** — Update last-known-acceptance-status + external docs

### Verification Checklist (per dimension)

- [ ] New script runs without errors on test inputs
- [ ] New script handles edge cases (empty input, malformed input, missing files)
- [ ] SKILL.md updated with command examples matching actual script interface
- [ ] README.md references updated if new documents added
- [ ] External docs (ai_tools/ directory) version and score synced

## v2.7.0→v2.9.0 Case Study

### P1 (Adoption blockers, ≤90)

| Dimension | From | To | What was missing | Fix |
|-----------|------|----|-----------------|-----|
| Onboarding | 90 | 94 | No English quickstart | QUICKSTART.md + enhanced bootstrap |
| Collaboration | 92 | 95 | Manual PR labeling/assigning | pr_auto_label.py + PR template + CI integration |

### P2 (Near-commercial, ≤93)

| Dimension | From | To | What was missing | Fix |
|-----------|------|----|-----------------|-----|
| Security | 93 | 95 | No SLA tracking for vulns | vulnerability_sla_tracker.py + weekly scan CI |
| Multi-Agent Deps | 80 | 88 | Linear-only dependencies | dependency_resolver.py + DAG + cross-phase |
| Multi-Agent Safety | 85 | 90 | Static-only conflict detection | runtime_conflict_detector.py + 4-layer detection |

### P3 (Polish, ≤95)

| Dimension | From | To | What was missing | Fix |
|-----------|------|----|-----------------|-----|
| Multi-Agent State | 83 | 88 | File-overwrite polling | message_bus.py + JSONL event bus |
| Multi-Agent Recovery | 83 | 86 | All-or-nothing failure | graceful_degradation.py + 5-tier strategy |

### Results

- Composite: 93.3 → 95.2 (+1.9)
- Multi-Agent: 84 → 88 (+4)
- Zero regression in any dimension
- All new scripts verified with test inputs

## Pitfalls

1. **Over-estimating score gains.** A single script typically adds 2-4 points to one dimension. A dimension with multiple gaps may need 2-3 items to reach target. Don't promise a 5-point jump from one fix.

2. **Under-estimating external doc sync.** After every batch of changes the four maintained documents (ai_tools/software-development-quickstart.md, ai_tools/software-development-quickstart.zh-CN.md, ai_tools/software-development-training-manual.md, ai_tools/software-development-training-manual.zh-CN.md) need version and metric updates. `scripts/sync-external-docs.py --apply` rewrites the measured-inventory headers, but prose versions and scores are still manual — `--check` will not catch them.

3. **Script argument order.** Python argparse with subparsers requires global args (`--db`, `--state-dir`) BEFORE the subcommand. All new scripts follow this convention. Test with the arg order shown in the SKILL.md examples.

4. **Island skills inflate audit failures.** `hermes-s6-container-supervision` (v1.0.0) causes structural/hardening FAIL in every audit run but is NOT part of the pack. Ignore these failures when evaluating pack scores.
