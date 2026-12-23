---
name: software-migration-auditing
description: "Audit installers, upgraders, migration scripts for rollback."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [migration, upgrade, compatibility, audit, rollback, installers]
    related_skills: [software-development, project-bootstrap, test-driven-development, dual-review, final-verification]
---

# Software Migration Auditing

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Role

Class-level workflow for auditing software upgrade and migration compatibility without changing the audited repository. It combines static control-flow analysis with real execution in an isolated environment and reports only reproducible findings.

Detailed fixture design and evidence conventions: `references/isolated-legacy-fixtures.md`.
For the consolidated installer/project-generator rollback, manifest, generated-shell, and workflow-enforcement probe matrix, use `references/project-generator-adversarial-probes.md`.
For uninstall manifest symmetry, inner-cancellation propagation, Bash 3.2 launcher behavior, clone precedence, and async-review freshness, use `references/destructive-uninstall-and-launcher-probes.md`.

## Enter When

- auditing an installer, updater, bootstrapper, profile creator, or migration script
- checking whether old projects can be adopted or upgraded safely
- evaluating managed-file manifests, ownership metadata, transactional recovery, or rollback
- the user requests commands, real output, source line numbers, and severity

## Workflow

1. **Establish read-only scope**
   - Check repository state before testing.
   - Put harnesses and fixtures outside the repository.
   - Never run tests against the user's real HOME or production profile store.

2. **Map static state transitions**
   - Identify discovery, adoption, mutation, verification, backup, restore, and cleanup boundaries.
   - Trace behavior for both missing and present manifests.
   - Compare what backup excludes with what restore deletes and reconstructs.
   - Note every path where successful execution can overwrite pre-existing content.

3. **Build genuine legacy fixtures**
   - Hand-create representative old layouts; do not only create with the current version and rerun.
   - Include sparse historical metadata, absent manifests, old managed trees, local edits, custom adjacent files, ownership collisions, and existing rollback history.

4. **Run with an isolated real environment**
   - Use a temporary, canonicalized HOME.
   - Prefer the real installed CLI behind a HOME-setting wrapper rather than a behaviorally incomplete mock.
   - Copy only required dependencies/fixtures into isolated HOME.
   - Inject failures at meaningful transaction boundaries when supported.

5. **Prove invariants with before/after evidence**
   - Capture exit code, decisive output, marker/hash/count changes, and retained custom files.
   - Test failed fresh creation, failed update, successful migration, forced migration, and explicit rollback separately.
   - Seed at least two finalized recovery points before failure/rollback probes. Assert that a failed update preserves the full pre-existing count and that explicit rollback consumes at most the selected point while retaining older history.
   - Hash active project/profile state separately from recovery history; excluding backups from an active-state hash must never excuse losing the backup tree.
   - For generated launchers, treat paths and identifiers as data: exercise spaces, quotes, apostrophes, dollar signs, Unicode, and shell metacharacters; parse generated assignments and actually execute help, default/no-option, optional-argument, and remove paths under the oldest supported shell.
   - For clone modes, make source-profile and global defaults intentionally different; assert the documented field precedence after all synchronization steps, not merely immediately after profile creation.
   - Validate file semantics, not extensions: parse generated YAML/JSON and reject Markdown guides copied into machine-readable filenames.
   - Retain the temporary root until evidence review is complete.

6. **Audit workflow-enforcement claims by maturity level**
   - Classify each claimed control as `installed → discoverable → executable → enabled → enforced`.
   - Negative-test project-local policy files, profile memory mandates, commit hooks (operator/third-party-installed — the pack ships none), watchdog scheduling/workdir/state-path alignment, independent-review artifacts, final-verification invocation, and archive precondition checks.
   - Treat methodology availability and hard enforcement as separate acceptance dimensions: compatibility may PASS while the answer to “fully automatic compliance?” is explicitly FAIL.
   - Do not convert a disclosed non-goal into a code defect, but never let disclosure turn absent enforcement into PASS.
   - Do not equate a copied skill pack, empty state directories, or prose ordering with runtime enforcement.
   - Verify interpreter compatibility using the runtime that generated projects will actually invoke, not only the agent environment.
   - Exercise generated model-listing/validation under the actual system PATH separately from a prepared Hermes test interpreter. Direct `python3` may lack PyYAML; dependency failure must remain an environment error, not an unknown-model verdict. Recommend explicit interpreter override and dependency preflight, never silent installation or unrelated site-packages injection.
   - Judge generator/pack compatibility by actual generated artifacts and synchronized content, not equality of independently versioned components.

7. **Report findings first**
   - For each defect: severity, concise title, exact source line ranges, root cause, reproduction command, actual output, and impact.
   - Distinguish confirmed defects from expected-safe behavior.
   - State that the repository was not modified and report any pre-existing dirty paths separately.

For an exact isolated `installed → discoverable → executable → enabled → enforced` probe and dirty-candidate freshness rules, see `references/workflow-maturity-and-fingerprint-probes.md`.

## Core Invariants

- Missing metadata must not silently authorize overwrite.
- Existing ownership must be compared with canonical paths consistently.
- Legacy managed content and user-modified content must not be conflated without an explicit, well-explained force path.
- Failed transactions restore exact prior active state and preserve every finalized recovery point that existed before the attempt.
- Explicit rollback has a declared consumption policy: it must not erase unrelated/older recovery points, and tests must assert recovery-point counts rather than only active-file hashes.
- Restore never destroys older recovery points merely because snapshots exclude the backup subtree.
- Generated scripts quote paths as data and remain syntactically and behaviorally valid for adversarial but legal names, including default/no-option execution on the oldest supported shell.
- Clone mode preserves the documented source/global precedence after provider, credential, and model synchronization; clean and clone semantics are tested separately.
- Machine-readable generated artifacts parse as their declared format.
- Update and uninstall apply the same manifest trust contract: schema, kind, complete required set, safe paths, and hashes all fail closed.
- Destructive cleanup is two-phase: verify the external object is truly gone after the inner CLI returns before deleting local files; cancellation or no-op success preserves all state and returns nonzero.
- A control counts as enforced only when a negative test proves the protected action is blocked; installation or documentation alone is insufficient.
- Custom, unrelated content survives update, force-update, failure recovery, and rollback.
- Successful rollback leaves an auditable and predictable recovery state.

## Severity Guidance

- **Critical:** broad or externally exploitable destructive migration with no practical recovery.
- **High:** silent user-data loss, corruption, wrong-project adoption, or destruction of rollback history.
- **Medium:** common legacy upgrade is blocked, requires unsafe broad force, or leaves misleading state without immediate data loss.
- **Low:** diagnostics, documentation, or edge-case compatibility issue with a safe workaround.

## Pitfalls

1. **Testing only current-version idempotence.** Current create-then-rerun does not test backward compatibility.
2. **Using non-canonical temporary paths on macOS.** `/tmp` and `/private/tmp` differences can produce false ownership failures; canonicalize the fixture root immediately.
3. **Mocking away the behavior under audit.** Thin wrappers around the real CLI are preferable when profiles/config semantics matter.
4. **Checking only project files.** Project-local state, profile state, manifests, secrets permissions, and backup history form one transaction boundary.
5. **Trusting a success message or an active-state hash.** Verify resulting content, recovery-point counts, and retained custom files independently. A hash that excludes backups cannot prove rollback-history preservation.
6. **Treating copied controls as enforcement.** A synced skill, enabled tool, state directory, or README sequence proves availability—not invocation or blocking. Require a bypass attempt and a blocked result.
7. **Reviewing before the final fix and reusing the verdict.** Any post-review migration or rollback edit invalidates earlier PASS evidence. Do not keep fixing while a final reviewer is running and then interpret its result as current. Stabilize the candidate, record a fingerprint or exact revision, and re-run independent grep/compile/logic/runtime review.

> **Pitfalls 8-11 (uninstall audit, zero-exit trust, broad force, fixture discard):**
> `../references/extended-pitfalls.md#software-migration-auditing` — load on demand.

## Do Not

- modify the audited repository or its real HOME/profile store
- claim compatibility or enforcement from static inspection alone
- treat installed, discoverable, executable, enabled, and enforced as interchangeable
- test only current-version reruns instead of hand-built legacy states
- call a script zero exit proof of a destructive external postcondition
- reuse a review verdict after the candidate fingerprint changes

## Output Contract

Default report order:

1. confirmed findings, sorted by severity
2. per-finding line numbers, command, decisive output, and impact
3. expected-safe behaviors verified
4. scope, isolation method, and repository modification status

Keep full logs available, but quote only the lines that prove each conclusion.
