# Green Contract Evaluation — final-verification

Migrated from SKILL.md Green Contract section (2026-07-28).

## Provenance and cache boundaries

JUnit XML alone provides supplementary counts, never runner provenance or sufficient historical execution identity. Structured runner evidence binds real argv, safe absolute candidate-contained cwd, current whole-candidate fingerprint/dependencies, machine test identities and captured output. Package/cross-check cwd may be a declared subproject; full workspace discovery stays at the candidate root. Escape, symlink and excluded state/archive/cache/build execution/source paths fail. Retained raw output is checked against its own digest. Actual replay is compared through native machine test identities, outcomes, source paths and counts, not an exact stdout match; legacy output_normalization metadata does not authorize different results.

L2 `package_scope` and L3 `workspace_evidence`/`cross_package_checks` are validated against the accepted `plan.verification_scope`: packages have unique `id`, full supported runner `command`, safe `cwd`, cwd-relative `test_root`; workspace has full root-discovery `command`/`cwd`; cross checks have unique `id`, accepted `ac_ids`, supported `command` and optional safe `cwd`. L2 requires complete approved package scope only; `workspace` and `cross_package_checks` plan fields are mandatory only at L3+. The accepted plan has a revision and nonempty approver distinct from implementer; explicit approval_state must be approved. Full pytest means directory discovery without selectors; full unittest means `discover` with default `test*.py` and matching start directory. Each actual report matches required command/cwd and covers independently collected passing IDs. A differently configured cross command needs its own report; repeated subsets or two report files do not manufacture whole-workspace evidence.

Regression reads a distinct retained historical record completed before every current/workspace run, with execution ID/timestamps, candidate/dependency identity, native argv/cwd, machine IDs/outcomes and output reference/digest. Reject same path, same execution ID and copied current records. Genuine legacy retained command/execution companions can supply identity without rewriting history. Historical dependencies may differ; retain every required historical test/business identity, including failed counterexamples, and require all current results to pass. Deleting a historical failure cannot earn Green. Disclose the original failures without rewriting or re-signing history as current.

Schema-2 workspace cache keys bind evidence content, current candidate, command, workspace and execution environment, but all on-disk caches are advisory hints only and never authorize skipping replay. Every workspace report is reread and actually replayed on every invocation, including when matching schema-2 keys exist. Deleted/tampered reports and changed source/untracked files or execution environment fail current validation; legacy path-only/HEAD caches cannot grant acceptance. Only already-executed results within the same invocation may be reused. Local output hashes are integrity checks, not platform attestation; this boundary introduces no new secret, signing key or identity authentication.

## Recovery evidence and current blocked lineage

**Canonical environment.** The current pack runner isolates temp under runtime-allowed `TMPDIR` (default `$HOME/.hermes/cache/scratch`), sets PYTHONDONTWRITEBYTECODE=1, and keeps pytest basetemp/cache outside candidate/evidence. In this runtime use `/Users/yuwang/.hermes/cache/scratch`, not OS `/tmp`. Preserve exact commands, environment and raw output; reproduce suspected harness causes in that allowed isolation before adjudicating. Neither temp-root changes nor elapsed normalization turn an actual business/security/data failure into PASS. Historical environment differences remain disclosed, not rewritten.

Recovery requires current lane_id/candidate_fingerprint and resolved execution refs, not a recovered label or exit-zero assertion. Recovery-specific refs retain their current stricter root-cwd contract (unlike package runner refs above). Every current recovery ref explicitly binds matching lane_id, candidate_fingerprint, nonempty argv (`command`), absolute cwd equal to actual candidate root, integer exit_code=0 and substantive captured output, or state-relative output_ref plus raw-byte SHA256. Optional candidate_root/state_dir must match the actual context. Preflight all refs before execution, then actually replay each command and compare stdout+stderr (outer whitespace stripped); runner-elapsed-v1 removes only supported runner elapsed-summary variation. Check candidate identity before and after replay. On-disk caches never suppress recovery replay. Local replay is neither platform identity authentication nor a sandbox.

Lane reconciliation must cite the immediately previous lane.blocked event for that lane via blocked_ref. Historical blocked refs do not authorize reconciliation; a rejected write must not advance sequence. Legacy recovered prose/history remains readable, not acceptance authority.

Recovery ledger `lane_id` and `scenario` must be nonempty strings before latest-entry key construction; malformed values raise ValueError and Green reports structured FAIL. Recovery ledger files, each JSON execution-evidence file, each raw-byte `output_ref` artifact, and each inline output (UTF-8 bytes) have a 4 MiB acceptance/rejection threshold: exactly 4 MiB is permitted by the size check, anything larger fails preflight before any command executes. File reads combine same-descriptor size checks with a 4 MiB + 1 limited read and a post-read size check, so a pre-read stat alone cannot allow a growing file to be read without bounds. Replay retains its finite timeout, process-group cleanup and combined stdout/stderr 4 MiB rejection checks. This threshold is not a hard disk quota: polling can observe replay output only after it has exceeded the threshold, and temporary output may briefly grow beyond it before rejection/cleanup.

## Validator behavior notes

Final gate closure reads `verification.json.green_contract_inputs` and actually calls Green with the canonical route minimum, candidate root, state directory and lane_id; stored COMPLETE/SATISFIED is not acceptance. `test_output_path` is required; test/workspace/baseline/recovery/XML refs are state-relative, existing files without traversal, with applicable L3/L4 requirements retained. Unknown inputs, conflicting required/fast_lane/root/state/lane overrides, missing evidence or explicit UNSATISFIED evidence fail closed. The result must satisfy required/observed level and the current candidate fingerprint, unchanged after replay.

`HERMES_FINAL_GREEN_REPLAY_ACTIVE` carries a JSON object with exact canonical absolute `candidate_root` and `state_dir` values during actual final replay. Both `check_gates` and final-replay entry reject the same candidate with the same or overlapping verification state tree. Independent candidate/state fixtures remain usable, including default candidate root = CWD with a disjoint state directory. Nested independent replay restores the previous marker in `finally`. Legacy `1`, malformed/duplicate/unknown keys, missing keys, relative or noncanonical paths fail closed. Green imports the fingerprint helper without recursively checking gates. Application code can modify the environment: this marker prevents cooperative recursive self-acceptance, not arbitrary command isolation, platform identity assurance, a sandbox or release sign-off. 最终门禁使用真实输入重放；同候选及重叠验收状态递归被拒，独立夹具可运行，本地环境标记不提供沙箱或身份认证。

Identical runner command/cwd/candidate/dependency/environment inputs execute once per validator invocation; each retained report still gets independent byte/digest/machine-ID/count validation. Collection imports modules but never runs test bodies. Independent evaluate/final/archive invocations each replay afresh; disk caches and old verdicts cannot suppress them. The observed-level calculation consumes invocation-local results. L0-L3 do not fetch the base branch solely to discover whether L4 was achieved; base freshness, recovery context, and flake blocking are evaluated as merge-ready requirements only when L4 is required.

**Runner execution protocol:** provenance is granted only by validator-owned adapters for exact `python [-B|-u] -m pytest ...`, `python [-B|-u] -m unittest ...`, or pytest console entry points with a resolvable Python shebang. The adapter invokes pytest's plugin/report API or unittest's TestResult API and reads a fresh machine report from an external temporary directory. It requires nonzero executed/passing tests, no failures, and collected test-source files inside the fingerprinted candidate, outside excluded state/archive/cache/build directories. Candidate identity is checked before and after replay; native machine identities/results/sources/counts must match the retained machine report, whose own raw artifact digest is still validated. L2 no longer depends on summary keywords or output length. L3 workspace reports use the same adapter with invocation-local replay reuse; accepted full collection, regression and cross-package requirements remain mandatory.

Custom commands, including inline `python -c` even when they genuinely invoke unittest, are executed as recorded commands but cannot upgrade test provenance. Existing inline fixtures must migrate to candidate test files and a supported entry point, not receive a regex or argv-substring exception. `--locale` remains API-compatible but prose signatures do not authorize acceptance. `replay=False` cannot authorize provenance. JUnit XML remains supplementary counts/baseline only.

**Trust limit:** this validates reproducible local execution, candidate/source binding and accepted-command/collected-ID scope completeness, not whether the accepted requirements/tests adequately capture the original business intent. Reviewers still compare original sources and probe affected invariants. Static coverage is not executed behavior, and local smoke is not commercial/deployed delivery. A same-user malicious interpreter, runner, plugin, or test can forge local APIs/results; this is not platform attestation, authenticated identity, arbitrary-code isolation or release sign-off.

### Contract Evaluation

```text
green_contract:
  required_level: <L0-L4>
  observed_level: <highest evidence level actually collected>
  requirements:
    test_provenance: PASS | FAIL
    package_scope: PASS | FAIL | N/A
    workspace_evidence: PASS | FAIL | N/A
    cross_package_checks: PASS | FAIL | N/A
    regression_check: PASS | FAIL | N/A
    base_freshness: PASS | FAIL | N/A
    recovery_context: PASS | FAIL | N/A
    flakes_blocked: PASS | FAIL | N/A
  verdict: SATISFIED | UNSATISFIED
```

The result also binds `verification_scope_plan_sha256` to the accepted plan bytes; it is not a new scope registry. If UNSATISFIED, completion verdict stays `NOT YET COMPLETE` and `next` points to the narrowest action that would elevate the observed level.

### Collection lessons

Terminal wrappers may trim leading spaces on the first output line. Collect changed paths with `git diff --name-only` plus `git ls-files --others --exclude-standard`, or JSON-wrap raw native status before transport. Never use fixed-offset slicing to repair a source token; preserve malformed supplied identifiers and rebuild generated metadata from actual native Git names without rewriting historical reports.
