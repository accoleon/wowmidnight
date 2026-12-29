#!/usr/bin/env bash
# mplus-compare offline tests: a generated Warcraft Logs cache and bots-events database, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with pytest-xdist --with click python -m pytest -q -p no:cacheprovider -n 8 "$here"
