# Team Adoption Maturity Model

Use this model to choose how much of the software-development pack to introduce at once. The goal is progressive adoption without turning workflow into ceremony.

## Level 0: Solo / Prototype

Best for: one developer, exploratory app, internal prototype.

Required practices:
- enter through `claw-inspired-operator`
- use fast/exploratory/lean routing truthfully
- use TDD for behavior changes when cheap
- run final-verification before claiming complete
- keep a minimal README and local test command

Skip or defer:
- formal compliance evidence
- release gate records unless deploying to users
- team review policy

Upgrade trigger: more than one maintainer, production users, persistent data, or customer-visible reliability expectations.

## Level 1: Small Team (2-5 people)

Best for: startup/product team shipping weekly.

Required practices:
- CI from day one
- task ownership and branch conventions via `team-coordination`
- dual-review for merge-boundary work
- final-verification evidence matrix for non-trivial features
- release-management for production deploys
- basic observability for services/endpoints
- incident-response owner/channel for production systems

Recommended artifacts:
- `.hermes/state/` persistence policy
- `docs/adr/` for architecture decisions
- `docs/runbooks/` for operational procedures
- commercial operating policies copied from `compliance-audit/templates/commercial-operating-policy-templates.md`

Upgrade trigger: enterprise customer diligence, regulated data, multiple teams, or frequent production incidents.

## Level 2: Scaling Team (6-20 people)

Best for: multiple parallel workstreams, staged releases, shared services.

Required practices:
- explicit design-spec for broad/multi-component changes
- task-planning with review batch boundaries
- release gate records and rollback plans
- security-review on merge-boundary changes
- E2E/contract/performance tests where acceptance requires them
- observability standards for new services and critical paths
- incident postmortems for SEV0/SEV1 and repeated SEV2

Recommended artifacts:
- change evidence folders under `docs/evidence/<YYYY-MM>/<change-id>/`
- branch/review policy in team handbook
- architecture decision log with ADR status updates
- pack acceptance audit after methodology customization

Upgrade trigger: SOC2/GDPR/HIPAA/PCI obligations, formal audit, or enterprise contracts requiring evidence.

## Level 3: Enterprise / Regulated Team

Best for: regulated data, enterprise contracts, audit requirements, production SLOs.

Required practices:
- compliance-audit evidence inventory
- audit log and access-control review
- release gate records retained for the required period
- security and dependency scans in CI
- documented incident response and postmortem process
- data-quality-review for datasets/eval sets/retrieval corpora that affect product behavior
- AI release safety and LLM evaluation for customer-visible AI behavior
- exception policy with owner, approver, residual risk, and expiration

Recommended artifacts:
- evidence retention schedule
- vendor/dependency inventory
- data inventory and deletion procedure
- customer-facing security/compliance evidence pack
- periodic pack acceptance suite runs after process changes

## Adoption Rule

Start at the smallest level that matches actual risk. Do not adopt enterprise ceremony for solo prototypes. Do not run solo-process shortcuts for customer-impacting or regulated production systems.
