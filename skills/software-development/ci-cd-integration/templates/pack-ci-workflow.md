# Software Development Pack — CI Audit Workflow

Use the maintained workflow at `.github/workflows/software-skill-pack-audit.yml`
as the canonical template. It deliberately tests the complete pack rather than
checking only that files or keywords exist. The checked-in workflow is configured
CI, not a hosted run. Its actual distinct steps are checkout, Python setup,
`pyyaml pytest markdown-it-py` installation, one owning pack audit bound to the
matrix interpreter, compilation and the unchanged
legal release-surface check. The excerpt below preserves that technical shape;
the maintained file remains authoritative for triggers and exact step names.

The runner already owns pytest, capability matrix, ordinary Multi-Agent and
live-E2E freshness checks. Do not append these or a commercial gate that re-runs
the audit. Tool discovery (`command -v`) proves no dependency/secret scan, SBOM,
signature or verification result. Without real artifacts and trust evidence those
checks remain NOT_VERIFIED/NOT_READY, not PASS. Any owner implementation change
must be reconciled after the core interface stabilizes; no new CLI is assumed.

```yaml
name: Software Development Skill Pack Audit
on: [push, pull_request, workflow_dispatch]
jobs:
  audit:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-22.04, macos-14]
        python-version: ["3.10", "3.11", "3.12", "3.13"]
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
      - name: Install audit dependencies
        run: python -m pip install --upgrade pyyaml pytest markdown-it-py

      - name: Run pack audit
        run: |
          # The runner prefers versioned PATH names; bind them to setup-python's
          # matrix interpreter so a newer preinstalled Python cannot steal a job.
          audit_python="$(command -v python)"
          audit_python_bin="$RUNNER_TEMP/pack-audit-python"
          mkdir -p "$audit_python_bin"
          for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
            ln -s "$audit_python" "$audit_python_bin/$candidate"
          done
          PATH="$audit_python_bin:$PATH" ./scripts/run-pack-audit.sh

      - name: Compile all Python sources
        run: python -m compileall -q -x '/(\.git|\.pytest_cache|__pycache__|dist)/' .

      - name: Legal release surface
        run: |
          test -s LICENSE
          test -s NOTICE
          test -s THIRD_PARTY_NOTICES.md
          test -s SECURITY.md
          test -s pack-support.yaml
          grep -q '^license: MIT' SKILL.md
          grep -q 'obra/superpowers' THIRD_PARTY_NOTICES.md
          grep -q 'actions/checkout' THIRD_PARTY_NOTICES.md
```

Required properties:

- pytest includes negative tests for low verification levels, missing independent
  reviews, arbitrary reviewer names, placeholder evidence, inventory drift, and
  documentation sync drift.
- Python 3.10 is the declared minimum; 3.10–3.13 are configured targets, not proof of this candidate's hosted results.
- Ubuntu 22.04/macOS 14 are configured matrix targets. Record actual job URLs, commit and results before claiming either exercised.
- Hosted CI results prove only the exact commit they ran against.
- Public release still requires a clean tagged candidate, archive checksums,
  signing/SBOM/provenance where claimed, and the non-technical release gates.

Local equivalent:

```bash
./scripts/run-pack-audit.sh
python3 -m compileall -q -x '/(\.git|\.pytest_cache|__pycache__|dist)/' .
# Run sync-external-docs.py --check only in a release workspace where the
# explicitly controlled external ai_tools documents are present.
```

The configured dependency line includes `markdown-it-py` for the existing root
bilingual test import `markdown_it`. Each job binds the runner's supported
versioned PATH names to the interpreter selected by setup-python; no new runner
CLI or environment option is assumed. Compilation remains separate because the
current runner does not own it. Local wiring probes do not prove hosted execution.

`gate_enforcer.py` runs from CI or an explicit invocation — the pack ships no git
commit hook — and either form must never replace hosted CI or final verification.
Empty/malformed evidence is expected to fail closed.
