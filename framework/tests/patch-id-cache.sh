#!/usr/bin/env bash
# Offline unit test for the patch-id cache behind the integration gate (item 536 F1). Fake repo only.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/patch-id-cache.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
exec "$BUN" "$REPO/framework/tests/patch-id-cache.test.mjs" "$REPO" "$TMP"
