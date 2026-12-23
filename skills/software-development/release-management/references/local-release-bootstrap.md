# Local Release Bootstrap and Reproducible Artifact Pattern

Use this when a maintained directory has no Git metadata but must become an auditable local release source.

## Preconditions

- Confirm the directory is the intended release root.
- Create a backup before initializing history.
- Add generated caches, local state, credentials, and `dist/` to `.gitignore` before the baseline commit.
- Run the full verification suite before tagging.

## Sequence

1. Initialize the repository on the intended default branch.
2. Commit the verified source baseline.
3. Add or update release evidence and commit it too.
4. Create the annotated tag only after the final release-evidence commit.
5. Build the archive from the tag, not from the mutable working tree.
6. Generate and verify SHA-256 checksums.
7. Require both `git status --porcelain` and `git rev-list -n 1 <tag>` checks before reporting completion.

Example:

```bash
git init -b main
git add .
git commit -m "release: establish verified baseline"
# Add final evidence, changelog, or release record and commit again.
git tag -a vX.Y.Z-rc.1 -m "Release candidate vX.Y.Z-rc.1"
mkdir -p dist
git archive --format=tar.gz --prefix=product-vX.Y.Z-rc.1/ \
  -o dist/product-vX.Y.Z-rc.1.tar.gz vX.Y.Z-rc.1
shasum -a 256 dist/product-vX.Y.Z-rc.1.tar.gz > dist/SHA256SUMS
shasum -a 256 -c dist/SHA256SUMS
test -z "$(git status --porcelain)"
test "$(git rev-parse HEAD)" = "$(git rev-list -n 1 vX.Y.Z-rc.1)"
```

## Important boundary

A local repository, tag, archive, and checksum establish local artifact identity only. They do not prove remote backup, protected branches, external CI, signature provenance, public availability, support readiness, or customer validation.

## Pitfalls

- Tagging before the final evidence commit, then publishing an archive that omits the report.
- Generating an archive from `HEAD` while claiming it corresponds to a tag.
- Accidentally committing test caches, runtime state, secrets, or generated release archives.
- Repointing an already-published tag. Force-updating a tag is acceptable only before external publication and must be disclosed; otherwise cut a new tag.
- Calling an unsigned SHA-256 file a signature. A checksum proves integrity against that record, not publisher identity.
