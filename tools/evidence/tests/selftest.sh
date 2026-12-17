#!/usr/bin/env bash
# evidence offline tests: temp checkout + runtime root, a fake roadmap, no network, nothing outside $TMPDIR.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click python -m pytest -q -p no:cacheprovider "$here"
