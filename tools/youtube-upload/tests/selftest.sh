#!/usr/bin/env bash
# youtube-upload offline tests: fake googleapiclient service objects, temp HOME, no network.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
exec uv run --quiet --with pytest --with click --with google-api-python-client --with google-auth \
    --with google-auth-oauthlib python -m pytest -q -p no:cacheprovider "$here"
