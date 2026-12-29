#!/usr/bin/env bash
#
# slice-deploy-rev.sh - what a slice runs, from dev-loop.sh and `stack.sh up`:
#   * a failed build exits non-zero, deploys nothing and restarts nothing;
#   * a build that differs is put into stacks/active/<name>/server by a rename and its server is restarted, one that
#     does not is left alone; changed sql/ and --force restart too; --no-restart leaves the restart for the next cycle;
#   * a binary with a missing library, or an updater that reads another tree's sql/, stops the cycle;
#   * a container that does not mount server/ yet is recreated; ensure_slice_server fills server/ before compose runs;
#   * the running revision must be the tree's HEAD.
#
# No daemon and no compiler: a fake `docker` answers from files in $FAKE and logs every call, a fake COMPILER publishes
# $FAKE/out. dev-loop.sh runs from a scratch root whose tools/ is the real one.
#
# Usage: tools/stack/tests/slice-deploy-rev.sh
#
# shellcheck disable=SC2015  # `fail` exits, so nothing runs after it
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export FAKE="$TMP/fake" RUNTIME_ROOT="$TMP/rt"
R="$TMP/repo"; S="$R/stacks/active/p1"; OUTDIR="$RUNTIME_ROOT/compile/p1/out"
mkdir -p "$TMP/bin" "$FAKE" "$S/tree/src" "$S/tree/sql" "$S/tree/cmake" "$OUTDIR/bin" "$OUTDIR/lib"

cat > "$TMP/bin/docker" <<'FAKE_DOCKER'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE/calls"
case "${1:-}" in
    container) [ ! -e "$FAKE/missing-${3:-}" ]; exit $? ;;
    inspect)
        case "$*" in
            */usr/local/bin/*) cat "$FAKE/mounted" 2>/dev/null ;;
            */project/sql*) cat "$FAKE/sqlmount" ;;
            *StartedAt*) echo 2026-01-01T00:00:00Z ;;
        esac
        exit 0 ;;
    logs) echo "World initialized"; echo "Added realm" ;;
    run) if [ -e "$FAKE/ldd-fail" ]; then echo 'libx.so => not found'; else echo 'libc.so.6 => /lib/libc.so.6'; fi ;;
    create) echo image-container ;;
    cp) printf 'image %s\n' "${2##*/}" > "$3" ;;
    exec) [ -s "$FAKE/rev" ] || exit 1
        printf 'TrinityCore rev. %s 2026-10-07 07:59:04 -0700 (slice/probe branch) (Linux)\n' "$(cat "$FAKE/rev")" ;;
esac
exit 0
FAKE_DOCKER
cat > "$TMP/compiler" <<'FAKE_COMPILER'
#!/usr/bin/env bash
echo "compiler $*" >> "$FAKE/calls"
[ ! -e "$FAKE/build-fail" ] || { echo 'error: unused variable'; exit 1; }
[ ! -e "$FAKE/edit" ] || { sleep 0.05; touch "$(cat "$FAKE/edit")"; }
FAKE_COMPILER
chmod +x "$TMP/bin/docker" "$TMP/compiler"
export PATH="$TMP/bin:$PATH" COMPILER="$TMP/compiler" BOSS_EVENT_COMPILER=/nonexistent

pass=0
fail() { printf 'FAIL  %s\n%s\n' "$1" "${OUT:-}"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

cp "$REAL/dev-loop.sh" "$R/"
ln -s "$REAL/tools" "$R/tools"
printf 'STACK_NAME=p1\n' > "$S/.env"
touch "$S/tree/CMakeLists.txt"
git -C "$S/tree" init -q -b probe
git -C "$S/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
HEAD_REV="$(git -C "$S/tree" rev-parse HEAD | cut -c1-12)"
echo "$HEAD_REV" > "$FAKE/rev"; echo "$S/server/bin/x" > "$FAKE/mounted"; echo "$S/tree/sql" > "$FAKE/sqlmount"
built() { rm -f "$OUTDIR"/bin/*; printf '%s\n' "$1" > "$OUTDIR/bin/worldserver"; echo "${2:-bnet}" > "$OUTDIR/bin/bnetserver"; echo lib > "$OUTDIR/lib/libopenssl_ed25519.so"; }
dl() { # dl <options> -> OUT, RC, $FAKE/calls
    : > "$FAKE/calls"; set +e
    OUT="$(cd "$R" && ./dev-loop.sh --stack p1 "$@" 2>&1)"; RC=$?; set -e
}
restarted() { grep -q "^restart wow-p1-$1$" "$FAKE/calls"; }
settle() { find "$S/tree" -exec touch -d '1 minute ago' {} +; }   # nothing looks edited
settle

built one
touch "$FAKE/build-fail"; dl; rm "$FAKE/build-fail"
[ "$RC" = 1 ] && grep -q 'build failed - nothing deployed' <<<"$OUT" || fail "a failed build: rc $RC"
[ ! -e "$S/server" ] && ! restarted worldserver && [ ! -e "$S/.dev-loop-stamp" ] || fail "a failed build deployed, restarted or stamped"
ok "a failed build exits 1 and changes nothing"

touch "$FAKE/ldd-fail"; dl; rm "$FAKE/ldd-fail"
[ "$RC" = 1 ] && grep -q 'libx.so => not found' <<<"$OUT" && [ ! -e "$S/server/bin/worldserver" ] || fail "a missing library: rc $RC"
ok "a binary with a missing library is not deployed"

touch "$FAKE/missing-wow-p1-bnetserver"
dl
[ "$RC" = 0 ] && [ "$(cat "$S/server/bin/worldserver")" = one ] && restarted worldserver || fail "a new build: rc $RC"
! restarted bnetserver || fail "a server without a container was restarted"
ok "a new build is deployed and the worldserver restarted"
rm "$FAKE/missing-wow-p1-bnetserver"
dl
[ "$RC" = 0 ] && ! grep -q '^restart\|^run' "$FAKE/calls" && grep -q 'nothing to deploy' <<<"$OUT" || fail "an equal build: rc $RC"
ok "an equal build restarts nothing"
dl --force; restarted worldserver || fail "--force did not restart"
ok "--force restarts"

exec 7< "$S/server/bin/worldserver"
built two other; dl
[ "$(cat <&7)" = one ] && [ "$(cat "$S/server/bin/worldserver")" = two ] || fail "the running server's file was written to"
restarted worldserver && restarted bnetserver || fail "both changed servers restart"
ok "a deploy leaves the running server its own file"

built three other; dl --no-restart
[ "$RC" = 0 ] && ! grep -q '^restart' "$FAKE/calls" && grep -q 'running revision not checked' <<<"$OUT" || fail "--no-restart: rc $RC"
dl; restarted worldserver && ! restarted bnetserver || fail "the restart left over by --no-restart did not follow"
ok "--no-restart leaves the restart to the next cycle"

touch "$S/tree/sql/x.sql"; dl; restarted worldserver || fail "changed sql/ did not restart"
dl; ! restarted worldserver || fail "unchanged sql/ restarted"
ok "changed sql/ restarts the worldserver once"
echo "$S/tree/sql/during.sql" > "$FAKE/edit"; dl; rm "$FAKE/edit"
dl; restarted worldserver || fail "an edit made during a cycle was lost"
ok "an edit made during a cycle is seen by the next"

echo /elsewhere > "$FAKE/sqlmount"; dl --force
[ "$RC" = 1 ] && ! grep -q '^restart' "$FAKE/calls" && grep -q "its updater would skip" <<<"$OUT" || fail "another tree's sql/: rc $RC"
dl --sql; [ "$RC" = 1 ] || fail "--sql with another tree's sql/: rc $RC"
echo "$S/tree/sql" > "$FAKE/sqlmount"
ok "an updater that reads another tree's sql/ stops the restart"
dl --sql; [ "$RC" = 0 ] && restarted worldserver && ! grep -q '^compiler' "$FAKE/calls" || fail "--sql: rc $RC"
ok "--sql restarts without a build"

: > "$FAKE/mounted"; dl --force
[ "$RC" = 0 ] && grep -q '^compose .* up -d worldserver' "$FAKE/calls" && ! restarted worldserver || fail "an unmounted container: rc $RC $(cat "$FAKE/calls")"
echo x > "$FAKE/mounted"
ok "a container without the mounts is recreated"

echo "${HEAD_REV}+" > "$FAKE/rev"; dl; [ "$RC" = 0 ] || fail "HEAD+ exited $RC"
echo 6b619e7a9030 > "$FAKE/rev"; dl
[ "$RC" = 1 ] && grep -q "revision 6b619e7a9030 but its tree HEAD is $HEAD_REV" <<<"$OUT" || fail "another revision: rc $RC"
ok "the running revision must be HEAD or HEAD+"
OUT="$(cd "$R" && ./dev-loop.sh 2>&1)" && fail "no --stack was accepted"
grep -q 'merge queue' <<<"$OUT" || fail "no reason without --stack"
ok "without --stack it refuses"

# --- ensure_slice_server ----------------------------------------------------------------------
ensure() { ROOT="$R" STACKS="$R/stacks" ACTIVE="$R/stacks/active" bash -euc "source '$REAL/tools/stack/lib.sh'; ensure_slice_server p1"; }
: > "$FAKE/calls"; ensure; [ ! -s "$FAKE/calls" ] || fail "a filled server/ was touched"
rm -r "$S/server"; mkdir "$S/deploy"; echo old > "$S/deploy/worldserver"; ensure
[ "$(cat "$S/server/bin/worldserver") $(cat "$S/server/bin/bnetserver")" = "old image bnetserver" ] || fail "server/ was filled with $(cat "$S"/server/bin/*)"
[ -f "$S/server/lib/libopenssl_ed25519.so" ] && grep -q '^rm image-container' "$FAKE/calls" || fail "the library or the clean-up is missing"
ok "a missing server file comes from the slice's old deploy/, else from the image"

printf '\nslice-deploy-rev: %d assertions passed\n' "$pass"
