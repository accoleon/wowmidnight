#!/usr/bin/env bash
# research offline tests (fake claude / claude-api on PATH, no model call); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_research.py" "$@"
