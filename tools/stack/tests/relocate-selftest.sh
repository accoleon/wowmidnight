#!/usr/bin/env bash
# relocate-selftest.sh - runs relocate-selftest.py (tmpdir checkout + runtime root; no real trees).
set -euo pipefail
exec python3 "$(dirname "${BASH_SOURCE[0]}")/relocate-selftest.py" "$@"
