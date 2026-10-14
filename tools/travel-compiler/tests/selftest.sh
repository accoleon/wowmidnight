#!/usr/bin/env bash
# travel-compiler offline tests (LibRover parser, cond -> JSON gate, InPhase hybrid, grammar, dedupe, matcher); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_travel.py" "$@"
