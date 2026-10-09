#!/usr/bin/env bash
#
# bounded-out-py.sh - the bounded model-facing output contract's Python port (roadmap item 384).
# Offline: no docker, no network, no model. Delegates to the Python selftest, which is the one
# suite that can import tools/lib/bounded_out.py directly.
#
# Usage: tools/tests/bounded-out-py.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"

PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null 2>&1 || { echo "bounded-out-py: $PY not found" >&2; exit 2; }

exec "$PY" "$ROOT/tools/tests/bounded_out_selftest.py"
