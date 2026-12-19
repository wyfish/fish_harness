#!/usr/bin/env bash
# Run FishDesktopCore tests. Uses SwiftPM/XCTest when the active toolchain
# provides XCTest; otherwise falls back to the pure-Swift self-test runner so
# logic is still verified on Command Line Tools-only machines.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CORE="$ROOT/desktop/Core"
BUILD="$ROOT/build/desktop"

if printf 'import XCTest\n' | swiftc -typecheck - >/dev/null 2>&1; then
  swift test --package-path "$CORE"
  exit 0
fi

mkdir -p "$BUILD"
BIN="$BUILD/fish_desktop_core_selftest"
swiftc -O -o "$BIN" \
  "$CORE/Sources/FishDesktopCore/DesktopCore.swift" \
  "$CORE/Tests/FishDesktopCoreTests/SelfTestMain.swift"
"$BIN"
