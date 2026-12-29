#!/usr/bin/env bash
#
# install-git-hooks.sh — point this repo's git hooks at the tracked `.githooks/` directory.
#
# The hook is committed (`.githooks/pre-commit` → `./check.sh --quiet --staged`); this only sets the repo-local
# `core.hooksPath` to it and makes sure it is executable. Re-run after a clone; nothing else is touched.
#
# Usage: tools/tests/install-git-hooks.sh
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"

[ -f "$ROOT/.githooks/pre-commit" ] || { printf 'error: missing %s/.githooks/pre-commit\n' "$ROOT" >&2; exit 1; }
chmod +x "$ROOT/.githooks/pre-commit"
git -C "$ROOT" config core.hooksPath .githooks
printf 'core.hooksPath = %s (.githooks/pre-commit -> ./check.sh --quiet --staged)\n' "$(git -C "$ROOT" config core.hooksPath)"
