#!/usr/bin/env python3
"""Exact-preimage, AST-checked installation. Never merge unknown local edits."""
import ast
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


def digest(data):
    return hashlib.sha256(data).hexdigest()


def schema2(data, expected):
    tree = ast.parse(data.decode("utf-8"))
    compile(tree, "model_tools.py", "exec")
    found = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in expected:
            if node.name in found:
                raise ValueError("duplicate schema2 function")
            found[node.name] = digest(ast.dump(node, include_attributes=False).encode())
    if found != expected:
        raise ValueError("schema2 AST compatibility mismatch")


def clean_upstream_preimage(runtime, baseline):
    """Return the tracked model_tools.py bytes from a clean, advanced origin/main."""
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(runtime), *args], capture_output=True
        )

    root = git("rev-parse", "--show-toplevel")
    head = git("rev-parse", "--verify", "HEAD^{commit}")
    upstream = git("rev-parse", "--verify", "refs/remotes/origin/main^{commit}")
    ancestor = git("merge-base", "--is-ancestor", baseline, "HEAD")
    cached = git("diff", "--cached", "--quiet", "HEAD", "--", "model_tools.py")
    tracked = git("ls-files", "--error-unmatch", "--", "model_tools.py")
    if any(result.returncode for result in (root, head, upstream, ancestor, cached, tracked)):
        return None
    if Path(root.stdout.decode().strip()).resolve() != runtime:
        return None
    if head.stdout.strip() != upstream.stdout.strip():
        return None
    source = git("show", "HEAD:model_tools.py")
    if source.returncode:
        return None
    return source.stdout


def apply_patch_to_bytes(data, patch, scratch):
    """Apply one integrity-checked patch to isolated bytes and return its postimage."""
    with tempfile.TemporaryDirectory(prefix="l15-probe-", dir=scratch) as tmp:
        candidate = Path(tmp) / "model_tools.py"
        candidate.write_bytes(data)
        for args in (("--check",), ()):
            result = subprocess.run(
                ["git", "apply", *args, str(patch)],
                cwd=tmp, capture_output=True, text=True,
            )
            if result.returncode:
                raise ValueError(patch.name + " dry-run/apply failed: " + result.stderr.strip())
        return candidate.read_bytes()


def main():
    patches = Path(__file__).resolve().parent
    if sys.version_info[:2] != (3, 11):
        raise ValueError("Python 3.11 required for version-pinned AST compatibility fingerprints")
    manifest = json.loads((patches / "l15-patch-manifest.json").read_text())
    runtime = Path(sys.argv[1]).resolve(strict=True)
    target = runtime / "model_tools.py"
    if target.is_symlink() or not target.is_file():
        raise ValueError("model_tools.py must be a regular non-symlink file")
    original = target.read_bytes()
    state = next((name for name, value in manifest["states"].items() if digest(original) == value), None)
    for name, expected in manifest["patches"].items():
        if digest((patches / name).read_bytes()) != expected:
            raise ValueError("patch integrity mismatch: " + name)
    scratch = Path(os.environ.get("L15_PATCH_SCRATCH", str(Path.home() / ".hermes/cache/scratch"))).resolve(strict=True)
    if state is None:
        upstream = clean_upstream_preimage(runtime, manifest["current_baseline_commit"])
        if upstream is not None:
            current_patch = patches / "hermes-l15-current-guard.patch"
            if original == upstream:
                state = "upstream_clean"
            else:
                try:
                    reconstructed = apply_patch_to_bytes(upstream, current_patch, scratch)
                except ValueError:
                    reconstructed = None
                if reconstructed == original:
                    schema2(original, manifest["schema2_functions"])
                    print("Already applied: clean upstream HEAD + exact patch reconstruction + AST verified; no writes.")
                    return
        if state is None:
            raise ValueError("unknown model_tools.py preimage/custom edits; refusing to skip, merge or overwrite")
    if state == "current":
        schema2(original, manifest["schema2_functions"])
        print("Already applied: exact current bytes + AST verified; no writes.")
        return

    if state == "clean":
        chain = ["hermes-l15-guard.patch", "hermes-l15-live-upgrade.patch"]
    elif state == "old":
        chain = ["hermes-l15-schema2-upgrade.patch", "hermes-l15-live-upgrade.patch"]
    elif state == "previous_current":
        chain = ["hermes-l15-live-upgrade.patch"]
    elif state == "current_clean":
        chain = ["hermes-l15-current-guard.patch"]
    elif state == "upstream_clean":
        chain = ["hermes-l15-current-guard.patch"]
    else:
        raise ValueError("unsupported model_tools.py state: " + state)

    with tempfile.TemporaryDirectory(prefix="l15-checked-", dir=scratch) as tmp:
        candidate = Path(tmp) / "model_tools.py"
        candidate.write_bytes(original)
        for name in chain:
            selected = patches / name
            for args in (("--check",), ()):
                result = subprocess.run(["git", "apply", *args, str(selected)], cwd=tmp, capture_output=True, text=True)
                if result.returncode:
                    raise ValueError(name + " dry-run/apply failed: " + result.stderr.strip())
            expected_state = None if state == "upstream_clean" else (
                "previous_current" if name in {
                    "hermes-l15-guard.patch", "hermes-l15-schema2-upgrade.patch"
                } else "current"
            )
            if expected_state is not None and digest(candidate.read_bytes()) != manifest["states"][expected_state]:
                raise ValueError(name + " output differs from approved " + expected_state + " state")
        updated = candidate.read_bytes()
        schema2(updated, manifest["schema2_functions"])
        # Same-filesystem atomic publication only after checking the complete candidate.
        # git apply touched only the patch hunks; no regeneration or broad merge occurs.
        fd, staged_name = tempfile.mkstemp(prefix=".l15-", dir=runtime)
        staged = Path(staged_name)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(updated)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(staged, stat.S_IMODE(target.stat().st_mode))
            if target.is_symlink() or target.read_bytes() != original:
                raise ValueError("model_tools.py changed during validation; refusing publication")
            os.replace(staged, target)
        finally:
            staged.unlink(missing_ok=True)
    if target.read_bytes() != updated:
        raise ValueError("published postimage verification failed")
    print("Applied state=" + state + " via " + " -> ".join(chain) + "; exact postimage + AST verified.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, SyntaxError, KeyError, IndexError) as exc:
        print("ERROR: " + str(exc), file=sys.stderr)
        raise SystemExit(1)
