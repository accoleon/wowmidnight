#!/usr/bin/env bash
#
# dev-loop-boss-event.sh - dev-loop.sh's boss_event_note: after a slice build it checks the tree's
# bot_boss_event_cast SQL, prints the one regenerate command on stderr when it is stale, and never fails.
#
# No daemon, no build, no real compiler: dev-loop.sh is SOURCED, BOSS_EVENT_COMPILER is a fake that exits
# with $FAKE_RC, `uv` is a stub, and the source tree is a scratch directory.
#
# Usage: tools/stack/tests/dev-loop-boss-event.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin" "$TMP/tree/src/server/scripts" "$TMP/tree/sql/updates/characters/master"
printf '#!/bin/sh\nexit 0\n' > "$TMP/bin/uv"
# shellcheck disable=SC2016  # the fake script expands $FAKE_RC itself
printf '#!/bin/sh\nexit "${FAKE_RC:-0}"\n' > "$TMP/compiler"
chmod +x "$TMP/bin/uv" "$TMP/compiler"
SQL="2026_01_01_00_characters_bot_boss_event_cast.sql"
touch "$TMP/tree/sql/updates/characters/master/$SQL"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

# note - run boss_event_note in a subshell with STACK=$1 and the fake compiler's exit code $2 -> ERR, RC
note() {
    set +e
    PATH="$TMP/bin:$PATH" SRC="$TMP/tree" BOSS_EVENT_COMPILER="$TMP/compiler" FAKE_RC="$2" \
        bash -c 'root="$1"; stack="$2"; set --; source "$root/dev-loop.sh"; STACK="$stack"; SRC="$SRC"; boss_event_note' \
        _ "$REAL" "$1" 2>"$TMP/err" >/dev/null
    RC=$?; set -e
    ERR="$(cat "$TMP/err")"
}

note probe 1
[ "$RC" = 0 ] || fail "a stale file failed the build step (rc $RC): $ERR"
ok "a stale file does not fail"
printf '%s' "$ERR" | grep -q "cd $TMP/tree && $TMP/compiler --scripts src/server/scripts --sql sql/updates/characters/master/$SQL" \
    || fail "no regenerate command: $ERR"
ok "a stale file prints the regenerate command"

note probe 0
[ "$RC" = 0 ] && [ -z "$ERR" ] || fail "a current file printed something (rc $RC): $ERR"
ok "a current file is silent"

note probe 2
[ "$RC" = 0 ] && [ -z "$ERR" ] || fail "a compiler error printed something (rc $RC): $ERR"
ok "a compiler that cannot run is silent and does not fail"

note "" 1
[ "$RC" = 0 ] && [ -z "$ERR" ] || fail "the live loop (no STACK) checked the tree (rc $RC): $ERR"
ok "the live loop does not check"

printf '\ndev-loop-boss-event: %d assertions passed\n' "$pass"
