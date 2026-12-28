#!/usr/bin/env bash
#
# server-room.sh - `stack.sh up`, `stack.sh new` and `dev-loop.sh --stack` refuse at once, with exit 3 and before they
# change anything, to start a slice worldserver the host has no room for; `--force` and a server that already runs pass.
#
# No daemon, no containers: a fake `docker` lists the running containers and records every call; the stack root is a
# scratch copy of the scripts with the real `tools/` symlinked (as client-setup-on-up.sh).
#
# Usage: tools/stack/tests/server-room.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin" "$TMP/rt/usage" "$TMP/repo/stacks/active/s1" "$TMP/repo/stacks/db-template/mysql"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_LOG"
case "$*" in "ps --no-trunc"*) echo "id0 wowmidnight-worldserver"; for s in $FAKE_RUNNING; do echo "id-$s wow-$s-worldserver"; done; exit 0 ;; esac
case "$*" in *Health*) echo healthy ;; *StartedAt*) echo 2026-01-01T00:00:00Z ;; logs*) echo "World initialized" ;; esac
exit 0
FAKE
chmod +x "$TMP/bin/docker"
export PATH="$TMP/bin:$PATH" FAKE_LOG="$TMP/docker.log" RUNTIME_ROOT="$TMP/rt"
echo '{"max_servers": 2}' > "$TMP/rt/usage/api-credit.json"
cp "$REAL/stack.sh" "$REAL/dev-loop.sh" "$TMP/repo/"
ln -s "$REAL/tools" "$TMP/repo/tools"
git init -q "$TMP/repo/trinitycore"
git -C "$TMP/repo/trinitycore" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
mkdir -p "$TMP/repo/stacks/active/s1/tree/src"
printf 'STACK_NAME=s1\n' > "$TMP/repo/stacks/active/s1/.env"

pass=0
fail() { printf 'FAIL  %s\n%s\n' "$1" "$OUT"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }
run() { # run <running slices> <script> <args...> -> OUT, RC
    local script="$2"; export FAKE_RUNNING="$1"; shift 2
    : > "$FAKE_LOG"; set +e; OUT="$(cd "$TMP/repo" && timeout 20 "./$script" "$@" 2>&1)"; RC=$?; set -e
}
composed() { grep -q "^compose.* up -d" "$FAKE_LOG"; }
refused() { # refused <what>
    [ "$RC" = 3 ] || fail "$1 exited $RC, not 3"
    grep -q "no room to start the worldserver of .* cap 2, room 0" <<<"$OUT" || fail "$1 gave no reason"
    ! composed || fail "$1 started containers"
    ok "$1 is refused with the reason"
}

run "a b" stack.sh up s1; refused "up without room"
run "a b" stack.sh new s2 --no-sweep --from HEAD; refused "new without room"
[ ! -e "$TMP/repo/stacks/active/s2" ] || fail "a refused new left a stack directory"
run "a b" dev-loop.sh --stack s1; refused "a dev-loop cycle that would start the server"
grep -q "builder" "$FAKE_LOG" && fail "the refused cycle touched the builder"

run "a b" stack.sh up s1 --force; composed || fail "up --force did not start"
ok "up --force starts over the limit"
run "a" stack.sh up s1; composed || fail "up with room did not start"
ok "up with room starts"
run "a s1" stack.sh up s1; composed || fail "up of a running server was refused"
ok "up of a server that already runs passes"
run "a b" stack.sh up s1 --frce; if [ "$RC" != 1 ] || composed; then fail "an unknown option started the stack"; fi
ok "an unknown option is an error"
run "a b" stack.sh new s2 --no-sweep --from HEAD --no-start
[ "$RC" != 3 ] || fail "new --no-start was refused"
ok "new --no-start starts nothing and is not refused"

printf 'ALL OK: %d checks\n' "$pass"
