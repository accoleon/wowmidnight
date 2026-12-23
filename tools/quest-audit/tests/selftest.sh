#!/usr/bin/env bash
# quest-audit offline tests: a sqlite-backed fake observe and a fake DB2 reader serve one small world.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with 'plumbum>=2.0,<3' --with 'click>=8.5,<9' \
    python -m pytest -q -p no:cacheprovider "$here"
