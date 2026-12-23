# Metric and Version Consistency Pattern

Use this during full pack audits when root entry skills, mixed content versions, wrapper scripts, or external portable artifacts exist.

## Canonical counting rules

1. Count both nested `*/SKILL.md` files and a root `SKILL.md`; the root entry is a real skill.
2. Derive the public pack version from the root entry frontmatter, not the modal/majority sub-skill version. Unchanged skills may lawfully retain an older content version.
3. Define script metrics explicitly. For this pack, public “executable scripts” means functional Python tools; shell launchers/wrappers are reported separately and must not silently alter the public count.
4. Compare README inventory rows against actual frontmatter, not against a hardcoded version assumption.
5. Keep current-state claims separate from historical CHANGELOG/release examples; old values in explicitly historical prose are not drift.

## Checker completeness

- Reference/template checkers must include the root entry in full totals.
- Dependency parsers must support every accepted Canon Source phrase used by the pack (for example both `This skill depends on:` and compact `Depends on:`).
- A checker self-test failure caused by its own parser is a checker defect to repair, not a permanent expected false positive.

## Strict version validation

A version test must require the exact current version token. Never pass merely because output contains a generic product word such as “portable”. Recommended invariant:

```python
expected_version in combined_stdout_stderr
```

After tightening the assertion, align every active script’s `--version` output and rerun the complete suite. Report component totals explicitly, e.g. `135/135 script checks + 14/14 E2E = 149/149`.

## Verification sequence

1. Structural + hardening audit.
2. Deep gate/enforcement integrity audit.
3. Reference checker self-test, then full reference check.
4. Template check with root entry included.
5. External sync dry-run; expect zero proposed changes.
6. Portable tests and prose/manifest count checker.
7. Compile every Python file and run `bash -n` on every shell file.
8. Manually sweep active prose for stale gate/skill/script/reference counts; classify historical examples separately.
9. Re-run all checks after the final documentation edit.
