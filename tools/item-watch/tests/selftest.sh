#!/usr/bin/env bash
# item-watch offline tests (result parser, skip decision, run loop with fakes); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_item_watch.py" "$@"
