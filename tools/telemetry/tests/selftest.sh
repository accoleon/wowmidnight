#!/usr/bin/env bash
# telemetry offline tests: a hand-built event-log file, values worked out by hand.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with pytest-xdist --with click python -m pytest -q -p no:cacheprovider -n 8 "$here"
