# Evidence-Bound Documentation Claims

Use this checklist when documentation describes compatibility, safety, testing, or release status.

## 1. Map every behavioral claim to executable evidence

For each claim, record the exact test or probe that exercises it. Do not infer broad coverage from a nearby test.

Examples:

- “special-character paths” is not enough to claim Unicode unless the fixture contains Unicode.
- Shell syntax success does not prove a generated launcher executes under the target shell version.
- Update-path manifest validation does not prove the uninstaller validates the same invariants.
- A CLI exit code does not prove a destructive operation completed; verify resulting state before cleanup.

Recommended matrix:

| Claim | Exact fixture | Runtime assertion | Document surfaces |
|---|---|---|---|
| Path compatibility | spaces, double quote, apostrophe, `$`, Unicode | generated launcher/uninstaller execute | README EN/ZH, changelog, checklist |
| Legacy migration | no manifest + pre-existing managed file | default block; explicit force succeeds | README EN/ZH, migration notes |
| Rollback history | at least 3 finalized points | failed update preserves all; explicit rollback consumes one | README EN/ZH, checklist |
| Safe uninstall | wrong-kind/empty/partial manifest; inner cancellation | profile, manifest, managed files remain | README EN/ZH, security policy |
| Workflow enforcement | negative commit/probe | distinguish installed/discoverable/executable from enabled/enforced | README EN/ZH, generated README |

## 2. Treat documentation edits as candidate changes

A review, archive, or verification verdict applies only to the exact candidate it inspected. Any later tracked edit—including documentation-only edits or generated-template prose—creates a new candidate.

After documentation changes:

1. Recompute or otherwise identify the candidate revision/diff.
2. Re-run syntax/build and all behavior suites affected by embedded templates.
3. Re-run stale-claim and cross-language consistency scans.
4. Obtain fresh independent review against the new candidate.
5. Never copy an older PASS/COMPLETE statement into current docs as though it remains fresh.

Prefer durable wording in product docs:

- Good: “Any subsequent working-tree edit requires fresh verification.”
- Bad: “The current candidate has passed final verification” when the document containing that sentence was edited after verification.

## 3. Synchronize every maintained surface

Sweep all relevant surfaces, not only the primary README:

- README.md and localized README files
- CHANGELOG.md
- SECURITY.md
- RELEASE_CHECKLIST.md
- generated project README/help templates embedded in scripts
- external mirrors/installers
- release records and archive descriptions

Generated templates must carry the same safety and candidate-freshness rules as top-level docs.

## 4. Separate capability from enforcement and release maturity

Use precise maturity terms:

- installed: files are present
- discoverable: the runtime can list/find them
- executable: commands/scripts run
- enabled: integration is activated
- enforced: bypass is blocked or detected by runtime controls

Likewise, a verified dirty working tree is not a release commit, tag, signed artifact, protected CI result, SBOM/provenance record, or public support readiness proof.

## 5. Final document review gate

Independent review must include:

- grep/line mapping for each claimed behavior
- syntax/compile checks
- logic comparison across languages and embedded templates
- runtime execution of the exact fixtures named in the docs
- stale-version and stale-verdict scan
- verification that no old review fingerprint is being inherited by a changed candidate
