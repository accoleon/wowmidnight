#!/usr/bin/env bash
# take offline tests: fixture frames cut from stored takes, synthetic ffmpeg clips; no model, no stack.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --script "$here/test_take.py"
