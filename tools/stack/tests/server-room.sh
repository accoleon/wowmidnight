#!/usr/bin/env bash
#
# server-room.sh - `stack.sh up`, `stack.sh new` and `dev-loop.sh --stack` refuse at once, with exit 3 and before they
# change anything, to start a slice worldserver the host or the calling Claude Code session has no room for; `--force`
# and a server that already runs pass. A server belongs to the session that started it.
#
# No daemon, no containers: a fake `docker` lists the running containers and records every call; the stack root is a
# scratch copy of the scripts with the real `tools/` symlinked (as client-setup-on-up.sh), and a fake /proc
# (STACK_PROC_ROOT) says which session, if any, the script runs under.
#
# Usage: tools/stack/tests/server-room.sh
#
set -euo pipefail
export COMPILER=true   # no compile service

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
export STACK_PROC_ROOT="$TMP/proc"
# fp <pid> <ppid> <comm> <start> - a fake process
fp() {
    mkdir -p "$STACK_PROC_ROOT/$1"
    printf '%s\n' "$3" > "$STACK_PROC_ROOT/$1/comm"
    printf '%s (%s) S %s 1 1 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 %s 0 0\n' "$1" "$3" "$2" "$4" > "$STACK_PROC_ROOT/$1/stat"
    printf '%s\0' "$3" > "$STACK_PROC_ROOT/$1/cmdline"
}
fp 200 1 claude 6000
fp 201 1 claude 6100
export -f fp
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
    : > "$FAKE_LOG"; set +e
    # the script keeps the pid of this shell (exec), so its fake parent is the session $SESSION (1: none)
    # shellcheck disable=SC2016  # $$, $0 and $@ belong to the inner shell
    OUT="$(cd "$TMP/repo" && CLAUDE_CODE_SESSION_ID="$SID" timeout 20 bash -c \
        'fp $$ "$0" bash 9; exec "$@"' "$SESSION" "./$script" "$@" 2>&1)"
    RC=$?; set -e
}
SESSION=1 SID=""
as() { SESSION="$1" SID="$2"; } # as <session pid | 1> <session id>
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

# one session's share, in a host with room
echo '{"max_servers": 8, "max_servers_per_session": 2}' > "$TMP/rt/usage/api-credit.json"
for s in m1 m2 o1 s3; do mkdir -p "$TMP/repo/stacks/active/$s/tree/src"; printf 'STACK_NAME=%s\n' "$s" > "$TMP/repo/stacks/active/$s/.env"; done
owner() { sed -n "$2p" "$TMP/rt/usage/servers/$1"; } # owner <slice> <line>
as 200 one;  run "" stack.sh up m1; run "m1" stack.sh up m2; composed || fail "up inside the share did not start"
[ "$(owner m2 1) $(owner m2 3)" = "200 one" ] || fail "up did not record its session"
as 201 two;  run "m1 m2" stack.sh up o1; composed || fail "another session was held to this session's share"
ok "a started server is recorded as the starting session's"
as 200 one;  run "m1 m2 o1" stack.sh up s3
if [ "$RC" != 3 ] || composed; then fail "a third server of one session was not refused"; fi
grep -q "this session's limit is met: it runs 2 of at most 2 .*: m1, m2\." <<<"$OUT" || fail "no reason naming the session's slices"
grep -q "the host's limit" <<<"$OUT" && fail "the host's limit was named although it has room"
ok "a session at its share is refused with its slices named"
run "m1 m2 o1" dev-loop.sh --stack s3; [ "$RC" = 3 ] || fail "dev-loop over the share exited $RC"
run "m1 m2 o1" stack.sh new s4 --no-sweep --from HEAD; [ "$RC" = 3 ] || fail "new over the share exited $RC"
ok "dev-loop and new are held to the share"
as 200 cleared; run "m1 m2 o1" stack.sh up s3; [ "$RC" = 3 ] || fail "a new session id in the same process freed the share"
as 300 one; fp 300 1 claude 8000; run "m1 m2 o1" stack.sh up s3; [ "$RC" = 3 ] || fail "a resumed session (new pid) was not refused"
ok "the share follows the process and the session id"
as 201 two; run "m1 m2 o1" stack.sh up m1; [ "$(owner m1 3)" = one ] || fail "up of a running server changed its owner"
ok "up of a running server keeps its owner"
as 1 ""; run "m1 m2 o1" stack.sh up s3; composed || fail "a shell with no session was held to a share"
[ ! -e "$TMP/rt/usage/servers/s3" ] || fail "a start with no session left a record"
ok "a shell with no Claude session above it has no share and owns nothing"
as 200 one; run "m1 m2 o1" stack.sh up s3 --force; composed || fail "--force did not start over the share"
[ "$(owner s3 1)" = 200 ] || fail "--force did not record the owner"
ok "--force starts over the share and records the owner"

printf 'ALL OK: %d checks\n' "$pass"
