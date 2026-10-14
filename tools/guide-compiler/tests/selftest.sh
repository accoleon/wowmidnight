#!/usr/bin/env bash
# guide-compiler offline tests (LibRover parser, zone resolution, inheritance, markup, SQL emitter); needs uv with a warm or networked cache once.
set -euo pipefail
exec uv run --quiet --script "$(dirname "$0")/test_item505.py" "$@"
