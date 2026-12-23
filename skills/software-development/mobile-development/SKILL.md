---
name: mobile-development
description: "Use when building iOS, Android, Flutter, or React Native."
version: 3.13.4
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [mobile, ios, android, flutter, react-native, app-store]
    related_skills: [ci-cd-integration, release-management, e2e-testing, feature-flags, error-handling-patterns]
---

# Mobile Development

## Role

Mobile development patterns for iOS, Android, Flutter, and React Native. Use when building mobile apps, setting up CI for mobile, managing app store releases, or reviewing mobile code. Complements `release-management` (app store submission) and `e2e-testing` (device testing).

## Canon Source

Global canon from `workflow-shared-references` (see `## Reference Files`).
Additional dependencies: none
## Enter When

- Building a new iOS, Android, Flutter, or React Native app
- Configuring CI/CD for mobile builds
- Preparing an app store submission (App Store Connect / Google Play Console)
- Reviewing mobile code during dual-review
- Diagnosing platform-specific build failures

## Platform Decision Matrix

| Criterion | Native (Swift/Kotlin) | Flutter | React Native |
|-----------|----------------------|---------|--------------|
| Performance | Best | Very Good | Good |
| UI fidelity | Best (platform-native) | Good (Material/Cupertino) | Good (native components) |
| Code sharing | None | Full (iOS+Android) | High (iOS+Android+Web) |
| Dev velocity | Slow (2 codebases) | Fast (1 codebase) | Fast (1 codebase) |
| App size | Smallest | Larger (engine) | Medium |

**Default:** Flutter for new cross-platform apps. React Native for JS/TS teams. Native for platform-heavy features.

> **Version currency:** pinned versions in CI examples (Flutter, Xcode,
> runner images) are snapshots from when this skill was last updated. Always
> check for the latest stable release before adopting.

## Project Structure

### iOS (Swift)
```
MyApp/
├── MyApp.xcodeproj/
├── MyApp/
│   ├── App/                  # AppDelegate, SceneDelegate
│   ├── Features/             # Home, Profile, Settings
│   ├── Core/                 # Networking, Storage, Extensions
│   └── Resources/            # Assets, Localizable.strings
├── MyAppTests/
├── MyAppUITests/
└── fastlane/                 # Fastfile, Appfile
```

### Android (Kotlin)
```
app/src/main/java/com/example/
├── feature/home/
├── feature/profile/
├── core/network/
└── di/                       # Dependency injection
```

### Flutter
```
lib/
├── main.dart
├── features/home/            # presentation / domain / data
├── core/network/
└── l10n/                     # app_en.arb, app_zh.arb
```

## Build & CI

### iOS
```yaml
ios-build:
  runs-on: macos-14
  steps:
    - uses: actions/checkout@v4
    - name: Install certificates
      run: |
        echo "$BUILD_CERTIFICATE" | base64 --decode > certificate.p12
        security create-keychain -p "$KEYCHAIN_PASSWORD" build.keychain
    - name: Build & test
      run: |
        xcodebuild -workspace MyApp.xcworkspace -scheme MyApp \
          -sdk iphoneos -configuration Release archive
        xcodebuild test -workspace MyApp.xcworkspace -scheme MyApp \
          -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 16'
```

### Android
```yaml
android-build:
  runs-on: ubuntu-latest
  steps:
    - uses: actions/checkout@v4
    - uses: actions/setup-java@v4
      with: { distribution: temurin, java-version: 21 }
    - run: ./gradlew assembleRelease test lint ktlintCheck detekt
```

### Flutter
```yaml
flutter-build:
  runs-on: macos-14
  steps:
    - uses: subosito/flutter-action@v2
      with: { flutter-version: '3.24', channel: stable }
    - run: flutter pub get && flutter analyze && flutter test
    - run: flutter build ipa --release && flutter build appbundle
```

## Testing Pyramid

| Layer | iOS | Android | Flutter |
|-------|-----|---------|---------|
| Unit (70%) | XCTest | JUnit | flutter_test |
| Widget (20%) | XCUITest (light) | Compose test | flutter_test |
| Integration (10%) | XCUITest | Espresso | integration_test |
| E2E (smoke) | XCUITest | Maestro | patrol |

**Rule:** unit tests on every PR. Integration on merge. E2E smoke before release.

## App Store Release Checklist

### iOS
- [ ] Version and build bumped in Xcode
- [ ] Privacy manifests (`PrivacyInfo.xcprivacy`) current
- [ ] Screenshots for current device sizes
- [ ] Archive validated, TestFlight uploaded via fastlane
- [ ] TestFlight tested by internal testers (≥24h)

### Android
- [ ] Version code/name bumped in `build.gradle.kts`
- [ ] App bundle signed with release keystore
- [ ] Internal testing track uploaded via fastlane
- [ ] Play Store listing and data safety form complete

### Fastlane (both platforms)
```ruby
platform :ios do
  lane :release do
    increment_build_number
    build_app(scheme: "MyApp")
    upload_to_testflight
  end
end
platform :android do
  lane :release do
    increment_version_code
    gradle(task: "bundleRelease")
    upload_to_play_store(track: 'internal')
  end
end
```

## Feature Flags for Mobile

1. **Cache locally** — network flag checks drain battery. Cache with 30-min refresh.
2. **Kill switch offline** — ship defaults in app bundle, not fetched at startup.
3. **Server-side rollout** — mobile can't update instantly. Use flags, not resubmissions.

## Review Checklist

- [ ] Platform-specific idioms used (no web patterns in mobile)
- [ ] Main thread not blocked (no network/db on UI thread)
- [ ] Memory: no retain cycles, no unbounded image caches
- [ ] Permissions: only when needed, with rationale strings
- [ ] Battery: no unnecessary background work, no polling
- [ ] Offline: graceful handling of no connectivity
- [ ] Accessibility: interactive elements have labels
- [ ] No debug keys or signing credentials in git

## Pitfalls

1. **Blocking main thread.** Network/DB on UI thread → jank. Use async/await or coroutines.
2. **No offline handling.** Cache last-known-good state, show stale indicator.
3. **Hardcoded for one screen.** Test smallest + largest. Dynamic Type must not break layouts.
4. **Debug keys in release.** Use build config, not version-controlled dev keys.
5. **Skipping TestFlight/internal testing.** App review takes days; a bug found in review wastes a cycle.

## Do Not

- Block main thread with I/O
- Ship without offline error handling
- Commit signing keys or provisioning profiles
- Skip internal testing before production release
