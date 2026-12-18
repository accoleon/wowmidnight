#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# camera-seed.sh - the guard for the recording camera: any roster member can be the camera, whatever
# order the seed and the account move run in.
#
# A seed written under the character's bot account is invisible to the client, which reads the WTF tree
# and the account data rows of the account it logs in with.  This suite runs the REAL `ui-seed`,
# `camera`, `enter-world` and `record start` (copied with the shared lib and tools/client-ui into an
# isolated root) against a fake docker whose mysql keeps the character's account in a file, and proves:
#   1. ui-seed before the move writes the client files and the account data rows under the client's
#      account, and records "<character> <account>";
#   2. after the move the seed is in effect (same account, no mismatch);
#   3. camera runs its steps in order: logout, move (the GM command .character changeaccount), seed,
#      launch, pick, enter-world, self on;
#   3b. camera waits until the character is in the raid instance before .bots logout, and stops with a clear
#      message at the timeout; --view reaches the seeded camera CVars, the default is the party view and an
#      unknown view is refused; camera launches with --character (the carrier's pick, no recorded action);
#   3c. the seed writes latestSplashScreen above every splash id, per character, and nothing client-wide;
#   4. a seed recorded for another account is refused by `record start` (--force records anyway) and
#      warned about by `enter-world`;
#   6. record start clears the meter through `.wth do meterreset` and refuses when sessions remain or the
#      client has no carrier; enter-world fails when the character in world is not the launch --character.
# Offline: no real docker, no client, no stack.
set -uo pipefail

REPO="$(cd "$(dirname "$(readlink -f -- "$0")")/../../.." && pwd)"
CLIENT_SH="${CLIENT_SH:-$REPO/client.sh}"
BASE="${TMPDIR:-/tmp}/camera-seed"
mkdir -p "$BASE" || exit 1
FIX="$(mktemp -d "$BASE/case.XXXXXX")" || exit 1
trap 'rm -rf "$FIX"' EXIT
ROOT="$FIX/root"; BIN="$FIX/bin"; S="$ROOT/stacks/active/fakecam"; SDIR="$S/state"
RET="$S/client/_retail_"
mkdir -p "$ROOT/tools/stack" "$ROOT/tools/observe" "$ROOT/tools/client-ui" "$SDIR" "$BIN" "$RET/WTF" "$RET/Logs"
cp "$CLIENT_SH" "$ROOT/client.sh"; chmod +x "$ROOT/client.sh"
cp "$REPO/tools/stack/lib.sh" "$ROOT/tools/stack/lib.sh"
cp -r "$REPO/tools/client-ui/." "$ROOT/tools/client-ui/"
printf 'SET portal "127.0.0.1"\n' > "$RET/WTF/Config.wtf"
cat > "$S/.env" <<'EOF'
CLIENT_UID=1000
CLIENT_GID=1000
CLIENT_RESOLUTION=1280x720
CLIENT_DIR=./stacks/active/fakecam/client
CLIENT_PREFIX_DIR=./stacks/active/fakecam/client-prefix
CLIENT_STATE_DIR=./stacks/active/fakecam/state
CLIENT_ACCOUNT_ID=1
CLIENT_ACCOUNT_NAME=test@test
CLIENT_ACCOUNT_PASS=test
CLIENT_PORTAL=127.0.0.1
EOF

export LOG="$FIX/calls.log" DBDIR="$FIX/db"
mkdir -p "$DBDIR"; : > "$LOG"
setdb() { printf '%s\n' "$2" > "$DBDIR/$1"; }
setdb acct 47; setdb online 1   # Gortrude: guid 5, on her bot account 47, online as a bot

# fake docker: container checks pass; `exec <db> mysql ... -e SQL` answers from $DBDIR and logs writes;
# `exec -i <db> mysql` logs the piped SQL (the seed's account data rows); everything else is a no-op.
cat > "$BIN/docker" <<'STUB'
#!/usr/bin/env bash
case "${1:-}" in
    inspect) printf 'running\n'; exit 0 ;;
    container|compose|cp) exit 0 ;;
    exec)
        shift; stdin=0; [ "${1:-}" = -i ] && { stdin=1; shift; }
        # client container commands (bash -lc ...) and anything that is not mysql: no-op
        case "$*" in *" mysql "*) ;; *) exit 0 ;; esac
        sql=""; prev=""
        for a in "$@"; do [ "$prev" = -e ] && sql="$a"; prev="$a"; done
        if [ "$stdin" = 1 ] && [ -z "$sql" ]; then sql="$(cat)"; printf 'SQL %s\n' "$sql" >> "$LOG"; exit 0; fi
        acct="$(cat "$DBDIR/acct")"; online="$(cat "$DBDIR/online")"
        case "$sql" in
            *"FROM auth.realmlist"*) printf 'Realm\n' ;;
            *"c.guid, c.name FROM characters.characters"*) printf '%s\t%s#1\t5\tGortrude\n' "$acct" "$acct" ;;
            *"SELECT username FROM auth.account WHERE id = "*) id="${sql##*= }"; printf '%s#1\n' "$id" ;;
            *"SELECT guid, account, online FROM characters"*) printf '5\t%s\t%s\n' "$acct" "$online" ;;
            *"SELECT online FROM characters WHERE guid"*) printf '%s\n' "$online" ;;
            *"SELECT account FROM characters WHERE guid"*) printf '%s\n' "$acct" ;;
            *"SELECT instance_id FROM characters"*) [ -f "$DBDIR/inst" ] && cat "$DBDIR/inst" || printf '0\n' ;;
            *"UPDATE characters SET account="*) printf 'DB %s\n' "$sql" >> "$LOG" ;;
            *"GROUP_CONCAT"*) [ "$acct" = 1 ] && [ -f "$DBDIR/ingame" ] && printf 'Gortrude\n' ;;
            *"COUNT(*)"*) [ "$acct" = 1 ] && [ -f "$DBDIR/ingame" ] && printf '1\n' || printf '0\n' ;;
            *) printf 'DB %s\n' "$sql" >> "$LOG" ;;
        esac
        exit 0 ;;
esac
exit 0
STUB
chmod +x "$BIN/docker"

# fake observe: logs the console line; a logout takes the character offline
cat > "$ROOT/tools/observe/observe" <<'STUB'
#!/usr/bin/env bash
printf 'CONSOLE %s\n' "$*" >> "$LOG"
if [ "$2" = wth ] && [ "$3" = do ]; then
    printf 'req=1 player=%s ok=1\n{"action":"%s","secure":true,"sessions":%s}\n' "$4" "$5" "$(cat "$DBDIR/sessions" 2>/dev/null || echo 0)"
    exit 0
fi
case "$3" in
    .bots\ logout*) printf '0\n' > "$DBDIR/online" ;;
    .character\ changeaccount*) [ -f "$DBDIR/nomove" ] || printf '1\n' > "$DBDIR/acct" ;;
esac
exit 0
STUB
chmod +x "$ROOT/tools/observe/observe"

# fake CLIENT_SELF for `camera`: logs each verb; the REAL ui-seed runs, enter-world puts her in world
cat > "$FIX/self" <<STUB
#!/usr/bin/env bash
printf 'CLIENT %s\n' "\$*" >> "\$LOG"
case "\$2" in
    ui-seed) exec "$ROOT/client.sh" "\$@" ;;
    enter-world) : > "\$DBDIR/ingame" ;;
esac
exit 0
STUB
chmod +x "$FIX/self"

pass=0; fail=0
ok()  { pass=$((pass+1)); printf 'PASS  %s\n' "$1"; }
bad() { fail=$((fail+1)); printf 'FAIL  %s\n' "$1"; }
contains() { case "$2" in *"$1"*) ok "$3" ;; *) bad "$3 (missing: $1)"; printf '      in: %s\n' "$2" ;; esac; }
absent()   { case "$2" in *"$1"*) bad "$3 (unexpected: $1)"; printf '      in: %s\n' "$2" ;; *) ok "$3" ;; esac; }
run_client() { OUT="$(cd "$ROOT" && PATH="$BIN:$PATH" CLIENT_SELF="$FIX/self" ./client.sh "$@" 2>&1)" && RC=0 || RC=$?; }
CHAR="$RET/WTF/Account/1#1/Realm/Gortrude"

echo "--- 1. ui-seed while the character is still on her bot account seeds the client's account ---"
run_client fakecam ui-seed Gortrude
[ "$RC" = 0 ] && ok "ui-seed exits 0" || { bad "ui-seed exit ($RC)"; printf '%s\n' "$OUT"; }
grep -q 'cameraSavedDistance' "$CHAR/config-cache.wtf" 2>/dev/null && ok "the camera CVars are in the client account's WTF tree (Account/1#1)" || bad "no camera CVars under Account/1#1"
[ ! -e "$RET/WTF/Account/47#1" ] && ok "nothing is written under the bot account's tree" || bad "a tree was written for the bot account"
grep -q 'account_data (accountId, type, time, data) VALUES (1, 13' "$LOG" && ok "the server-side Edit Mode row is keyed by the client's account" || bad "account_data row not keyed by account 1"
grep -q 'WHERE accountId = 1 AND type = 1' "$LOG" && ok "and so are the account CVar rows" || bad "account CVar rows not keyed by account 1"
[ "$(cat "$SDIR/ui-seed")" = "Gortrude 1" ] && ok "the seed record holds the name and the account" || bad "seed record is '$(cat "$SDIR/ui-seed")'"

echo "--- 2. after the account move the seed is still in effect ---"
setdb acct 1; setdb online 0; : > "$DBDIR/ingame"
printf 'harness=off\nmods=Interface\npick=Gortrude\n' > "$SDIR/launch-mode"
run_client fakecam enter-world --wait 1
absent "seeded for" "$OUT" "enter-world raises no seed warning"
run_client fakecam record start --fps 30
absent "seeded for" "$OUT" "record start finds no account mismatch"
rm -f "$DBDIR/ingame"

echo "--- 3. camera runs its steps in order ---"
setdb acct 47; setdb online 1; : > "$LOG"; rm -rf "$RET/WTF/Account"; : > "$SDIR/ui-seed"
run_client fakecam camera Gortrude --wait 1 --instance-wait 0
[ "$RC" = 0 ] && ok "camera exits 0" || { bad "camera exit ($RC)"; printf '%s\n' "$OUT"; }
order="$(grep -oE 'CONSOLE [^ ]+ console \.bots logout|CONSOLE [^ ]+ console \.character changeaccount Gortrude 1#1|SQL REPLACE INTO characters.account_data|CLIENT fakecam (launch|screen|enter-world)|CONSOLE [^ ]+ console \.bots self on' "$LOG" | sed -E 's/CONSOLE [^ ]+ console //; s/ fakecam//' | tr '\n' '|')"
want='.bots logout|.character changeaccount Gortrude 1#1|SQL REPLACE INTO characters.account_data|CLIENT launch|CLIENT screen|CLIENT enter-world|.bots self on|'
[ "$order" = "$want" ] && ok "logout, move, seed, launch, list, enter-world, self on" || { bad "order was: $order"; }
grep -q 'cameraSavedDistance' "$CHAR/config-cache.wtf" && ok "the seed landed under the client's account" || bad "no seed under Account/1#1"

grep -q 'CLIENT fakecam launch --no-harness --character Gortrude' "$LOG" && ok "camera launches with --character (the carrier picks her)" || bad "camera did not launch with --character"
absent "client-actions" "$(cat "$LOG")" "and runs no recorded pick action"

echo "--- 3b. camera waits for the raid instance, takes --view, and checks the move ---"
setdb acct 47; setdb online 1; : > "$LOG"; rm -f "$DBDIR/inst"
run_client fakecam camera Gortrude --wait 1 --instance-wait 2
[ "$RC" != 0 ] && ok "camera stops when the character never enters an instance" || bad "camera went on without an instance"
contains "is not in an instance map after 2s" "$OUT" "with a clear message"
absent "bots logout" "$(cat "$LOG")" "and no logout was sent"
printf '1234\n' > "$DBDIR/inst"; : > "$LOG"; rm -rf "$RET/WTF/Account"
CAMERA_INSTANCE_SETTLE=0 run_client fakecam camera Gortrude --wait 1 --instance-wait 5 --view raid
[ "$RC" = 0 ] && ok "camera goes on once the character row has an instance id" || { bad "camera exit ($RC)"; printf '%s\n' "$OUT"; }
grep -q 'CLIENT fakecam ui-seed --view raid Gortrude' "$LOG" && ok "camera passes --view to ui-seed" || bad "no --view in the ui-seed call"
grep -q 'cameraSavedPitch "55"' "$CHAR/config-cache.wtf" && ok "the client file holds the raid view's pitch 55" || bad "pitch 55 not in the client file"
[ "$(grep -c '^SET cameraSavedPitch ' "$CHAR/config-cache.wtf")" = 1 ] && ok "and one pitch line" || bad "more than one cameraSavedPitch line"
grep -q 'cameraSavedPitch \\\\*"*55' "$LOG" || grep -q "SET cameraSavedPitch 55\|cameraSavedPitch \"55\"" "$LOG" && ok "and the account data row" || bad "pitch 55 not in the account data row"
rm -f "$DBDIR/inst"
setdb acct 47; setdb online 1; : > "$LOG"; : > "$DBDIR/nomove"
run_client fakecam camera Gortrude --wait 1 --instance-wait 0
[ "$RC" != 0 ] && contains "the account move failed" "$OUT" "a move that did not take stops camera" || bad "camera ignored a failed move"
rm -f "$DBDIR/nomove"
: > "$LOG"
OUT="$("$ROOT/tools/client-ui/seed" "$RET/WTF" --files-only 1#1 Realm Gortrude 2>&1)" || true
grep -q 'cameraSavedPitch "23"' "$CHAR/config-cache.wtf" && ok "the default seed is the party view (pitch 23)" || bad "default pitch changed"
OUT="$("$ROOT/tools/client-ui/seed" --view nosuch "$RET/WTF" --files-only 1#1 Realm Gortrude 2>&1)" && RC=0 || RC=$?
[ "$RC" != 0 ] && contains "no view 'nosuch'" "$OUT" "an unknown view is refused, naming the views" || bad "an unknown view was accepted"

echo "--- 3c. the seed writes latestSplashScreen per character, nothing client-wide ---"
grep -q 'SET latestSplashScreen "9999"' "$CHAR/config-cache.wtf" && ok "the character's config-cache holds latestSplashScreen 9999" || bad "no latestSplashScreen 9999 in the character's config-cache"
absent "splashScreen" "$(cat "$RET/WTF/Config.wtf")" "Config.wtf carries no splash CVar"
grep -q 'SET portal' "$RET/WTF/Config.wtf" && ok "and keeps its other lines" || bad "Config.wtf lost its portal line"
grep -q '^local WTH_PICK_NAME = ""$' "$REPO/tools/client-testing/secure/WthSecure.lua" && ok "the carrier holds the pick line launch --character rewrites" || bad "no 'local WTH_PICK_NAME = \"\"' line in WthSecure.lua"

echo "--- 4. camera skips the move for a character already on the client's account ---"
setdb acct 1; setdb online 0; : > "$LOG"
run_client fakecam camera Gortrude --wait 1
absent "bots logout" "$(cat "$LOG")" "no logout"
absent "UPDATE characters SET account" "$(cat "$LOG")" "no move"
contains "self on" "$(cat "$LOG")" "and the character is handed to the bot AI"

echo "--- 5. a seed recorded for another account is refused / warned ---"
printf 'Gortrude 47\n' > "$SDIR/ui-seed"; : > "$DBDIR/ingame"
run_client fakecam record start --fps 30
[ "$RC" != 0 ] && ok "record start refuses" || bad "record start did not refuse"
contains "seeded for Gortrude under game account 47" "$OUT" "naming the seeded and the client account"
run_client fakecam record start --fps 30 --force
contains "(--force)" "$OUT" "--force goes past it with a warning"
run_client fakecam enter-world --wait 1
contains "WARNING: the recording UI was seeded for Gortrude under game account 47" "$OUT" "enter-world warns"
printf 'Gortrude\n' > "$SDIR/ui-seed"
run_client fakecam record start --fps 30
absent "seeded for" "$OUT" "a name-only record (older seed) skips the account check"

echo "--- 6. record start clears the meter; enter-world checks the picked character ---"
printf 'Gortrude 1\n' > "$SDIR/ui-seed"; setdb acct 1; : > "$DBDIR/ingame"; : > "$LOG"
printf 'harness=off\nmods=Interface\npick=Gortrude\n' > "$SDIR/launch-mode"
run_client fakecam record start --fps 30
grep -q 'CONSOLE fakecam wth do Gortrude meterreset' "$LOG" && ok "record start sends .wth do meterreset to the character in world" || bad "no meterreset sent"
contains "sessions cleared for Gortrude" "$OUT" "and reports the meter empty"
setdb sessions 3
run_client fakecam record start --fps 30
[ "$RC" != 0 ] && contains "still holds 3 session(s)" "$OUT" "sessions left after the reset stop record start" || bad "record start went on with 3 sessions"
setdb sessions 0
printf 'harness=off\nmods=Disable\npick=\n' > "$SDIR/launch-mode"
run_client fakecam record start --fps 30
[ "$RC" != 0 ] && contains "without the secure carrier" "$OUT" "a client without the carrier is refused" || bad "record start went on without the carrier"
run_client fakecam record start --fps 30 --force
contains "are not cleared (--force)" "$OUT" "--force records anyway with a warning"
printf 'harness=off\nmods=Interface\npick=Rayna\n' > "$SDIR/launch-mode"
run_client fakecam enter-world --wait 1
[ "$RC" != 0 ] && contains "not Rayna (launch --character Rayna)" "$OUT" "enter-world fails when another character is in world" || bad "enter-world accepted the wrong character"
printf 'harness=off\nmods=Interface\npick=Gortrude\n' > "$SDIR/launch-mode"
run_client fakecam enter-world --wait 1
[ "$RC" = 0 ] && ok "and passes for the picked one" || { bad "enter-world exit ($RC) for the picked character"; printf '%s\n' "$OUT"; }

echo
echo "=== $pass passed, $fail failed (fixture $FIX) ==="
[ "$fail" = 0 ] || exit 1
