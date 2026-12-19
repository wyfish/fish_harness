#!/usr/bin/env bash
# Build dist/FishHarness.app — a self-contained native macOS SwiftUI app bundle
# embedding the fish_harness Python backend in Contents/Resources.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="$ROOT/dist/FishHarness.app"
BUILD="$ROOT/build/desktop"
SDK_PATH="$(xcrun --show-sdk-path)"
ARCH="$(uname -m)"
TARGET="${ARCH}-apple-macos13.0"

rm -rf "$APP"
mkdir -p "$BUILD/icon.iconset" "$APP/Contents/MacOS" "$APP/Contents/Resources"

echo "[1/4] icon" >&2
swiftc -O -o "$BUILD/make_icon" "$ROOT/desktop/tools/make_icon.swift" -framework AppKit
"$BUILD/make_icon" "$BUILD/icon.iconset" >&2
iconutil -c icns "$BUILD/icon.iconset" -o "$APP/Contents/Resources/AppIcon.icns"

echo "[2/4] compile SwiftUI app" >&2
swiftc -O -swift-version 5 -target "$TARGET" -sdk "$SDK_PATH" -parse-as-library \
  -framework SwiftUI -framework AppKit -framework Foundation -framework CoreImage -framework WebKit \
  -o "$APP/Contents/MacOS/FishHarness" \
  "$ROOT/desktop/Core/Sources/FishDesktopCore/DesktopCore.swift" \
  "$ROOT/desktop/Models.swift" \
  "$ROOT/desktop/APIClient.swift" \
  "$ROOT/desktop/FishHarnessApp.swift" \
  "$ROOT/desktop/AppEntry.swift" \
  "$ROOT/desktop/Views.swift" \
  "$ROOT/desktop/Views2.swift" \
  "$ROOT/desktop/ShellViews.swift" \
  "$ROOT/desktop/AgentsEditor.swift" \
  "$ROOT/desktop/ConnectionsViews.swift" \
  "$ROOT/desktop/SessionMenuViews.swift" \
  "$ROOT/desktop/WorkspacePanelViews.swift" \
  "$ROOT/desktop/TerminalSurfaceView.swift" \
  "$ROOT/desktop/CommandPaletteView.swift" \
  "$ROOT/desktop/ComposerExtras.swift" \
  "$ROOT/desktop/AppearanceSettingsView.swift" \
  "$ROOT/desktop/HermesPages.swift" \
  "$ROOT/desktop/BrowserPanelView.swift" \
  "$ROOT/desktop/ReviewWorktreeViews.swift" \
  "$ROOT/desktop/ConnectorOAuthViews.swift"

echo "[2.5/4] compile CUA helper" >&2
mkdir -p "$APP/Contents/Resources/bin"
swiftc -O -swift-version 5 -target "$TARGET" -sdk "$SDK_PATH" \
  -framework AppKit -framework ApplicationServices -framework CoreGraphics \
  -o "$APP/Contents/Resources/bin/cua_helper" \
  "$ROOT/desktop/tools/cua_helper.swift"

echo "[3/4] bundle metadata + embedded backend" >&2
cp "$ROOT/desktop/Info.plist" "$APP/Contents/Info.plist"
mkdir -p "$APP/Contents/Resources/fish_harness/src"
rsync -a --delete --exclude '__pycache__' --exclude '*.pyc' \
  "$ROOT/src/fish_harness" "$APP/Contents/Resources/fish_harness/src/"
# Optional self-contained runtime: FISH_EMBED_PYTHON=/path/to/standalone/python
if [ -n "${FISH_EMBED_PYTHON:-}" ]; then
  PY_SRC="$FISH_EMBED_PYTHON"
  if [ -x "$PY_SRC/bin/python3" ]; then
    :
  elif [ -x "$PY_SRC" ]; then
    PY_SRC="$(cd "$(dirname "$PY_SRC")/.." && pwd)"
  else
    echo "FISH_EMBED_PYTHON does not point to a python runtime: $FISH_EMBED_PYTHON" >&2
    exit 1
  fi
  if [ ! -x "$PY_SRC/bin/python3" ]; then
    echo "embedded runtime missing bin/python3: $PY_SRC" >&2
    exit 1
  fi
  mkdir -p "$APP/Contents/Resources/python"
  rsync -a --delete "$PY_SRC/" "$APP/Contents/Resources/python/"
fi

echo "[4/4] ad-hoc sign" >&2
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true

echo "built $APP" >&2
echo "$APP"
