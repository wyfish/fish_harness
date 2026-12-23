# Independent Review Timeout and Exact-Tag Verification

Use this when release reviewers repeatedly time out or the live checkout changes after a candidate tag was cut.

## Timeout semantics

- A timeout is `NO VERDICT`; it is neither PASS nor FAIL and satisfies no review gate.
- Preserve useful partial findings only as leads. Parent-verify each finding before fixing anything.
- Do not repeatedly dispatch the same monolithic review. Split deterministic execution from reasoning-heavy inspection.
- Give reviewers absolute paths, an exact commit/tag basis, a no-network constraint when appropriate, and a bounded command list.
- After two consecutive exhausted review batches in one phase, stop blind retries. Diagnose scope/runtime cost, narrow the packet, or request human sign-off.
- Default each packet to one acceptance slice, at most 6 material criteria, at most 15 changed files in one component, one narrow compile command, one focused runtime probe, and a 240-second execution budget.
- After a timeout, retry once only after narrowing scope or supplying parent-produced expensive-suite evidence. If it times out again, split into a smaller packet or escalate truthfully; never retry the same monolithic request with only a longer deadline.

## Split review packet

1. Parent or a mechanical runner executes expensive suites and stores concise outputs.
2. Acceptance reviewer checks criterion-to-line mapping plus selected runtime probes.
3. Quality reviewer inspects logic, containment, false-green risks, and release integrity without rerunning unrelated large suites.
4. Final reviewer targets the exact committed/tagged revision, not a mutable checkout.

All reviewers still need the four evidence classes:

- (a) grep/source line mapping;
- (b) compile or syntax verification;
- (c) logic and boundary analysis;
- (d) actual runtime behavior.

## Exact-tag verification

A dirty live checkout does not automatically invalidate an already-created tag. Report these as separate truths:

- `tagged_candidate`: verify in a detached worktree created from the tag;
- `live_checkout`: report clean/dirty and list post-tag drift;
- `maintained_mirror_tag`: verify from its own detached tag worktree;
- `archive`: extract and compare against the detached canonical tag tree.

Required checks:

1. The tag is annotated and resolves to the intended commit.
2. Detached tag worktrees are clean.
3. Canonical and mirror tag trees are content-equal, excluding only `.git`.
4. The archive checksum verifies.
5. Extracted archive content equals the canonical detached tag tree.
6. Review basis names the exact tag/commit.

Prefer `diff -qr --exclude=.git` or checksum manifests for content equality. `rsync -ani` reports timestamp-only differences; do not treat metadata-only output as content drift. If using rsync, use checksum mode and interpret itemized flags explicitly.

## Release verdict

- Exact tag green + live checkout dirty: candidate may remain technically valid, but the live tree is a newer unreviewed state.
- Exact tag green + independent review timeout: technical evidence may be green, but formal independent sign-off remains `NO VERDICT`.
- Post-tag edits intended for release: create a new commit/tag/archive/checksum and restart exact-revision review; never silently move a published tag.
