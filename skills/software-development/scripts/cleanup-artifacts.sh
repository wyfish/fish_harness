#!/usr/bin/env bash
# cleanup-artifacts.sh — remove Python build/test artifacts from the skill pack
#
# Removes: __pycache__/ directories, *.pyc files, dist/ directories, .pytest_cache/ directories
#
# Usage:
#   ./scripts/cleanup-artifacts.sh          # dry-run (list what would be removed)
#   ./scripts/cleanup-artifacts.sh --apply  # actually remove
#
# Always operates from the repo root (parent of scripts/).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
APPLY=false

if [ "${1:-}" = "--apply" ]; then
  APPLY=true
  shift
fi

echo "=== Artifact Cleanup ==="
echo "Root: ${ROOT_DIR}"
echo "Mode: $(if $APPLY; then echo 'APPLY (removing)'; else echo 'DRY-RUN (listing only)'; fi)"
echo ""

cd "${ROOT_DIR}"

# Collect all cleanable paths
cleanable=()
while IFS= read -r -d '' path; do
  cleanable+=("$path")
done < <(find . \( -name '__pycache__' -type d -o -name '*.pyc' -type f -o -name 'dist' -type d -o -name '.pytest_cache' -type d -o -name 'test-results*.xml' -type f -o -name 'coverage*.json' -type f \) -print0 2>/dev/null || true)

if [ ${#cleanable[@]} -eq 0 ]; then
  echo "Nothing to clean."
  exit 0
fi

# Compute total size
total_kb=0
total_count=${#cleanable[@]}
for path in "${cleanable[@]}"; do
  if [ -e "$path" ]; then
    size=$(du -sk "$path" 2>/dev/null | cut -f1)
    total_kb=$((total_kb + size))
  fi
done
total_mb=$(awk "BEGIN {printf \"%.2f\", ${total_kb}/1024}")

echo "Found ${total_count} artifact(s) totaling ${total_mb} MB:"
echo ""

# List by type
echo "--- __pycache__ directories ---"
for path in "${cleanable[@]}"; do
  if [[ "$path" == */__pycache__ ]]; then
    size=$(du -sh "$path" 2>/dev/null | cut -f1)
    echo "  ${size}  ${path}"
  fi
done

echo ""
echo "--- *.pyc files ---"
for path in "${cleanable[@]}"; do
  if [[ "$path" == *.pyc ]] && [[ "$path" != */__pycache__/* ]]; then
    size=$(du -sh "$path" 2>/dev/null | cut -f1)
    echo "  ${size}  ${path}"
  fi
done

echo ""
echo "--- dist/ directories ---"
for path in "${cleanable[@]}"; do
  if [[ "$path" == */dist ]] || [[ "$path" == ./dist ]]; then
    size=$(du -sh "$path" 2>/dev/null | cut -f1)
    echo "  ${size}  ${path}"
  fi
done

echo ""
echo "--- .pytest_cache/ directories ---"
for path in "${cleanable[@]}"; do
  if [[ "$path" == */.pytest_cache ]]; then
    size=$(du -sh "$path" 2>/dev/null | cut -f1)
    echo "  ${size}  ${path}"
  fi
done

if $APPLY; then
  echo ""
  echo "Removing artifacts..."
  for path in "${cleanable[@]}"; do
    if [ -e "$path" ]; then
      rm -rf "$path"
    fi
  done
  echo "Done. Removed ${total_count} artifact(s) (${total_mb} MB)."
else
  echo ""
  echo "Dry-run complete. Run with --apply to remove."
fi
