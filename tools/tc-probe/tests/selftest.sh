#!/usr/bin/env bash
# tc-probe offline tests (snapshot key/staleness against a fake docker, the world probes, defect output, the CLI);
# needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
exec uv run --quiet --script "$here/test_tc_probe.py" "$@"
