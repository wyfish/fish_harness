---
name: cloud-infrastructure
description: "Cloud infra, IaC, containers, Kubernetes, deployment topology."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [cloud, infrastructure, iac, terraform, kubernetes, docker]
    related_skills: [design-spec, ci-cd-integration, security-review, observability-standards, release-management]
---

# Cloud Infrastructure & IaC

## Role

Guide cloud infrastructure and infrastructure-as-code work without replacing the software-development controller. Covers Terraform/Pulumi, Docker, Kubernetes, deployment topology, environment separation, and operational rollback.

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none

## Enter When

- Designing or changing Terraform, Pulumi, Kubernetes, Helm, or Docker infrastructure
- Changing cloud networking, IAM, secrets, ingress, service topology, or environment promotion
- Reviewing infrastructure changes before deployment

## Route Guidance

- Small, local, low-risk manifest/config change → router may select `fast` or `lean`.
- New service topology, cluster architecture, network boundary, IAM model, or migration → `full` / `design-spec`.
- CI/CD or promotion automation → load `ci-cd-integration`.
- Identity, secrets, public exposure, or policy changes → load `security-review`.
- Production rollout and rollback → load `release-management` and `observability-standards` as needed.

## Minimum Design Contract

Record only what changes execution truth:

- environments and ownership
- dependency and network boundaries
- state/backend and locking strategy
- secrets and least-privilege model
- rollout, health checks, rollback, and drift handling
- cost or capacity constraints when material

## Verification Checklist

- [ ] IaC formatting, validation, and plan output captured
- [ ] State backend and locking are configured safely
- [ ] Secrets are references, not committed values
- [ ] Least privilege and network exposure reviewed
- [ ] Immutable image/artifact identity is recorded
- [ ] Health/readiness checks and rollback path are testable
- [ ] Environment-specific differences are explicit
- [ ] Drift and failure recovery are addressed

## Pitfalls

- A valid local plan is not deployment evidence; require reviewed plan, identity, and rollback proof.
- Keep infrastructure state, credentials, and environment boundaries explicit.
- Do not force-load this skill for application-only changes.

## Do Not

- apply production infrastructure from an unreviewed plan
- treat a successful local `terraform plan` as deployment evidence
- hardcode credentials, account IDs, or environment secrets
- force-load this skill for ordinary application code with no infrastructure surface
- bypass the selected lane's design, review, or verification gates
