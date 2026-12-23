# Productization and Multi-Agent Reality Check

Use this supplement when a workflow pack scores highly on internal audits but is being assessed as a commercial product or production multi-agent system.

## 1. Keep three commercial maturity levels separate

Score these independently rather than reusing the methodology-readiness score:

1. **Internal enterprise use** — engineering controls, evidence, recovery, documentation.
2. **Controlled customer delivery** — repeatable installation, migration, support ownership, customer evidence, legal review.
3. **Public self-service product** — signed/reproducible releases, licensing, uninstall, compatibility policy, telemetry/economics, support SLA, real external validation.

A structurally excellent pack can be 90+ for internal use while remaining 60–75 for public commercialization. Never label a methodology score as overall commercial readiness without naming its scope and formula.

## 2. Commercial evidence that must be tested, not inferred

- Run the installer against a temporary project and verify expected files, adapters, executable bits, and post-install tests.
- Test options both before and after positional arguments. A parser that exits 0 while silently ignoring trailing flags is a release blocker.
- Exercise update/migrate and verify backup plus customization restoration.
- Check for uninstall/clean rollback instructions.
- Verify `LICENSE`, `NOTICE`, third-party attribution, support policy, compatibility matrix, deprecation/EOL policy, and release provenance.
- Distinguish simulated/dogfood/blind-test seed records from real external participant or customer evidence.
- Require a Git/tag/release/checksum or equivalent immutable source-to-artifact chain before calling distribution mature.

## 3. Multi-agent claims: protocol vs executable runtime

Classify every claimed capability:

- **Native runtime enforcement** — the platform automatically guarantees it.
- **Executable control-plane helper** — script validates/schedules/records, but the coordinator must call it.
- **Documented protocol** — agents are instructed to comply, with no automatic enforcement.

Do not award runtime-level credit to a documented protocol. Inspect actual platform limits such as maximum concurrent children, spawn depth, durability after parent interruption, per-task model selection, and worktree isolation.

## 4. Minimum multi-agent behavioral probes

Use temporary fixtures and require real exit codes for:

1. A disjoint two-task plan passes pre-dispatch validation.
2. Two tasks sharing a file are blocked with non-zero exit.
3. A DAG schedules independent tasks together and dependent tasks later.
4. Timeout/retry/degradation produces state that another coordinator can resume.
5. Cross-task contract mismatch is detected.
6. Independent reviewer and verifier roles are actually separate agent runs.

## 5. Reproducibility rule

A document saying “N scenarios / M tests / 100% pass” is historical evidence only unless the referenced harness exists in the maintained package and can be rerun from a documented command. Temporary paths such as `/tmp/.../run_validation.py` do not count as a distributable test suite.

If a harness is absent:

- lower the Validation & Testing score;
- keep trace documents as design evidence;
- add the harness to version control and CI before restoring the score.

## 6. Recommended report shape

Report separate scores for:

- engineering maturity;
- commercialization maturity;
- multi-agent capability.

For commercialization, include internal / controlled delivery / public self-service bands. For multi-agent, state the practical supported scale and platform constraints. List P0/P1/P2 gaps and avoid averaging away a release blocker such as silent installer failure or missing legal artifacts.
