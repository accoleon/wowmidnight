#!/usr/bin/env bash
# mplus-run offline tests: generated archives and a faked command layer; no game stack, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with pytest-xdist --with 'click>=8.5,<9' --with 'psutil>=7.2,<8' python -m pytest -q -p no:cacheprovider -n 4 "$here"
