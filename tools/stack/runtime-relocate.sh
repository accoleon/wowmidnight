#!/usr/bin/env bash
# runtime-relocate.sh - shim: the implementation (and the explanation of the 2026-10-01 incident) is
# tools/stack/runtime-relocate.py, a stdlib Python CLI (roadmap item 392).
exec python3 "$(dirname "$0")/runtime-relocate.py" "$@"
