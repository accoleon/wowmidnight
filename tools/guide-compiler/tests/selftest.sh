#!/usr/bin/env bash
# guide-compiler offline tests (LibRover parser, zone resolution, inheritance, markup, SQL emitter, step conditions); needs uv with a warm or networked cache once.
set -euo pipefail
here="$(dirname "$0")"
uv run --quiet --script "$here/test_item505.py" "$@"
uv run --quiet --script "$here/test_item505_starters.py" "$@"
uv run --quiet --script "$here/test_item508_typings.py" "$@"
uv run --quiet --script "$here/test_item508.py" "$@"
uv run --quiet --script "$here/test_item684.py" "$@"
uv run --quiet --script "$here/test_item757.py" "$@"
uv run --quiet --script "$here/test_item777.py" "$@"
uv run --quiet --script "$here/test_item780.py" "$@"
uv run --quiet --script "$here/test_item762.py" "$@"
uv run --quiet --script "$here/test_item484.py" "$@"
uv run --quiet --script "$here/test_item799.py" "$@"
uv run --quiet --script "$here/test_item804.py" "$@"
uv run --quiet --script "$here/test_item796.py" "$@"
uv run --quiet --script "$here/test_item854.py" "$@"
exec uv run --quiet --script "$here/test_item746.py" "$@"
