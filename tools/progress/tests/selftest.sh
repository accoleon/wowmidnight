#!/usr/bin/env bash
# progress offline tests (synthetic transcripts, fake docker); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_progress.py" "$@"
