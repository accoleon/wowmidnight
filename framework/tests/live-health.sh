#!/usr/bin/env bash
# Offline unit test for framework/lib/live-health.mjs (item 490): restart detection, the level-prefix
# matcher, the committed allowlist, and the watch verdict on fake `run`/readiness/clock. No docker, no stack.
set -uo pipefail
REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../.." && pwd)"
BUN="$(command -v bun 2>/dev/null || true)"
[ -n "$BUN" ] || BUN="${BUN_INSTALL:-$HOME/.bun}/bin/bun"
TMP="$(mktemp -d "${TMPDIR:-/tmp}/live-health.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
exec "$BUN" "$REPO/framework/tests/live-health.test.mjs" "$REPO" "$TMP"
