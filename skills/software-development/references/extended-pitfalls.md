# Extended Pitfalls Reference

> Shared reference for skills that exceed 7 pitfalls in their main SKILL.md.
> Each skill keeps its first 7 highest-priority pitfalls inline; the remainder
> live here for on-demand loading.

---

## dual-review (pitfalls 8-12)

### 8. Entering dual-review before independent review on lean/full routes

The route contract requires `delegate_task` independent review (1 subagent for lean, 2 for full) BEFORE dual-review. If independent review has not been performed or returned FAIL, do not enter this gate — route back to `claw-inspired-operator`. Self-review by the same agent shares blind spots and is not a substitute.

### 9. Treating reviewer timeout as a verdict or pausing all work

Timeout means `NO VERDICT`, not PASS or FAIL. Continue parent-side deterministic checks, verify partial findings independently, then re-dispatch a narrower bounded review with absolute paths and explicit (a) grep, (b) compile, (c) logic, and (d) runtime requirements. For release sign-off, the replacement review must target the final committed/tagged revision; pre-tag review becomes stale after edits.

### 10. Running independent suites in parallel against a mutable worktree without a revision fence

Parallel tests are valid only when all read the same immutable candidate. Fingerprint before dispatch and after collection. A green suite from candidate A plus a failing suite from candidate B is not a coherent review; report the mutation, invalidate A's evidence, and rerun the complete mandated set on B.

### 11. Reporting a transient failure as the final defect without checking the final candidate

When the worktree changes mid-review, rerun the exact reproducer and inspect the final source before assigning severity. Report only defects present in the final fingerprint; describe earlier failures as stale evidence rather than current findings.

### 12. Skipping the Design Fidelity Check on full-route implementations

The task plan or AC list is written by the implementer — it may omit design requirements by mistake. Always cross-reference the approved design document directly, enumerate every deliverable, and verify existence in the codebase. A clean AC review does not guarantee a complete implementation.

---

## software-migration-auditing (pitfalls 8-11)

### 8. Auditing update but not uninstall

Generated removal scripts are a separate destructive migration surface. Repeat wrong-kind, empty/partial manifest, modified-file, ownership, inner-cancellation, and unrelated-file preservation probes against uninstall.

### 9. Trusting a destructive subcommand's zero exit

Some interactive CLIs return zero after cancellation. Read back authoritative state before local cleanup; if deletion did not occur, fail and preserve all local artifacts.

### 10. Using broad force as an invisible migration policy

When old managed trees lack manifests, distinguish safe adoption, known canonical replacement, and genuine local edits where possible; otherwise block with a precise explanation and preserve profile-only/custom content.

### 11. Discarding failed fixtures too early

Preserve them until hashes, marker counts, recovery trees, generated parsers, and config metadata have been inspected.

---

## ai-product-release (pitfalls 6-9)

### 6. Treating prompt changes as harmless text edits

Prompt changes can alter product behavior, safety posture, tool calls, and compliance exposure. Route them as AI behavior changes.

### 7. No rollback for model/provider changes

Provider outages, latency spikes, or quality regressions need a concrete fallback and rollback path before production rollout.

### 8. Observability only tracks system errors

AI releases can fail semantically while HTTP stays 200. Track schema, refusal, quality, tool-call, cost, and feedback signals.

### 9. Logging sensitive prompts as evidence

Evidence must be auditable without leaking private data, secrets, or customer content.
