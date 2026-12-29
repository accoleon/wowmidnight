#!/usr/bin/env bash
# guide-compiler offline tests: every test_*.py here, each file in one worker; needs uv.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with 'pytest>=8,<10' --with 'hypothesis>=6,<7' --with pytest-xdist --with click python -m pytest -q -p no:cacheprovider -n 8 --dist loadfile "$here" "$@"
