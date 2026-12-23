# Frozen Candidate Protocol — final-verification

Migrated from SKILL.md Verification Readiness (2026-07-28 slim-down).

### Source-Scope Authority

Do not infer that every nearby checkout, exported copy, `ai_tools` directory, archive, or historical Git repository is a maintained mirror or release surface. Before adding a derivative to candidate identity, closeout, synchronization, or independent-review requirements, obtain explicit user or release-authority confirmation that it is in scope.

- If the user declares one canonical source only, freeze, test, and independently review that source plus only explicitly named derivatives.
- Historical/reference copies are out of scope by default; do not synchronize, fingerprint, compare, or block completion on them.
- An explicit user scope decision overrides earlier synchronization, review briefs, or pack assumptions immediately; remove the out-of-scope surface from subsequent closeout and acceptance criteria rather than repeatedly trying to reconcile it.
- If scope changes after a candidate is frozen, record the new scope outside the candidate, refreeze the in-scope candidate, and re-run only the affected review.

### Frozen-Candidate Evidence Isolation

Write review reports, freeze records, logs and archive preparation only under the explicitly excluded state root (normally `.hermes/state`) or outside the candidate checkout. Canonical `.hermes/archive` is separately excluded workflow evidence; the entire `.hermes/` directory is NOT excluded. Ordinary candidate notes, fixtures and generated documents change identity even when untracked.

For a pack self-audit, prefer external scratch/global isolated evidence for expensive captures and review reports. The installed authorization and registered state may still live under the pack's `.hermes/state`; pass that exact state directory to the canonical fingerprint. External archives are records, not project watchdog authorization; watchdog receipts must be in canonical `.hermes/archive/<entry>`. Supply exact absolute paths; path-resolution failure is NO VERDICT, not a candidate defect.

Before dispatch, give every reviewer the exact freeze-record, candidate-root and state-root paths. Use the gate-enforcer canonical exclusions consistently; never invent pack-specific identity rules or exclude arbitrary source archives. A path typo is NO VERDICT and requires packet repair before redispatch.

### Frozen Review Discipline

After freezing, enter a **zero-write review window**. The parent and reviewers must not patch candidate code, tests, templates, documentation, or workflow rules until all required reviewers have returned or been cancelled. Put discoveries, reports, proposed fixes, and task-packet clarifications only in the external state root.

**Read-only command hygiene is part of the freeze.** Do not run commands that may create cache, bytecode, coverage, lock, report, or temporary files inside the candidate. In particular, `PYTHONDONTWRITEBYTECODE=1` does **not** make `python -m py_compile` read-only: `py_compile` explicitly writes `.pyc` output. For frozen source syntax checks, compile source in memory instead, e.g. `python3 -c 'import pathlib; [compile(p.read_text(), str(p), "exec") for p in [pathlib.Path("script.py")]]'`, or run bytecode-producing checks only on a copied candidate outside the frozen root. Before a verdict, inspect ignored as well as tracked/untracked candidate surfaces where relevant; ignored cache changes can be invisible to the declared identity algorithm but still violate a strict zero-write review contract. If a review command may have written to the candidate, issue `NO_VERDICT` unless the acceptance authority explicitly permits and excludes that surface; then refreeze and rerun as required.

Do not react to each reviewer observation by editing the candidate and immediately re-dispatching. A reviewer result is exactly one of: `PASS`, `FAIL`, `STALE`, or `NO VERDICT`. Batch confirmed defects after the review window; then repair once, run affected regressions, freeze once, and review once. If the candidate changes during review, classify the result `STALE`; do not add new process rules to the candidate before a replacement review.

Acceptance scope and clauses must be fixed before dispatch. If a task packet is ambiguous, path-invalid, or mechanically impossible, issue `NO VERDICT`, correct the packet outside the candidate, and retry the unchanged frozen identity. Do not silently reinterpret an explicit user requirement; if scope is unclear, request or record an explicit user decision before the freeze.

### Literal Acceptance Clauses

When the acceptance authority states a lexical requirement such as “the acceptance suite must not contain `<token>`”, treat it as a source-scope requirement, not merely a behavioral proxy. Run an exact scan over the stated scope and report every matching path. A passing semantic audit (for example, an empty missing-reference result) does **not** satisfy a separate zero-occurrence clause if the checker source, tests, or active report implementation still contains the token.

Do not silently reinterpret or “correct” a literal acceptance clause as an over-broad task packet. Classify it FAIL unless the acceptance authority explicitly narrows the scope (for example, to user-facing text only). Preserve candidate integrity during this scan: for pack self-audits write results only under the global isolated state root, recompute the frozen identity afterward, and exclude runtime caches only if the acceptance scope explicitly excludes them.

The parent agent MUST independently recompute the declared candidate identity after receiving a reviewer verdict and before reporting completion. A reviewer-reported stable before/after fingerprint is necessary evidence, but is not a substitute for this final parent-side check. If the parent calculation differs from the frozen value, classify the review as `STALE`, move accidentally in-scope evidence into the appropriate excluded state location, refreeze, and obtain a new review; never relabel the earlier PASS as applying to the changed candidate.

The freeze is one canonical whole-tree fingerprint plus the route scope. Do not add a second truth by enumerating per-file hashes; detect out-of-scope writes with `git status --porcelain` against the recorded baseline instead.

