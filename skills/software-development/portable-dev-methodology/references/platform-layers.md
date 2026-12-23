# Platform Layers — portable-dev-methodology

Migrated from SKILL.md (2026-07-28): WeChat mini program, enterprise compliance, and mobile development layers.

### WeChat Mini Program Development Layer (v3.0.0+)

For 微信小程序 teams, the pack includes `WECHAT-MINI-PROGRAM.md` covering:

- Lane classification for mini program review cycle and 2MB package constraints
- Gate extensions: package size budget, WeChat API permissions (scope descriptions,
  fallback behavior), cloud function changes, review risk assessment (category,
  certifications, rejection patterns)
- 4 framework support: Native WXML/WXSS/JS, Taro (React/Vue), uni-app (Vue),
  WePY (Vue 2.x) with build/test commands for each
- CI/CD with miniprogram-ci: preview upload,
  release upload, cloud function deployment — separate workflows for Native,
  Taro, and uni-app
- Review & release gates:
  8 rejection categories with prevention strategies, authorization compliance,
  phased release (5%→20%→50%→100% 灰度发布)
- 12 mini-program-specific pitfalls: 2MB hard limit, setData optimization,
  Skyline vs WebView rendering, wx.getUserProfile deprecation, domain whitelist,
  WebSocket limits, review cycle timing, template message restrictions,
  DevTools vs real device differences, component style isolation,
  cloud function cold start, source map in production
- WeChat DevTools adapter (`tools/wechat-devtools.md`): gate mapping,
  framework CLI commands, DevTools-specific pitfalls

### Enterprise Compliance Layer (v3.0.0+)

For SOC2, ISO 27001, GDPR, and HIPAA compliance, the pack includes three scripts
documented in `ENTERPRISE.md` Section 11:

- **audit-chain.py**: SHA-256 hash-chained JSONL audit log. Each record links to
  the previous record's hash — modifying any file or record breaks the chain.
  `record` appends, `verify` checks chain + file integrity, `report` generates
  compliance summary. Maps to SOC2 CC6.1, ISO 27001 A.12.4.
- **depend-audit.py**: Scans project dependency files (requirements.txt,
  package.json, Cargo.toml, Podfile, Package.swift, pubspec.yaml, build.gradle,
  build.gradle.kts) and queries OSV.dev for known CVEs. No API key required.
  Maps to SOC2 CC7.1, EU Cyber Resilience Act.
- **compliance-report.py**: Aggregates git history, review coverage, SLA data,
  SoD violations, dependency status, and audit chain integrity into a single
  SOC2/ISO 27001 evidence report. `generate --from/--to`, `summary`, JSON/markdown.

**Separation of Duties** is enforced by `gate-enforce.py` with 3 rules:
spec author ≠ reviewer, reviewer ≠ merger, hotfix ≥2 participants.

**Data classification** fields (PII/PHI/PCI/sensitivity) added to spec and
task templates for GDPR Art.30 and HIPAA compliance.

## Mobile Development Layer (v3.0.0+)

For iOS, Android, Flutter, and React Native teams, the pack includes
`MOBILE.md` covering:

- Mobile-specific lane classification (simulator vs device test requirements)
- Gate extensions: platform min OS, tablet/phone layout, dark mode, RTL,
  offline behavior, accessibility (Dynamic Type, VoiceOver)
- Cross-platform delta spec patterns (iOS + Android divergence)
- Testing strategy by platform: XCTest, Compose Test, Flutter test, Jest
- Mobile CI/CD templates: Xcode, Gradle,
  Flutter, React Native GitHub Actions workflows
- App Store / Play Store release gates:
  build verification, testing gates, store listing, privacy compliance,
  phased rollout (10%→50%→100%), sign-off
- 13 mobile-specific pitfalls: signing expiry, keystore loss, platform
  fragmentation, app store rejection patterns, SPM/CocoaPods conflicts
- Dependency audit extended to SPM, CocoaPods, pubspec.yaml, build.gradle.kts
- Mobile test strategy template: test
  pyramid, unit/integration/UI/E2E/accessibility/performance layers

