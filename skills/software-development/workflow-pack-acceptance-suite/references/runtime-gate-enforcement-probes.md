# Runtime Gate-Enforcement Probes

Use this reference when evaluating whether a workflow pack's claimed hard gates are actually fail-closed at runtime. Structural consistency checks and prose assertions do not prove enforcement.

## Required temporary-fixture probes

Run all probes in a disposable directory and assert both process exit status and machine-readable output.

### 1. Exact final-verification enum

For a lean/full fixture with otherwise-complete artifacts, set verification status to `NOT YET COMPLETE`.

Expected:
- non-zero exit;
- JSON `valid: false`;
- error explicitly identifies incomplete final verification.

Reject substring checks such as `"COMPLETE" in status`: they incorrectly accept `NOT YET COMPLETE`. Accept only explicit terminal values (normally `COMPLETE`; permit `COMPLETE-WITH-CONDITIONS` only under documented approval rules).

### 2. Non-empty, typed review coverage

Create a lean/full fixture with an empty review directory, then with generic `{ "verdict": "PASS" }` JSON.

Expected:
- both block unless route-required review artifacts are present;
- artifacts distinguish independent review, acceptance review, and quality review;
- independent-review provenance includes reviewer identity and all four evidence classes: grep line mapping, compile/syntax, logic analysis, and runtime behavior;
- final verification carries validator invocation/provenance rather than a hand-written PASS.

Directory existence or a generic PASS field is not review proof.

### 3. JSON-mode crash safety

Exercise the gate with a populated spec and review state, not only an empty state directory.

Expected:
- JSON mode never emits a traceback;
- unexpected internal failures produce valid structured JSON with `valid: false` and a diagnostic error;
- the test must cover path/author lookup branches as well as happy-path checks.

Avoid shell `%` interpolation around Git format placeholders (for example `%an`); prefer `subprocess.run([...])`. If formatting is unavoidable, escape `%` as `%%`.

### 4. Interpreter compatibility

Run the installed command through the interpreter selected by its shebang, not merely the development venv.

Expected:
- documented minimum Python version is enforced fail-fast; or
- syntax/type annotations remain compatible with the advertised Python floor.

A hook using `#!/usr/bin/env python3` must be tested against the system `python3` that users will invoke.

### 5. Activation and bypass proof

For every claimed commit gate and watchdog:
- the pack ships no git commit hook: verify no shipped installer or hook is claimed, and classify an installed hook as user- or third-party-installed;
- where a gate is claimed, run the documented explicit or CI invocation and require nonzero/blocking behavior on a negative fixture;
- verify watchdog has a real repository workdir and an active schedule;
- create an intentional bypass/commit-without-state fixture and confirm it reports the violation.

A script being installable or a cron job existing in error/completed state is not runtime enforcement.

## Report wording

Classify each control precisely:
- **native enforcement** — platform prevents bypass;
- **activated executable control** — installed and empirically blocks/detects;
- **available helper** — exists but is not enabled or not verified;
- **documented protocol** — prose only.

Do not call a control “hard” until its negative probe is green on the exact release candidate.
