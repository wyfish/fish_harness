# Post-Change Pack Verification Checklist

Match checks to the accepted decision/scope. A pack edit does not automatically authorize external sync, release, Live fan-out or commercial scoring.

## Routine (default)

```bash
bash ./scripts/run-pack-audit.sh --tier routine
```

The runner owns each pack-local control exactly once: structural/hardening, internal integrity, reference self-test/full check, template consistency, inventory/version, capability matrix, adversarial probes, pytest and multi-agent control-plane harnesses. Do not repeat those constituent commands in the same audit. Record actual test IDs/outcomes; keep failures visible. `check-inventory-counts.py` alone owns version/inventory drift, including README/matrix/support/index/source_pack. Do not add a manual count/version rescan.

Use `references/root-doc-audit-checklist.md` for nonautomatable installation/teaching semantics only. Word/regex presence is advisory documentation lint, not behavioral evidence; broken YAML/files/references/contracts and real safety/AC failures still block. Routine Live is NOT RUN, commercial readiness NOT ASSESSED.

## Release (explicit)

```bash
PACK_EVIDENCE_STATE=/absolute/authorized/evidence-state \
  bash ./scripts/run-pack-audit.sh --tier release
```

Release retains exact-candidate durable Live validation; missing/stale/invalid/wrong-candidate bundle fails. Local bundle integrity is not identity attestation. Execute accepted Track B cases; authorized external distribution/portable checks remain separate controlled roots, using `--check` unless sync is explicitly approved. No blanket `--apply` or Live requirement follows unrelated prose drift.

## Changed capability / business acceptance

When routing, gates, enforcement or a claimed Live capability changes, execute or reference the strongest affected negative scenario under the accepted task scope, and disclose unexecuted claims. Actual production security behavior is not downgraded merely because its prose is lint. Preserve full implementation TDD/review/final obligations separately from audit tier.

Static coverage ≠ behavioral execution ≠ commercial delivery. Record per-AC observations, current source/environment, historical regression and remaining obligations. No score or routine PASS grants PRODUCTION-READY, release or commercial signoff.
