# Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| 3.2.x | Yes |
| < 3.2.0 | No |

Support means security fixes are considered for the current minor line; it is
not a contractual SLA.

## Reporting a Vulnerability

Do not publish secrets or exploit details in a public issue. This local source
snapshot has no monitored public security channel. A distributor MUST configure
and verify a monitored private address or security-advisory URL before public
release; until then, public-scale release remains blocked.

Relevant risks include shell/command injection, path traversal, unsafe parsing,
symlink attacks, unintended file deletion, credential exposure in project
artifacts, and integrity failures in installer/update/rollback operations.

## Security Boundary

- Most scripts operate on local project or pack files. They may invoke Git,
  language runtimes, package managers, scanners, CI actions, or user-provided
  commands; those tools retain their own network and data behavior.
- The bundled control scripts do not intentionally collect telemetry or read API
  keys. They cannot guarantee project files, subprocess output, logs, prompts,
  or arguments contain no secrets.
- File locks are advisory and do not provide operating-system sandboxing.
- Skills and templates are workflow controls, not a compliance certification,
  warranty, hosted service, or paid support entitlement.

## Distribution Controls

Before any public release:

1. Run `./scripts/run-pack-audit.sh` and the repeatable multi-Agent control-plane
   harness.
2. Verify `LICENSE`, `NOTICE`, and `THIRD_PARTY_NOTICES.md`.
3. Publish immutable artifact checksums and, for public distribution, signatures,
   SBOM/provenance, remote CI evidence, and a monitored security channel.
4. Preserve the documented boundary: the deterministic multi-Agent harness does
   not prove Agent spawning, durable scheduling, or Coordinator failover.
