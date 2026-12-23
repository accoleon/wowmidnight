#!/usr/bin/env bash
# publish offline tests: scratch repositories, a temp HOME, a stub gitleaks, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider "$here"
