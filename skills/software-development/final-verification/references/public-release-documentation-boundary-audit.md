# Public Release Documentation and Boundary Audit

Use this checklist for P0 acceptance of a source skill pack plus a derived or portable distribution.

## Audit both package surfaces

Treat the source pack and every distributable derivative as separate release artifacts. For each one, verify:

- `LICENSE`, `NOTICE`, and `THIRD_PARTY_NOTICES.md` are present and mutually consistent;
- third-party adaptations identify upstream, pinned revision, license, use, and retained attribution;
- `SECURITY.md` exists where required, names the supported release line, and describes actual network/data disclosure behavior;
- installation documentation identifies the canonical root entry, current inventory, routes, and gates;
- a general release checklist exists, not only product-specific mobile or platform templates;
- checksum/signature evidence and artifact identity are present for the actual candidate artifact.

Presence is not enough: unresolved placeholders such as an unmonitored security contact are public-release blockers.

## Check canonical docs and mirrors

Audit all maintained copies, including source trees, installed copies, portable packages, generated external guides, training documents, workflow overviews, and documentation emitted by generators. A corrected canonical file does not clear stale mirrors.

For bilingual or multilingual documentation, build a criterion-by-surface matrix rather than accepting aggregate coverage. For every required release behavior, record exact line-number evidence independently in each maintained language and in generated templates/help where applicable. A topic present only in a changelog or release checklist does not prove that each user-facing language guide covers it. An exact-search miss on a required topic is a documentation gap even when runtime tests cover the behavior.

At minimum, compare the language guides and generator output for semantic agreement on:

- compatibility and migration flags, including legacy adoption boundaries;
- backup/rollback consumption and history retention;
- clone/inheritance behavior;
- shell/runtime compatibility and special-path handling;
- strict uninstall validation and cancellation/exit propagation;
- validity and intended use of generated configuration/context files;
- installed/discoverable/executable versus enabled/enforced controls;
- candidate verification versus signed/tagged public-release boundaries.

Search prose as well as structured metric lines for:

- old gate counts or route chains that omit a newly added gate;
- stale skill/script/test counts;
- temporary `/tmp/...` validation paths represented as maintained harnesses;
- historical test totals represented as current rerunnable evidence;
- internal architecture/methodology scores described as current public commercial readiness.

When multiple score systems exist, require explicit labels. For example, engineering-method maturity, public commercial-product maturity, and multi-agent runtime maturity are separate claims and must not be collapsed into one score. Historical scores may remain only when clearly labeled historical and non-commercial.

## Documentation claim freshness

Treat statements such as “this candidate passed independent review/final verification” as candidate-bound evidence, not timeless prose. Immediately before accepting such a statement:

1. compare the current revision and working-tree fingerprint with the cited review artifact;
2. compare modification times or diffs to detect documentation edits made after review/archive;
3. invalidate inherited PASS claims when any reviewed surface changed, even if the edit appears documentation-only;
4. require fresh review of the changed candidate or qualify/remove the claim.

A matching HEAD is insufficient when the candidate includes uncommitted changes. Runtime suites passing after the edit also do not refresh an independent-review claim by themselves.

## Run checks with truthful semantics

Run the real reference, template, documentation-sync, package-audit, portable-count, and maintained harness commands. Record command, exit code, and scope.

Before inventing a `--check` option, inspect the command's documented interface. If its default mode is already read-only verification, run the default command. A CLI usage error is not evidence of drift or correctness.

A sync tool that reports its configured target documents clean proves only those targets. Supplement it with repository-wide prose searches and direct inspection of derivative packages.

## Multi-agent claim boundary

A repository-contained deterministic control-plane harness may prove only the behaviors it executes. Its verdict must retain explicit limitations such as “no agent spawning.” Do not treat historical traces, deleted generated scripts, `/tmp` paths, or copied “50 tests” prose as current runtime evidence.

## Verdict

Return one overall `PASS` or `FAIL`, then list remaining public-release blockers separately. Missing or placeholder security contact, absent artifact checksum/signature evidence, stale public commercial claims, contradictory gate/install docs, or nonexistent harness claims are blockers even when structural and test suites pass.
