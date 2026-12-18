#!/bin/sh
# fish — zero-install launcher for fish_harness
ROOT="$(cd "$(dirname "$0")" && pwd)"
PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}" exec "${FISH_PYTHON:-python3.11}" -m fish_harness.cli "$@"
