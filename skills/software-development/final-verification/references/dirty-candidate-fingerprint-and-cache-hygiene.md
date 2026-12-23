# Dirty Candidate Fingerprints and Cache-Safe Closeout

Use this when final verification spans a dirty canonical tree, a maintained mirror, and derivative repositories.

## Freeze protocol

1. Declare one reproducible fingerprint algorithm before dispatching reviewers.
2. Record per repository:
   - `HEAD = git rev-parse HEAD`
   - `DIFF_SHA = SHA-256(git diff --binary)`
   - untracked-content digest and its exact algorithm
3. For untracked candidate files, use a deterministic stream: enumerate `git ls-files --others --exclude-standard -z`, sort paths bytewise, exclude only documented runtime-state roots (for example `.hermes`), then hash `path + NUL + SHA-256(file bytes)` for each regular file. Record the file count.
4. State exactly which paths are excluded and why. Do not silently substitute a different untracked digest algorithm in a review.
5. Reviewers must compute the same fingerprint before and after their work. A mismatch is `STALE`, not PASS or FAIL.

## Cache-safe mirror gates

Runtime outputs such as `__pycache__/`, `.pytest_cache/`, test logs, and archive state can be created during syntax/test checks. They are not maintained source content when the project intentionally ignores them.

- Run source/mirror equality after all validation, or use side-effect-free checks where possible.
- Exclude only documented runtime caches, VCS metadata, and generated release/state roots from mirror comparison.
- Add a regression proving cache-only differences are ignored.
- Add a paired regression proving a real source-file difference still fails equality.
- Never broaden an ignore list to make a maintained source, template, artifact, or document difference disappear.

## Importable validators

A command-line validator intended for both CLI use and regression tests should expose a pure `evaluate()`/`main()` boundary and place `sys.exit(...)` behind `if __name__ == "__main__":`. Import-time validation or exits prevent focused regression testing and can hide the actual comparator behavior.
