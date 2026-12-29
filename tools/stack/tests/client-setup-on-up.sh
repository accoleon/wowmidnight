#!/usr/bin/env bash
#
# client-setup-on-up.sh - `stack.sh up` runs the client setup (auth realmlist repoint, bnetserver
# restart, CLIENT_ACCOUNT_ID in .env) for a client stack that has not had it: one made by
# `stack.sh new --with-client --no-start`, which returns before that setup. Without it the slice's
# client is handed the template's live realm address and is disconnected at login.
#
# No daemon, no containers: a fake `docker` answers the calls `up` makes and records them, and the
# stack root is a scratch copy of stack.sh with the real `tools/` symlinked (as slice-rev-guard.sh).
#
# Usage: tools/stack/tests/client-setup-on-up.sh
#
set -euo pipefail
export COMPILER=true   # no compile service

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_LOG"
case "${1:-}" in
    inspect)   case "$*" in *Health*) echo healthy ;; *StartedAt*) echo 2026-01-01T00:00:00Z ;; esac ;;
    logs)      echo "World initialized" ;;
    exec)
        case "$*" in
            *"worldserver --version"*) printf 'TrinityCore rev. %s 2026-10-07 (slice/probe branch)\n' "$FAKE_REV" ;;
            *"UPDATE realmlist"*)      echo "$FAKE_REALM" ;;
            *battlenet_accounts*)      echo "$FAKE_ACCT" ;;
        esac ;;
esac
exit 0
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"
export FAKE_LOG="$TMP/docker.log" FAKE_REALM="127.0.0.1:8185" FAKE_ACCT=7
export RUNTIME_ROOT="$TMP/rt"    # `up` records the server's owner there

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/stacks/client-template"
printf 'fixed\n' > "$TMP/repo/stacks/client-template/machine-id"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

mkstack() { # mkstack <name> <profiles> - a stack as `new --no-start` leaves it, at a real git HEAD
    local d="$TMP/repo/stacks/active/$1"
    mkdir -p "$d/tree" "$d/stage"
    printf 'STACK_NAME=%s\nCOMPOSE_PROFILES=%s\n' "$1" "$2" > "$d/.env"
    git -C "$d/tree" init -q -b probe
    git -C "$d/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
    FAKE_REV="$(git -C "$d/tree" rev-parse HEAD | cut -c1-12)"; export FAKE_REV
}
run() { : > "$FAKE_LOG"; set +e; OUT="$("$TMP/repo/stack.sh" up "$1" 2>&1)"; RC=$?; set -e; }

# 1. a client stack with no client setup: up repoints the realm, restarts bnetserver, records the account
mkstack c1 bnetserver,client
run c1
[ "$RC" = 0 ] || fail "up exited $RC: $OUT"
grep -q "UPDATE realmlist SET address='127.0.0.1'" "$FAKE_LOG" || fail "no realmlist repoint: $(cat "$FAKE_LOG")"
grep -q "restart bnetserver" "$FAKE_LOG" || fail "no bnetserver restart: $(cat "$FAKE_LOG")"
grep -qx 'CLIENT_ACCOUNT_ID=7' "$TMP/repo/stacks/active/c1/.env" || fail "no CLIENT_ACCOUNT_ID=7 in .env"
ok "up runs the client setup a --no-start client stack skipped"

# 2. the second up: the setup already ran, so no repoint and no bnetserver restart
run c1
[ "$RC" = 0 ] || fail "second up exited $RC: $OUT"
grep -q "UPDATE realmlist" "$FAKE_LOG" && fail "second up repointed again"
grep -q "restart bnetserver" "$FAKE_LOG" && fail "second up restarted bnetserver again"
[ "$(grep -c '^CLIENT_ACCOUNT_ID=' "$TMP/repo/stacks/active/c1/.env")" = 1 ] || fail "CLIENT_ACCOUNT_ID duplicated"
ok "a client stack whose setup ran is left alone"

# 3. a stack without the client profile never gets the setup
mkstack s1 ""
run s1
[ "$RC" = 0 ] || fail "up of a plain stack exited $RC: $OUT"
grep -q "UPDATE realmlist" "$FAKE_LOG" && fail "a stack without a client was repointed"
grep -q '^CLIENT_ACCOUNT_ID=' "$TMP/repo/stacks/active/s1/.env" && fail "a stack without a client got CLIENT_ACCOUNT_ID"
ok "a stack without a client is not touched"

# 4. the repoint does not read back: up refuses instead of handing the client the live realm
mkstack c2 bnetserver,client
FAKE_REALM="192.168.1.120:8085" run c2
[ "$RC" != 0 ] || fail "up passed with the live realm address: $OUT"
printf '%s' "$OUT" | grep -q "auth realmlist is '192.168.1.120:8085'" || fail "did not name the address: $OUT"
grep -q '^CLIENT_ACCOUNT_ID=' "$TMP/repo/stacks/active/c2/.env" && fail "a failed repoint was marked done"
ok "a repoint that does not read back fails up and stays pending"

printf 'ALL OK: %d checks\n' "$pass"
