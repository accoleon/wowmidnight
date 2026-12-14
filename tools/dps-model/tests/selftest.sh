#!/usr/bin/env bash
# dps-model offline tests: hand-built event-log fixtures, no stack, no model call.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider "$here"
