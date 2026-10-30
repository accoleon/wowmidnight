#!/usr/bin/env bash
# leveling offline tests: fake observe, six synthetic bots, oracle scripts over the CLI's dump.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest python -m pytest -q -p no:cacheprovider "$here"
