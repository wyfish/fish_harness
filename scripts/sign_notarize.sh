#!/usr/bin/env bash
# Developer ID signing + Apple notarization pipeline for dist/FishHarness.app.
#
# Required environment for a real release:
#   DEVELOPER_ID_APPLICATION   e.g. "Developer ID Application: Name (TEAMID)"
#   NOTARY_PROFILE             notarytool keychain profile (xcrun notarytool store-credentials)
#   or NOTARY_KEY_ID + NOTARY_ISSUER_ID + NOTARY_KEY_PATH (App Store Connect API key)
#
# Usage:
#   scripts/sign_notarize.sh --preflight     # check tools + credentials (never prints secrets)
#   scripts/sign_notarize.sh --sign-only
#   scripts/sign_notarize.sh --notarize-only
#   scripts/sign_notarize.sh                 # sign + notarize + staple + assess
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${APP_PATH:-$ROOT/dist/FishHarness.app}"
ENTITLEMENTS="$ROOT/desktop/FishHarness.entitlements"
IDENTITY="${DEVELOPER_ID_APPLICATION:-}"
PROFILE="${NOTARY_PROFILE:-${NOTARY_KEYCHAIN_PROFILE:-}}"
NOTARY_KEY_ID="${NOTARY_KEY_ID:-}"
NOTARY_ISSUER_ID="${NOTARY_ISSUER_ID:-}"
NOTARY_KEY_PATH="${NOTARY_KEY_PATH:-}"
MODE="${1:-all}"

preflight() {
  local blocked=0
  for tool in codesign ditto spctl xcrun; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      echo "TOOL_MISSING: $tool"
      blocked=1
    fi
  done
  if [ ! -d "$APP" ]; then
    echo "APP_MISSING: $APP (run scripts/build_desktop_app.sh first)"
    blocked=1
  fi
  if [ -z "$IDENTITY" ]; then
    echo "DEVELOPER_ID_MISSING: set DEVELOPER_ID_APPLICATION to a 'Developer ID Application: ...' identity"
    blocked=1
  elif ! security find-identity -v -p codesigning 2>/dev/null | grep -Fq "$IDENTITY"; then
    echo "DEVELOPER_ID_NOT_IN_KEYCHAIN: $IDENTITY"
    blocked=1
  fi
  if [ -z "$PROFILE" ] && [ -z "$NOTARY_KEY_ID" ]; then
    echo "NOTARY_CREDENTIALS_MISSING: set NOTARY_PROFILE (xcrun notarytool store-credentials) or NOTARY_KEY_ID/NOTARY_ISSUER_ID/NOTARY_KEY_PATH"
    blocked=1
  fi
  if [ -z "$PROFILE" ] && { [ -z "$NOTARY_ISSUER_ID" ] || [ -z "$NOTARY_KEY_PATH" ] || [ ! -f "$NOTARY_KEY_PATH" ]; }; then
    echo "NOTARY_API_KEY_MISSING: NOTARY_KEY_ID, NOTARY_ISSUER_ID and existing NOTARY_KEY_PATH are required"
    blocked=1
  fi
  if [ "$blocked" -ne 0 ]; then
    echo "SIGNING_PREFLIGHT_BLOCKED"
    return 2
  fi
  echo "SIGNING_PREFLIGHT_READY"
  return 0
}

sign_bundle() {
  if [ -z "$IDENTITY" ]; then
    echo "DEVELOPER_ID_MISSING: refusing to sign without DEVELOPER_ID_APPLICATION"
    return 2
  fi
  echo "Signing nested code..."
  if [ -d "$APP/Contents/Resources/python" ]; then
    while IFS= read -r -d '' lib; do
      codesign --force --timestamp --options runtime --sign "$IDENTITY" "$lib"
    done < <(find "$APP/Contents/Resources/python" -type f \( -name '*.dylib' -o -name '*.so' \) -print0)
    while IFS= read -r -d '' bins; do
      codesign --force --timestamp --options runtime --sign "$IDENTITY" "$bins"
    done < <(find "$APP/Contents/Resources/python/bin" -type f -perm +111 -print0 2>/dev/null || true)
  fi
  if [ -x "$APP/Contents/Resources/bin/cua_helper" ]; then
    codesign --force --timestamp --options runtime --entitlements "$ENTITLEMENTS" \
      --sign "$IDENTITY" "$APP/Contents/Resources/bin/cua_helper"
  fi
  codesign --force --timestamp --options runtime --entitlements "$ENTITLEMENTS" \
    --sign "$IDENTITY" "$APP"
  codesign --verify --deep --strict --verbose=2 "$APP"
}

notarize_bundle() {
  if [ ! -d "$APP" ]; then
    echo "APP_MISSING: $APP"
    return 2
  fi
  local zip
  zip="$(mktemp -d)/FishHarness.zip"
  ditto -c -k --keepParent "$APP" "$zip"
  if [ -n "$PROFILE" ]; then
    xcrun notarytool submit "$zip" --wait --keychain-profile "$PROFILE"
  else
    xcrun notarytool submit "$zip" --wait --key "$NOTARY_KEY_PATH" \
      --key-id "$NOTARY_KEY_ID" --issuer "$NOTARY_ISSUER_ID"
  fi
  xcrun stapler staple "$APP"
  xcrun stapler validate "$APP"
  spctl --assess --type execute --verbose=2 "$APP"
}

case "$MODE" in
  --preflight|--check)
    preflight
    ;;
  --sign-only)
    sign_bundle
    ;;
  --notarize-only)
    notarize_bundle
    ;;
  all)
    preflight
    sign_bundle
    notarize_bundle
    ;;
  *)
    echo "usage: $0 [--preflight|--sign-only|--notarize-only]" >&2
    exit 64
    ;;
esac
