# Product Commercialization and Multi-Agent Runtime Audit

Use this supplement when a workflow pack claims commercial or multi-agent readiness. It prevents method-quality scores from being misrepresented as product-market readiness and separates executable orchestration from documented protocols.

## 1. Keep three scores separate

Never publish one ambiguous “commercial readiness” score. Report:

1. **Engineering/methodology maturity** — architecture, gates, evidence, testing, recoverability.
2. **Product commercialization maturity** — legal package, distribution, lifecycle, support, security claims, telemetry/economics, external validation.
3. **Multi-agent runtime maturity** — executable orchestration, persistence, conflict safety, recovery, model/cost governance, repeatable live tests.

Also give delivery-tier verdicts:

- internal enterprise use
- controlled consulting/private delivery
- public self-service product

Internal consistency and a green self-test suite do not prove public-product readiness.

## 2. Product commercialization checks

### Legal and provenance

- Root `LICENSE` contains the complete license text and copyright holder/year.
- `NOTICE` or equivalent lists third-party material and provenance.
- Product names, adapters, and borrowed material are cleared for redistribution.
- Frontmatter saying `license: MIT` is not a substitute for the license file.

### Release supply chain

- Source is in version control with tags tied to immutable artifacts.
- Release contains checksums/signatures, release notes, migration notes, and compatibility claims.
- CI is active for the actual source repository, not merely supplied as a template.
- Search CI scripts for `|| true`, ignored exit codes, or unconditional success messages. A test that is allowed to fail must be labeled informational; a required gate must fail the job.

### Install, upgrade, rollback, uninstall

Exercise the documented commands exactly as users will copy them. Verify both exit code and resulting files.

Important CLI pitfall: an installer may stop option parsing at the first positional argument. A documented command such as `install.sh <project> --all` can exit 0 while silently ignoring `--all`. Test option placement before and after positional arguments, reject unknown trailing arguments, and assert expected adapters/files exist.

Require:

- fresh install
- idempotent update
- cross-version migration
- complete pre-overwrite backup or transactional rollback
- install manifest
- `uninstall --dry-run`
- protection of user-owned files

### Security truthfulness

Compare policy prose with source behavior:

- “no network access” must be verified against URL constants, HTTP libraries, package/audit APIs, subprocesses, and telemetry exporters.
- “zero dependencies” does not eliminate source-distribution, CI action, AI-provider, network-service, or installer supply-chain risk.
- Supported-version tables must include the current release.
- Vulnerability reporting must name a real channel.
- Compliance templates are guidance, not certifications.

### Support and operations

Check for product-level, not customer-project-level:

- support channel and ownership
- severity and response targets
- supported-version/EOL policy
- upgrade notifications
- environment/provider responsibility boundaries
- security advisory process

### Telemetry and economics

A schema or local JSONL suggestion is not an operating telemetry system. Check:

- opt-in/opt-out and administrator controls
- field dictionary, retention, deletion, and PII policy
- install/upgrade success, gate bypass, retry, latency, and failure metrics
- per-task token/API cost, retry amplification, model cost, and budget alerts

### External evidence

Clearly label simulated blind tests and dogfooding. They do not substitute for real participants. Before claiming broad commercial readiness, require external pilots with installation, upgrade, task outcome, gate compliance, support burden, cycle-time, defect/rework, and qualitative adoption evidence.

## 3. Multi-agent runtime checks

Score at least:

- orchestration model
- parallel safety
- state sharing
- failure recovery
- dependency management
- human oversight
- validation/testing

For every claimed capability classify it as one of:

1. **Runtime enforced** — platform or executable engine performs it.
2. **Control-plane helper** — script validates, records, recommends, or detects but does not launch/control agents.
3. **Protocol only** — markdown asks Coordinator/agents to behave a certain way.
4. **Historical evidence** — trace/report exists but cannot currently be replayed.

Do not describe helper scripts as an autonomous runtime unless they actually spawn, monitor, retry, cancel, and recover workers.

### Platform constraints

Record live constraints such as:

- maximum concurrent children
- maximum spawn depth
- whether children are leaves
- whether children survive parent/session termination
- whether per-task model/provider selection exists
- whether state is durable and atomically claimed

A depth-1 system is a star topology with a Coordinator SPOF, not a recursive hierarchy. Toolset heterogeneity is not model heterogeneity.

### Repeatable validation

A multi-agent score above 90 requires a repository-contained, CI-runnable harness covering:

- safe parallel dispatch
- overlapping file conflict
- dependency cycles and phase scheduling
- worker timeout/stall and retry exhaustion
- Coordinator interruption/handoff
- stale basis/review detection
- partial completion/degradation
- final independent verification

If documentation points to `/tmp/.../run_validation.py`, or says “generated during validation,” verify the script exists now. A historical PASS trace is useful evidence but not a current regression suite. Ensure claimed script/test counts match the actual table and files.

## 4. Scoring discipline

- Deduct product-commercialization points for missing lifecycle, legal, support, or real-customer evidence even when methodology audits are green.
- Deduct multi-agent runtime points when critical controls depend on Coordinator prompt compliance.
- Publish formulas and dimension weights.
- Name scores precisely; do not mix “engineering quality,” “methodology readiness,” and “public commercial readiness.”
- Any discovered silent-success path, false-green CI, inaccurate security boundary, missing legal authorization, or non-replayable critical validation is at least a release blocker for public self-service distribution.
