# Commercial Release Gate Matrix

This matrix records which recommended commercial hard gates are executable in
this pack and which remain unavailable until the release environment supplies
the required tools or evidence.

| Gate | Machine implementation | Current local status |
|---|---|---|
| Unified CI security gate | `ci-cd-integration/templates/software-skill-pack-audit.yml` | configured |
| Dependency scan | `security_enforcer.py --deps` + `pip-audit` CI requirement | Aggregator NOT_VERIFIED even when tool is discovered; no scan evidence is consumed |
| Secret scan | CI `gitleaks` requirement | Aggregator NOT_VERIFIED even when tool is discovered; no scan evidence is consumed |
| License / SBOM | legal files + `syft` CI requirement | File-presence check unchanged; SBOM NOT_VERIFIED even when tool is discovered |
| Signed/reproducible artifact | release gate fingerprint + `cosign` CI requirement | Fingerprint calculation unchanged; signing NOT_VERIFIED without artifact/trust-verification evidence |
| Release fingerprint binding | `gate_enforcer.py` and live-E2E evidence | implemented |
| Upgrade/uninstall matrix | release checklist and migration audit references | documented; not a complete automated historical matrix |

The aggregator accepts only exact `PASS` for every required check. `AVAILABLE`,
`NOT_VERIFIED`, unknown/malformed statuses and command errors produce `NOT_READY`
and a nonzero exit. Tool discovery is exposed as the additive `available` boolean,
not a scan/signing verdict; the existing CLI, JSON keys and check IDs remain.
No scanner/signature evidence ingestion framework is added here.

A `NOT_READY` release verdict is intentional when commercial evidence is absent;
it must not be converted to PASS by the local method score.
