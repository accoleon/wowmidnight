#!/usr/bin/env bash
# dispatch offline tests (fake claude-api / usage / isolate on PATH, no model call); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_dispatch.py" "$@"
