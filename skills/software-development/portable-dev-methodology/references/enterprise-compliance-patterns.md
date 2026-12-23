# Enterprise Compliance Patterns

Reusable patterns for adding SOC2/ISO 27001/GDPR/HIPAA compliance to the
portable-dev-pack. Extracted from the v3.0.0 enterprise hardening session.

## Pattern 1: Tamper-Evident Audit Chain

**Script:** `audit-chain.py`
**Maps to:** SOC2 CC6.1, ISO 27001 A.12.4

Design:
- Append-only JSONL log of SHA-256 hashes
- Each record contains: file path, file hash, timestamp, author, phase, previous record hash, self-hash
- `record` appends, `verify` checks chain integrity + file integrity, `report` generates summary
- "GENESIS" sentinel for first record's prev_hash
- Self-hash = SHA-256(JSON of record without record_hash field, sorted keys)

Key design decisions:
- JSONL not SQLite — append-only, human-readable, no dependency
- Hash chain not blockchain — single file, no network, verifiable with stdlib
- File hash stored separately from record hash — tampering with either breaks the chain
- Records deleted files as "GONE" with note that hash was valid at recording time

## Pattern 2: Dependency Vulnerability Audit

**Script:** `depend-audit.py`
**Maps to:** SOC2 CC7.1, EU Cyber Resilience Act (SBOM)

Design:
- Auto-discovery of dependency files by ecosystem map
- Parse each ecosystem's format to extract package name + version
- Query OSV.dev public API (free, no key)
- Rate limit: 100ms between queries (~600 packages/min on free tier)
- Report cached to .state/depend-audit.json for offline review

Supported ecosystems (extensible via ECOSYSTEM_MAP dict):
- PyPI: requirements.txt, Pipfile, pyproject.toml
- npm: package.json, package-lock.json, yarn.lock
- crates.io: Cargo.toml, Cargo.lock
- RubyGems: Gemfile, Gemfile.lock
- Go: go.mod
- Maven: pom.xml, build.gradle, build.gradle.kts
- CocoaPods: Podfile, Podfile.lock
- Swift PM: Package.swift, Package.resolved
- pub: pubspec.yaml (Dart/Flutter)

## Pattern 3: Compliance Report Aggregation

**Script:** `compliance-report.py`
**Maps to:** SOC2 Type II, ISO 27001 evidence collection

Design:
- Aggregates from multiple sources: git log, .state/ artifacts, sla-check.py, gate-enforce.py
- 6-month default window, configurable --from/--to
- Output: text, JSON, or markdown
- Calls other scripts as subprocesses — fragile to output format changes
- Tests for data validity: "INTACT" vs "BROKEN" for audit chain, "PASS" vs "MISSING" for files

Dependencies between compliance scripts (fragile pipeline):
- compliance-report.py → sla-check.py (subprocess, JSON output)
- compliance-report.py → gate-enforce.py (subprocess, JSON output)
- compliance-report.py → audit-chain.jsonl (file read)
- depend-audit.py → OSV.dev API (network, rate-limited)

## Pattern 4: Separation of Duties

**Script:** gate-enforce.py (enhanced)
**Maps to:** SOC2 CC5.3, SOX

3 rules:
1. Spec author ≠ implementation reviewer (hotfix exempt)
2. Reviewer ≠ merger (current git user)
3. Hotfix requires ≥2 distinct participants

Implementation:
- Reads author from git log (spec) and review file metadata
- Reads current user from git config
- Compares unique participants for hotfix
- Reports violations in gate-enforce output
- Fast lane exempt from all SoD checks

## Pattern 5: Data Classification

**Templates:** spec-template.md, task-template.md (enhanced)
**Maps to:** GDPR Art.30, HIPAA §164

Fields added:
- PII: yes/no (GDPR Art.4)
- PHI: yes/no (HIPAA)
- PCI: yes/no (PCI-DSS)
- Sensitivity: public | internal | confidential | restricted

## Pattern 6: Approval Workflow + GPG

**Docs:** ENTERPRISE.md Section 12
**Maps to:** SOC2 CC6.1, HIPAA §164.312(e)

GitHub Branch Protection + CODEOWNERS + GPG signing creates defense-in-depth:
- Pack enforces gate discipline (what must happen)
- GitHub enforces merge discipline (who can merge, with whose approval)
- GPG provides cryptographic proof of authorship

Key configuration:
- Require signed commits (GPG)
- Require pull request before merging
- Require approvals: 1 (2 for auth/payment/data)
- CODEOWNERS for mandatory reviewer assignment
- Dismiss stale approvals on new commits

## Integration Points

All compliance scripts must be registered in test_suite.py ALL_SCRIPTS list.
They are NOT auto-discovered because ALL_SCRIPTS is hardcoded.
After adding a compliance script, update:
1. test_suite.py ALL_SCRIPTS
2. ENTERPRISE.md Section 11 documentation
3. AGENTS.md compliance references (if needed)
