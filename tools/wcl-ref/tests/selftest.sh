#!/usr/bin/env bash
# wcl-ref offline tests: a fixture response cache, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click --with 'numpy>=2,<3' python -m pytest -q -p no:cacheprovider "$here"
