#!/usr/bin/env bash
# Offline unit test for the guards' memo of passed content checks. Fake repo only.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/guard-memo.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
exec "$BUN" "$REPO/framework/tests/guard-memo.test.mjs" "$REPO" "$TMP"
