#!/usr/bin/env bash
# mplus-ref offline tests: recorded fixtures and fake transports, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider "$here"
