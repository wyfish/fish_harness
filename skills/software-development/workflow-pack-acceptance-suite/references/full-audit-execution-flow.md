# Full Audit Execution Flow

Choose the decision tier first. Routine maintenance is not release/commercial assessment; a full implementation route still retains its own TDD/review/final gates.

## Routine — one owning chain

```bash
bash ./scripts/run-pack-audit.sh --tier routine
# Omitting --tier selects routine.
```

The runner executes each distinct pack-local control once: structural/hardening, internal integrity, reference self-test/full check, templates, inventory/version, capability matrix, adversarial probes, full pytest and both multi-agent control-plane harnesses. Do not repeat those constituent commands in the same audit. Read actual per-control results and collected IDs; exit 0 alone does not prove the user's business AC.

`check-inventory-counts.py` alone owns active manifests, root counts, support/matrix versions, skill-index, portable source_pack and bilingual README inventories. Other checkers retain structural responsibilities without repeating version scans. Broken YAML/JSON, missing files, dangling/unsafe references and real machine-contract/test failures remain blocking. Heading/word/regex checks are **documentation lint (advisory)**, not an executed safety gate. A consequential semantic defect can still be a blocking acceptance finding after analysis; lint never authorizes bypassing production guards or gates.

Apply `references/root-doc-audit-checklist.md` only to installation/teaching semantics automation cannot decide. Do not recount manifests or demand Live for ordinary document drift. The runner respects allowed TMPDIR (fallback `$HOME/.hermes/cache/scratch`), disables bytecode and keeps artifacts outside source. Guard fixtures isolate simulated home/management roots; changing temp location does not prove business correctness. Disclose historical environment-sensitive failures, never rewrite baseline as PASS.

## Release — explicit candidate-bound Live requirement

```bash
PACK_EVIDENCE_STATE=/absolute/authorized/evidence-state \
  bash ./scripts/run-pack-audit.sh --tier release
```

Release adds validation of the explicit `live-bundle` for the exact current candidate. Missing/stale/invalid/wrong-candidate evidence fails closed. Valid local bundle integrity is **not platform identity attestation**. Preserve real fan-out transcripts/completion/artifacts/execution and independent parent replay; offline fixtures are not real Live agents. The runner neither generates missing evidence nor chooses historical bundles.

Track B executed cases and separately authorized external distribution `--check` remain release obligations. Portable/external checks operate only on declared controlled roots. No automatic `--apply`, version bump, tag, sync or publish follows routine PASS. When behavior affecting a claimed Live capability changes, execute its accepted scenario or disclose the gap; this is not a blanket Live requirement for prose edits.

## Track A — structural/static evidence

Use the owning runner results, not duplicate version scans. Record structural acceptance, documentation coverage and lint separately. Consult `references/version-bump-runbook.md` only for an approved version change.

## Track B — behavioral acceptance

### Static methodology coverage

Map maintained scenarios to source/canon rules. Semantic mapping is stronger than keywords but both are static evidence. Record coverage and unresolved semantics; behavioral verdict is **NOT RUN**, never PASS from covered words or rules.

### Executed control-plane / Live cases

Execute accepted scenarios against the current candidate; retain argv/cwd, collected IDs/outcomes, observations, environment, source identity and raw artifacts. PASS applies only to disclosed executed scope. Real independent sessions are needed for Live model/fan-out claims; fixtures or replay integrity are not native identity/enforcement evidence.

Track D TODO smoke proves only observed HTTP/CRUD/bad-input/frontend wiring. Disclose a DOM emulator; it is not real-browser UX. For persistence changes, read back backend business terminal state after refresh/re-query, not only a success page. Smoke says nothing about untested payment, permission, concurrency, retry or durability invariants.

## Track C — explicit commercial assessment

Use `references/commercial-readiness-evaluation.md` and `references/productization-and-multi-agent-reality-check.md`. Separate internal methodology quality, controlled delivery, public commercial maturity and multi-agent runtime capability. Scores are scoped dated judgments, not production-readiness gates. Unknown installer/migration/legal/support/operational evidence stays UNKNOWN; never derive PRODUCTION-READY or SCALE-READY from a composite score.

## Report Format

```text
audit_tier: routine | release
candidate / environment / execution_refs: <actual bindings>
Track A structural: PASS | FAIL — <actual controls>
Documentation coverage/lint: <static findings and unresolved semantics>
Track B behavioral: PASS | FAIL | PARTIAL | NOT RUN — <executed IDs/scope only>
Live bundle integrity: PASS | FAIL | NOT RUN — <explicit bundle; not identity attestation>
Track C commercial: ASSESSED | NOT ASSESSED — <scope/date/evidence/gaps>
Business acceptance: <per accepted AC observations / unresolved requirements>
Historical baseline: <real prior record; failure/environment deltas disclosed>
Release status: <remaining obligations; routine PASS is not release signoff>
```

Use `templates/acceptance-run-report.md`; retain raw records and gaps. Update only authorized current assessment snapshots after actual verification. Never restamp history or automatically sync/commit/publish.
