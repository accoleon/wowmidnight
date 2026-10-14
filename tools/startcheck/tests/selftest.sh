#!/usr/bin/env bash
# startcheck offline tests (fake observe, fake clock); needs uv with a warm or networked cache once.
set -euo pipefail
exec uv run --quiet --script "$(dirname "$0")/test_startcheck.py" "$@"
