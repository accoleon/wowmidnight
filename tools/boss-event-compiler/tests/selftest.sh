#!/usr/bin/env bash
# boss-event-compiler offline tests (fixture snippets + oracle rows read from the real tree); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_boss_events.py" "$@"
