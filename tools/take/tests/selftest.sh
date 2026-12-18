#!/usr/bin/env bash
# take offline tests: fixture frames cut from stored takes, synthetic ffmpeg clips, the take-file parser and the
# run's phases against a fake shell; no model, no stack.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
uv run --quiet --script "$here/test_take.py"
exec uv run --quiet --script "$here/test_take_run.py"
