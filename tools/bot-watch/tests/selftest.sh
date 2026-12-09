#!/usr/bin/env bash
# bot-watch offline tests (detector, result parser, restage, run loop with fakes); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_bot_watch.py" "$@"
