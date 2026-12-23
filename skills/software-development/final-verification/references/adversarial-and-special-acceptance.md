# Adversarial & Special Acceptance — final-verification

Migrated from SKILL.md Output section (2026-07-28).

### Enforcement-Tool Adversarial Verification

For a gate enforcer, watchdog, installer, generated shell wrapper, or other script that claims to **block bypass**, happy-path tests are insufficient. Before PASS, run the isolated negative runtime matrix in `references/enforcement-gate-negative-matrix.md` and retain its decisive command/exit/status evidence:

- **Malformed evidence:** corrupt each required JSON/YAML artifact (tasks, reviews, verification, manifests). The tool must return non-zero and identify invalid evidence; parser fallbacks such as `None`, ignored files, or zero-item counts must never count as completion.
- **Evidence schema and cardinality:** a bare `{\"verdict\": \"PASS\"}` must not satisfy review requirements when named reviewers or evidence classes are required. Verify each required reviewer independently has all required classes (for example grep/line mapping, compile, logic, runtime), and reject empty review sets.
- **History-to-evidence binding:** for a watchdog, make a code commit with a workflow-looking subject and create artifacts only after the commit, uncommitted. Both must report bypass. Classify commits from changed paths/tree state and bind evidence to the reviewed commit/revision, never from subject prefixes or the current worktree alone.
- **Shell/data boundary:** execute generated wrappers from paths containing spaces, quotes, dollar signs, command substitutions, backticks, semicolons, and Unicode. Treat interpolated paths as data and use a shell-safe literal encoder; double quotes alone do not neutralize command substitution in generated Bash.
- **External integrations:** distinguish deterministic PASS from unavailable network/service dependencies. Emit explicit `SKIP`/unavailable status and reason, do not include it in pass totals, and decide separately whether the release gate permits that skip.

Capture command, exit status, decisive output, and candidate fingerprint. If the tracked or untracked candidate surface changes during review, declare all earlier results stale, refreeze, and rerun the relevant review matrix.
For project/profile generators claiming automatic workflow compliance, follow `references/workflow-enforcement-maturity-audit.md`. Classify every control independently as installed → discoverable → executable → enabled → enforced, inspect actual target policy/memory/hooks/scheduler state, and negative-test bypass. If the user asks whether complete automatic compliance is guaranteed, missing or inactive enforcement layers require an explicit NO/FAIL even when compatibility and workflow capability pass and the limitation is correctly documented.
For public-release documentation, legal, security, and commercial-boundary audits across a source pack and derivative distributions, follow `references/public-release-documentation-boundary-audit.md`. It requires checking every package and explicitly declared maintained distribution, supplementing sync scripts with prose sweeps, preserving deterministic-harness scope limits, and separating historical/internal scores from current public commercial claims.

For a dirty local candidate, use `references/local-multi-surface-finalization.md` and `references/dirty-candidate-fingerprint-and-cache-hygiene.md` only when the candidate explicitly includes maintained derivatives. When the canonical pack is the sole declared source, freeze and validate only that canonical candidate and its explicitly in-scope derivatives; historical copies are out of scope.
When an acceptance criterion requires rehearsal evidence, screenshot evidence, rollback-note evidence, runbook-execution evidence, operational confirmation, or another non-code evidence type that is still missing, keep the verdict at `NOT YET COMPLETE`, use the narrowest truthful blocker label such as `evidence_type_missing` or `non_code_evidence_missing`, and point `next` to the narrowest evidence-repair action.

