#!/usr/bin/env bash
# capacity offline tests: fake observe / stack.sh / docker over a scratch slice root; no stack, no model.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with pytest-xdist --with click --with plumbum python -m pytest -q -p no:cacheprovider -n 8 "$here"
