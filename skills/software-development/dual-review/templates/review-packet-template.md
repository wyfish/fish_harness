# Review Packet Template

Use the shared base outcome fields from `workflow-shared-references/references/shared-outcome-schema.md` for verdict reporting.

One packet per reviewed scope. On lean the same packet carries the independent, acceptance and quality verdicts; on full it carries the independent evidence and the second reviewer audits it.

```text
Review packet — business judgement first

- objective: <what behaviour the user asked for>
- acceptance: <criteria | basis; ≤6 material criteria — split if more>
- accepted source: <original request/issue/confirmation and approved plan AC IDs; derived interpretation/assumptions separately>
- per_ac_verdict: <AC id → met|not_met|unknown + one-line evidence pointer>
- invariant counterexample: <one strongest affected state/permission/persistence/retry case; actual observation/command or applicable existing execution ref, or no-trigger reason>
- journey / UX: <overall AC/owner; terminal-state readback; starting state, recognized success and error recovery, or explicit gap>
- residual_risks: <1-3 concrete ways this could be wrong, or "none">
- blocking_findings: <count — must be 0 for PASS>
- nonblocking_followups: <count + one line each>
- required_output: <explicit per-role verdicts plus follow-ups>

Mechanism appendix (stamped by the gate — do not hand-copy hashes)

- review_boundary: <task | review_batch>
- task / reviewed_batch_id / included_microtasks: <ids | none>
- acceptance_criteria_count: <1-6; split if greater — machine-enforced>
- changed_files_count: <1-15; split if greater — machine-enforced>
- covered_files: <candidate-relative files, ≤15 — the reviewed scope>
- candidate_fingerprint / scope_fingerprint: <filled by `gate_enforcer.py --stamp-review <reviews/x.json>`>
- acceptance_slice_ref / reviewed_revision / review_remap_basis: <pointer | none>
- review_staleness: <fresh | stale | remap required>
- commands_run / command_budget / time_budget_seconds: <that budget; 240 seconds target>
- precomputed_evidence: <parent-run shared-suite artifacts/summaries | none>
- reviewer_mode / reviewer_id: <mode; stable identity, distinct from the implementer>
```

Business fields carry the verdict. On lean/full, the accepted plan's complete `acceptance_criteria` (`id`, `text`, `source_ref`) and independent approval/revision are the basis, not reviewer-declared IDs. Nonregistry reviews cover the full accepted set; registry boundaries cover their exact slices while the root retains the full set. Declared AC/file counts must equal the actual accepted/reviewed sets, not merely fit a budget. Read original sources for omissions/changed meaning and label assumptions.

`per_ac_verdict` must mark every material criterion: a PASS with
any `not_met` or `unknown` is refused, so a reviewer cannot wave a criterion through. `residual_risks`
is where the reviewer says what could still break and why it does not; write `none` explicitly rather
than leaving it out.

Supporting evidence is chosen by the change surface, not by a fixed checklist: `runtime` (an executed
probe) and `logic` (correctness reasoning) are always required for an independent review; `grep` is the
AC-to-code-line mapping; `compile` is required only when a reviewed file — or an undeclared changed file in the real
git diff — has a build step, so a docs-only change is never forced to invent a build row while a
source change declared as docs still has to compile.

Only blocking findings can fail the packet (acceptance criterion unsatisfied, high-risk-surface defect, data/security defect, out-of-scope behaviour change; blocking findings must name an AC or a specific security/data constraint and provide evidence proving the gap). Style, naming, duplication, coverage and wording observations go into `nonblocking_followups` and never restage the candidate.

On full, canonical `independent_distinct` preserves two independent reviewers distinct from each other and the implementer. Either may issue separate acceptance/quality verdicts and cover other approved boundaries; reuse actual identities and execution references, never invent role identities. Approval authority and final verifier remain separate from implementer and all reviewers.

Re-checking evidence is conclusion-level: reuse the reviewer's exit codes and figures, and re-run a command only when those diverge. Do not re-diff raw output bytes — elapsed times and temp paths legitimately differ.

Scope rules:

- `covered_files` + `scope_fingerprint` are the staleness unit. An edit inside them restages this packet; drift outside them does not, and the gate reports it as a warning.
- Every `covered_files` entry must be an existing regular file inside the candidate, and the declared scope may not be smaller than `changed_files_count`. A typo, a deleted file or an undersized scope is not "stable": the packet falls back to whole-tree binding and goes STALE.
- Known limit, stated rather than hidden: the scope is reviewer-declared. A deliberately small-but-real scope can survive real in-scope drift; that is self-reported evidence, at the same trust level as the review, and the gate surfaces the tolerated drift as a warning.
- `candidate_fingerprint` is still recorded, and final verification still binds the whole tree.
- A packet over 6 material criteria or 15 changed files is split before dispatch, not during review.
- Timeout is `NO VERDICT`; retry once only with a narrower packet or parent-produced expensive-suite evidence.

## Approved task/batch registry (optional; no new orchestration)

Register the complete original user-approved scope in `plan.json.review_boundaries` only after authority is established. A worker may write a proposal; a proposal cannot PASS the gate or authorize smaller scope. Never change `plan_revision`, supersede earlier packets, or omit prior batches to make only the last batch appear fully covered. Preserve historical FAIL evidence; absent explicit authorized replacement it remains blocking.

```json
{
  "schema_version": 1,
  "plan_revision": "r1",
  "covered_files": ["src/a.py", "src/b.py"],
  "material_ac_ids": ["AC1", "AC2"],
  "boundaries": [
    {"boundary_id": "task-a", "review_boundary": "task", "task_ids": ["a"],
     "covered_files": ["src/a.py"], "material_ac_ids": ["AC1"]},
    {"boundary_id": "batch-b", "review_boundary": "review_batch", "task_ids": ["b1", "b2"],
     "covered_files": ["src/b.py"], "material_ac_ids": ["AC2"]}
  ]
}
```

- **Approval is derived by default.** `plan.approved_by` must exist and differ from the implementer; that is the authority record. An explicit `approval_ref` (state-relative JSON with `status: APPROVED`, `approved_by`, exact `plan_revision` and `review_registry_sha256` = SHA256 of canonical registry JSON via `json.dumps(registry, sort_keys=True, separators=(",", ":"))`) is optional and required only when the registry carries `scope_assets`. Both forms are local integrity records, **not authenticated user/platform identity**. No self-signoff.
- `covered_files` lists **all** source/support files actually covered, not just primary inspection files; each boundary has 1–15 canonical candidate-relative files or typed `asset:<asset_id>` tokens. Root union must equal the approved scope. Shared support files may appear in multiple boundaries but do not increase unique root coverage. Each boundary has 1–6 `material_ac_ids`; they partition the complete approved material acceptance slices exactly once. Split a material acceptance basis only along genuinely approved coherent slices, never relabel to hide breadth.
- Optional `scope_assets` bind external source or deployment support without adding external directories to the candidate. Each asset has `asset_id`, `asset_type` (`external_source` or `deployment_support`), `origin_root`, canonical `relative_path`, `exists: true`, and lowercase 64-character `content_sha256`; coverage uses `asset:<asset_id>`. Registry `origin_roots` maps exact canonical origin IDs to explicit authorized absolute roots and must exactly equal approval `authorized_origin_roots`; the approval's registry digest binds every asset path/hash/existence. Unknown origins/tokens, duplicate/uncovered assets, absolute asset paths, traversal, symlinks, no hash or fake missing fail closed. Missing/current-byte drift is STALE.
- A `.git/hooks/pre-commit` an operator installs themselves (the pack ships none) is a typed `deployment_support` asset, never candidate-relative source. External/deployment assets are reread and hashed during aggregation. Typed support tokens count toward the same 15-file budget in **each** actual boundary; never substitute a root/support union budget. Historical execution evidence may be reused only after its exact output/current-scope hashes are verified and a new reviewer explicitly assumes responsibility.
- `task_ids` are exact `tasks/<id>.json` filename stems; `task` requires one id. Each current task must map to registry boundaries, and every registered task retains exact `review_boundary_ids`, current `plan_revision` and complete status. A superseded/old/missing registered task blocks rather than disappearing.
- Every role's review carries `boundary_id`, `review_boundary`, `task_ids`, `covered_files`, `material_ac_ids` and exact `plan_revision`. `review_registry_sha256` is optional and checked when present. Lists are complete, nonempty and duplicate-free; task/file/AC sets exactly equal the registered boundary. Unknown/missing boundaries, stale/remap status, stale candidate/plan, failed/superseded verdicts and bad execution refs fail closed.
- Root `check_gates` returns `review_boundaries` with each declared id and verdict; it consumes exact route cardinality independently for **every** boundary, then aggregates. `independent_distinct` permits the same real reviewers across boundaries while enforcing two distinct independent identities per boundary; `all_distinct` retains global reviewer uniqueness. Review artifact IDs remain globally unique. Acceptance refs are exactly its boundary's independent ids.
- Root `verification.json` additionally carries duplicate-free `review_boundary_ids` exactly covering all declared ids. Final verifier remains separate from implementer **and** all reviewers; the root actual Green replay is not replaced by batch PASS.
- No registry and no binding fields retains the single-boundary API, not an exemption from the full accepted plan AC/source/count checks. Registry root ACs cannot narrow the accepted plan. Bound review fields without a registry fail closed. No async services, automatic approval, or scope narrowing are introduced.

## Explicit immutable review replacement (registered mode only)

After explicit user/controller authority for repair and complete retest, append one JSON object per line to state `review-replacements.jsonl`; never rewrite a signed historical review, its status, or earlier ledger entries. No ledger means historical FAIL remains blocking. Each entry has exactly:

```json
{
  "schema_version": 1,
  "replacement_id": "retained-unique-id",
  "old_review_ref": "reviews/old.json",
  "old_review_sha256": "<SHA256 of original exact bytes>",
  "new_review_ref": "reviews/new.json",
  "new_review_sha256": "<SHA256 of new exact bytes>",
  "boundary_id": "task-a",
  "review_type": "independent",
  "candidate_fingerprint": "<actual current frozen candidate>",
  "plan_revision": "r1",
  "review_registry_sha256": "<current canonical registry SHA256>",
  "disposition": "INCONCLUSIVE",
  "reason": "Authorized complete boundary retest; original failure remains historical evidence",
  "authority_ref": "authority/replacement.json"
}
```

Authority JSON requires `status: APPROVED`, `action: replace_registered_review`, `replacement_sha256` of canonical entry JSON, substantive `user_authority`, and nonempty `approved_by` distinct from implementer and all recorded reviewers. These are **local authority/integrity records, not authenticated platform identity**; a worker cannot create its own controller authority. New actual reviewer identity must differ from old reviewer and implementer; regular role/boundary checks still apply. The new review must pass `_review_valid` before its `_execution_ref` checks and normal aggregation. Both artifacts must retain exact role, boundary, complete task/file/AC coverage and current plan binding; historical candidate may differ, new candidate must be current.

Only `RESOLVED_RETESTED` or `INCONCLUSIVE` dispositions are accepted with substantive reason: a current retest does **not** prove old failure never existed. Unknown/missing/unrelated refs, hash drift, duplicate entries/endpoints, chains/cycles, cross-boundary/role changes, stale new reviews, invalid refs, missing roles and unauthorized replacement fail closed. Replacement excludes only the exactly linked old artifact from current role selection, never a boundary or previous batch. Full still requires exactly two current independent plus one acceptance plus one quality per retained boundary; root actual Green is unchanged. In-scope source edits make old candidate reviews STALE: refreeze the scope and obtain fresh reviews, do not repurpose historical signatures.

## Machine-enforced JSON schema (gate_enforcer-consumed)

Reviews live as individual JSON objects at `.hermes/state/reviews/<id>.json`
(root must be a JSON object). `gate_enforcer.py` validates them fail-closed.
Lean persists three objects from one packet (distinct `review_id`, same `reviewer_id`);
full persists two independent, one acceptance and one quality with two distinct independent reviewer identities; acceptance/quality may reuse either identity under `independent_distinct`.

```json
{
  "review_id": "indep-1",
  "review_type": "independent",
  "status": "active",
  "verdict": "PASS",
  "reviewer_id": "reviewer-a",
  "plan_revision": "r1",
  "primary_scope": "<independent reviews only: distinct reviewed surface>",
  "candidate_fingerprint": "<exact gate_enforcer --fingerprint output>",
  "covered_files": ["src/a.py"],
  "scope_fingerprint": "<exact gate_enforcer --fingerprint --scope-files output>",
  "per_ac_verdict": {"AC1": {"status": "met", "evidence": "runtime probe output line 1: value 42 as specified"}},
  "residual_risks": ["Rate limiting still absent on the retry path; out of scope but the caller must not fan out"],
  "blocking_findings": 0,
  "nonblocking_findings": 2,
  "execution_refs": {
    "compile": "evidence/compile-run.json",
    "runtime": "evidence/runtime-run.json"
  },
  "evidence": {
    "grep": "...", "compile": "...", "logic": "...", "runtime": "..."
  },
  "acceptance_criteria_count": 1,
  "changed_files_count": 1
}
```

Field rules (violations reject the file and count as invalid):

- `verdict`: exactly `PASS` (FAIL verdicts are recorded evidence, never gate-valid)
- `blocking_findings`: integer ≥ 0 when present; a non-zero value rejects the PASS
- `status`: `active`; `superseded` files are skipped as archived in legacy mode and rejected in registered mode
- `review_type`: `independent` | `acceptance` | `quality`
- `reviewer_id` (or legacy `reviewer`): non-empty, normalized for comparison; must differ from `plan.implementer_id`
- `candidate_fingerprint`: non-empty; either equals final verification's whole-tree fingerprint, or `covered_files` + `scope_fingerprint` prove the reviewed scope is still byte-identical
- `covered_files` / `scope_fingerprint`: optional pair; never absolute paths and never `..`; absent means whole-tree binding only
- `evidence` (required object, one field set per role):
  - independent → `grep`, `logic`, `runtime`; `compile` only when the actual reviewed or undeclared changed surface needs a build (ordinary and replacement reviews share the adaptation)
  - acceptance → `acceptance_matrix`, `independent_evidence_refs`, `gap_checks`
  - quality → `automated_checks_ref`, `manual_findings`, `risk_findings`
- Every evidence value must be **substantive**: ≥12 characters, no `placeholder`/`todo`/`tbd` token, not a bare `<class> pass|ok|done`, not an explicit "not executed"/"fabricated" claim. Honest wording is never rejected for containing `synthetic`, `ok` or `n/a` inside a real description.
- `independent_evidence_refs`: a list of **review artifact ids** (the `review_id` values or filename stems of the independent reviews) — NOT file paths — with no duplicates, exactly covering the boundary's independent set (the route set for legacy unregistered single-boundary callers)
- `automated_checks_ref`: a **state-relative JSON path** (no `..`, not absolute) to a file carrying the same `candidate_fingerprint`, `exit_code: 0`, and substantive `output`. Keep such evidence files OUTSIDE `reviews/` (e.g. `.hermes/state/evidence/run.json`) or they fail review-schema validation
- Independent reviews: when declared, integer counts equal the complete applicable accepted AC set and actual covered-file set, respectively, with `acceptance_criteria_count` ≤ 6 and `changed_files_count` ≤ 15; missing/extra/duplicate AC IDs and unknown/not_met verdicts fail

Cardinality is exact **per approved boundary** — extra ACTIVE reviews of a required role fail the gate. Without a registry, the legacy route is one boundary:

| Route | independent | acceptance | quality | identity rule |
|---|---|---|---|---|
| lean | exactly 1 | exactly 1 | exactly 1 | `implementer_distinct` — one reviewer may hold all three |
| full | exactly 2 (distinct `primary_scope` and reviewer identities) | exactly 1 | exactly 1 | `independent_distinct` — acceptance/quality and other boundaries may reuse the independent reviewers |
| hotfix | 0 | exactly 1 | exactly 1 | `all_distinct` |
| ai_release | 0 | 0 (embedded) | 0 (embedded) | — |
| fast / exploratory | 0 | 0 | 0 | — |

Identity rules:
- `review_id` (or filename stem) unique among active reviews
- `reviewer_id` must differ from `plan.implementer_id`; `all_distinct` routes additionally require distinct reviewer identities per role
- Lean/full require a nonempty `plan.json.implementer_id`. Final `verifier_id` is mandatory and distinct. These are local identity records, not platform authentication.

Independent applicable compile/runtime execution refs resolve state-relative JSON (outside reviews/). Docs-only compile exemption does not exempt runtime or a source change mislabeled docs. Each contains `command` argv, integer `exit_code: 0`, current `candidate_fingerprint`, state-relative `output_ref` and `output_sha256` matching captured output bytes. Typed `evidence.<kind>.ref` is also supported. Missing refs or mismatched content fail closed; a local hash is not proof of platform identity. Parent replays one actual command before accepting the review.

`verification.json` additionally carries `verifier_id` (distinct from the implementer) and `verification_mode`: `parent-script` on lean (the gate re-executes the Green inputs) or `independent-subagent` on full/hotfix/ai_release.

Acceptance review required output:
- did the task or reviewed batch satisfy the scoped objective and acceptance criteria?
- any missing blocking behaviour?
- any out-of-scope change?

Quality review required output:
- is the implementation sound enough to keep?
- any blocking maintainability, edge-case, test, or risk concern?
- did in-scope edits, scope drift, or batch-boundary changes invalidate this review packet?
