# Shared Do-Not Rules

> Canonical cross-cutting "Do Not" rules referenced by multiple skills in the software-development workflow pack.
> Skills that share one of these rules should replace their inline copy with a link to this file.
>
> Maintainer: `workflow-shared-references`
> Version: 1.0.0

---

## Rule 1: Never Skip Review/Gates Because a Change Seems Small

**Applies to:** security-review, ci-cd-integration, team-coordination, hotfix-execution, fast-path-execution, dual-review, lean-disciplined-execution, software-development, claw-inspired-operator, independent-review, and any lane or gate skill.

**Text:** Do not skip a required review, scan, validation, verification, or gate because the change "seems small," "feels trivial," or "tests pass locally." Gate depth may right-size for urgency (e.g., hotfix shrinks but doesn't eliminate dual-review), but **no required gate is ever waived by perceived simplicity alone**.

**Rationale:** The majority of severe production incidents originate from "obviously safe" changes that bypassed the one check that would have caught them.

## Rule 2: Never Commit, Hardcode, or Store Secrets in Code or Repos

**Applies to:** ci-cd-integration, java-ecosystem, spring-framework, python-ecosystem, data-quality-review, mobile-development, frontend-standards, security-review, node-backend, cloud-infrastructure.

**Text:** Do not commit, hardcode, or embed secrets, credentials, API keys, tokens, signing keys, provisioning profiles, or `.env` files with real secrets in source code, workflow files, `application.yml`, or any repo-tracked artifact. Use environment variables, secret managers, or CI/CD secret stores (e.g., GitHub Secrets, GitLab CI Variables).

**Rationale:** A committed secret is a leaked secret — rewriting git history is expensive, rotating credentials under pressure is error-prone, and the attack window starts the moment the commit is pushed.

## Rule 3: Never Ship/Deploy/Execute Without a Tested Rollback or Revert Path

**Applies to:** release-management, database-migration, ai-product-release, hotfix-execution, dependency-migration, incident-response, software-migration-auditing, feature-flags.

**Text:** Do not ship a release, deploy a change, or run a migration without a documented, tested rollback/revert/fallback/abort path. For database migrations, the reverse must be tested. For deployments, the rollback must be practiced. For AI/LLM releases, fallback/abort criteria must be explicit.

**Rationale:** Every deployment is a risk. The difference between a "bad deploy" and a "production outage" is whether the team can reverse it in under five minutes.

## Rule 4: Never Claim Completion, Resolution, or Improvement Without Concrete Evidence

**Applies to:** final-verification, incident-response, llm-evaluation, ai-product-release, e2e-testing, performance-testing, release-management.

**Text:** Do not claim a task, release, incident, or AI improvement as "complete," "resolved," "improved," or "verified" without mapping every acceptance criterion to concrete, timestamped evidence. A green test suite is necessary but not sufficient — include monitoring evidence, baseline-vs-candidate comparisons, screenshots, operational checks, or post-deploy dashboards as the criterion demands.

**Rationale:** Completion claims without evidence train teams to trust narration over verification. Evidence debt compounds: each missing verification makes the next release harder to audit.

## Rule 5: Never Trust Static Inspection, Schema Validation, or Client-Side Checks as a Substitute for Runtime Verification

**Applies to:** software-migration-auditing, performance-testing, security-review, data-quality-review, workflow-pack-acceptance-suite, e2e-testing.

**Text:** Do not claim correctness, compatibility, quality, performance, or enforcement from static inspection alone (schema validation, code review, prose audit, Track A only, "it felt fast in dev," "tests pass locally"). Every claim that depends on runtime behavior must be verified at runtime with the actual interpreter, runtime, database, or environment that production will use.

**Rationale:** Static analysis is directionally useful but incomplete. Runtime behavior is governed by configuration, dependencies, environment, and timing — none of which static inspection can reproduce. A claim that cannot survive a runtime probe is a claim that will fail in production.

---

## Usage in Skills

A skill that wants to reference shared rules instead of inlining should:

1. Keep only skill-specific "Do Not" rules in its `## Do Not` section
2. Add a reference line: `> Cross-cutting rules: see [shared-do-not-rules.md](shared-do-not-rules.md) (§1–§5)`
3. Remove any inline rules that duplicate a shared rule above

Skills that already reference this file: security-review, ci-cd-integration, release-management.
