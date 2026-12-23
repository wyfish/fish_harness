# Capability and Release Gates

This release surface now has machine-readable gates, but the status remains
truthful about what is and is not implemented.

## Machine-readable capability matrix

Run:

```bash
python workflow-shared-references/scripts/check_capability_matrix.py
```

Source: `workflow-shared-references/capability-matrix.json`.
It distinguishes native runtime, executable control-plane, documented protocol,
and unavailable distributed capabilities. `SUPPORTED_WITH_FRESH_EVIDENCE` still
requires candidate-bound live-E2E evidence.

## Commercial hard gate

Run:

```bash
python scripts/commercial-release-gate.py --root . --output release-gate.json
```

The gate aggregates its required technical checks. Its current owning path runs
pack audit and capability checks; use it as a separate authorized diagnostic,
not appended after the audit in the same CI job. Strict required-check PASS is
the technical acceptance contract: AVAILABLE, NOT_VERIFIED, FAIL, unknown or
exceptional results must not become an aggregate PASS. The implementation must
be checked against actual focused CLI/JSON evidence after the core owner freezes.

Discovery of `pip-audit`, `gitleaks`, `syft` or `cosign` does not execute a scanner,
produce an SBOM/signature, verify trust or establish artifact provenance. Missing
execution/artifact/trust evidence is NOT_VERIFIED and blocks a ready verdict.
The checked-in `.github/workflows/software-skill-pack-audit.yml` does **not**
currently invoke this diagnostic gate, security_enforcer or those four tools.
The template must not claim otherwise. Configuration is not hosted execution.

## Required commands and ceremony reduction

Run:

```bash
python workflow-shared-references/scripts/generate_required_commands.py --route fast --json
```

The command generator emits the minimum route-specific command set. It does not
turn placeholders or unexecuted commands into evidence.

Review batching is now the default planning mode for completed tasks with
non-overlapping file surfaces and no dependencies; unsafe/incomplete tasks remain
solo reviews via `review_batcher.plan_review()`.

## Adversarial probes

Run:

```bash
python workflow-pack-acceptance-suite/scripts/adversarial_control_plane_probe.py
```

This covers malformed plans and overlapping parallel surfaces. It is a small
repository-local defect probe, not mutation testing, distributed failure
injection, or cross-provider model evaluation.

## Technical evidence not established by these changes

- Exact candidate hosted matrix results: NOT_ESTABLISHED until commit-bound job evidence exists.
- Public immutable commit/tag/archive identity and artifact signature/SBOM/provenance verification: NOT_ESTABLISHED without actual bound artifacts and trust checks.
- Historical install/update/uninstall/rollback lifecycle coverage: NOT_ESTABLISHED; current INSTALL snippets are manual first-copy/backup boundaries, not a lifecycle engine.
- Long-run/soak reliability and retry/rework quality results: NOT_ESTABLISHED without recorded runtime samples.
- Provider usage, effective pricing and paired-task economics: UNKNOWN without source data; shorter prose is no bill reduction or hard budget.

This is a technical evidence inventory, not a change to legal, support or commercial policy.

## Explicitly not implemented by these changes

- cross-machine workers
- durable queue
- automatic coordinator failover
- external shared state
- hard provider token budgets
- automatic heterogeneous model routing
- full mutation testing
- provider/model behavioral consistency testing
- signed artifact production without configured signing credentials/tools
- a complete historical upgrade/uninstall matrix
