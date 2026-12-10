#!/usr/bin/env bash
#
# slice-deploy-rev.sh - a slice's running worldserver equals its tree's HEAD after `stack.sh up` and
# after `dev-loop.sh --stack`:
#   * restore_slice_deploy (stack.sh up) copies deploy/<bin> into a container recreated from the
#     image and restarts it; it copies nothing when deploy/<bin> is missing or already in place;
#   * verify_running_rev (dev-loop) passes on HEAD and HEAD+, fails on another revision, and says it
#     skipped the check under --no-restart;
#   * the plain run's no-op exit is not taken while the running revision differs from HEAD.
#
# No daemon: a fake `docker` answers from files in $FAKE (container md5, version banner) and logs
# every cp/restart. dev-loop.sh is sourced from a scratch root whose tools/ is the real one.
#
# Usage: tools/stack/tests/slice-deploy-rev.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export FAKE="$TMP/fake"
mkdir -p "$TMP/bin" "$FAKE"

cat > "$TMP/bin/docker" <<'FAKE_DOCKER'
#!/usr/bin/env bash
case "${1:-}" in
    container) [ "${2:-}" = inspect ] && [ ! -e "$FAKE/missing-${3:-}" ]; exit $? ;;
    exec)
        ctr="$2"; shift 2
        case "$1" in
            md5sum) [ -f "$FAKE/md5-$ctr" ] && printf '%s  %s\n' "$(cat "$FAKE/md5-$ctr")" "$2"; exit 0 ;;
            ldd) if [ -e "$FAKE/ldd-fail" ]; then echo 'libx.so => not found'; exit 0; fi
                 echo 'libc.so.6 => /lib/libc.so.6'; exit 0 ;;
            /usr/local/bin/worldserver)
                [ -s "$FAKE/rev" ] || exit 1
                printf 'TrinityCore rev. %s 2026-10-07 07:59:04 -0700 (slice/probe branch) (Linux, x86_64, Release, Static)\n' "$(cat "$FAKE/rev")"
                exit 0 ;;
        esac
        exit 0 ;;
    cp) echo "cp $2 $3" >> "$FAKE/calls"
        case "$2" in
            *:*) printf 'image binary\n' > "$3" ;;                       # out of the container
            *) case "$3" in *:*) cp "$2" "$FAKE/ctrbin-${3%%:*}" ;; esac ;; # into it
        esac
        exit 0 ;;
    restart) echo "restart $2" >> "$FAKE/calls"; exit 0 ;;
esac
exit 0
FAKE_DOCKER
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

R="$TMP/repo"
S="$R/stacks/active/p1"
mkdir -p "$S/tree" "$S/deploy"
cp "$REAL/dev-loop.sh" "$R/dev-loop.sh"
ln -s "$REAL/tools" "$R/tools"
printf 'STACK_NAME=p1\n' > "$S/.env"
git -C "$S/tree" init -q -b probe
git -C "$S/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
HEAD_REV="$(git -C "$S/tree" rev-parse HEAD | cut -c1-12)"

# --- restore_slice_deploy -------------------------------------------------------------------------
restore() { # -> OUT, RC; $FAKE/calls holds the docker cp / restart calls
    : > "$FAKE/calls"
    set +e
    OUT="$(ROOT="$R" STACKS="$R/stacks" ACTIVE="$R/stacks/active" \
           bash -c "source '$REAL/tools/stack/lib.sh'; restore_slice_deploy p1" 2>&1)"
    RC=$?; set -e
}
printf 'slice binary\n' > "$S/deploy/worldserver"
SLICE_MD5="$(md5sum "$S/deploy/worldserver" | awk '{ print $1 }')"
printf '%s\n' "$SLICE_MD5" > "$S/deploy/.last-worldserver.md5"

echo imagemd5 > "$FAKE/md5-wow-p1-worldserver"
restore
[ "$RC" = 0 ] || fail "restore exited $RC: $OUT"
grep -q "cp $S/deploy/worldserver wow-p1-worldserver:/usr/local/bin/worldserver" "$FAKE/calls" || fail "no cp: $(cat "$FAKE/calls")"
grep -q "restart wow-p1-worldserver" "$FAKE/calls" || fail "no restart: $(cat "$FAKE/calls")"
printf '%s' "$OUT" | grep -q "wow-p1-worldserver was recreated from the image" || fail "no message: $OUT"
ok "a recreated container gets deploy/worldserver copied in and is restarted"

echo "$SLICE_MD5" > "$FAKE/md5-wow-p1-worldserver"
restore
[ ! -s "$FAKE/calls" ] || fail "a container already on the slice binary was touched: $(cat "$FAKE/calls")"
ok "a container already on the slice binary is left alone"

echo imagemd5 > "$FAKE/md5-wow-p1-worldserver"
rm "$S/deploy/worldserver"
restore
[ "$RC" = 0 ] && [ ! -s "$FAKE/calls" ] || fail "missing deploy/worldserver copied something: $RC $(cat "$FAKE/calls")"
ok "no deploy/worldserver copies nothing"

printf 'edited by hand\n' > "$S/deploy/worldserver"
restore
[ ! -s "$FAKE/calls" ] || fail "a deploy file that is not the recorded one was copied"
ok "a deploy file that differs from .last-worldserver.md5 is not copied"

# the ldd check fails on the restored binary: the image's binary goes back, no restart, non-zero
printf 'slice binary\n' > "$S/deploy/worldserver"
echo imagemd5 > "$FAKE/md5-wow-p1-worldserver"
touch "$FAKE/ldd-fail"
restore
rm -f "$FAKE/ldd-fail"
[ "$RC" != 0 ] || fail "a failed ldd check exited 0: $OUT"
printf '%s' "$OUT" | grep -q "rolled back, the container still runs the image's binary" || fail "no rollback message: $OUT"
printf '%s' "$OUT" | grep -q "dev-loop.sh --stack p1 --force" || fail "no remedy: $OUT"
[ "$(cat "$FAKE/ctrbin-wow-p1-worldserver")" = "image binary" ] || fail "the container's binary is not the original"
! grep -q '^restart' "$FAKE/calls" || fail "a rolled-back container was restarted"
[ ! -e "$S/deploy/worldserver.image" ] || fail "the temp copy was left behind"
ok "a failed ldd check rolls the image binary back, restarts nothing and fails"

# --- dev-loop's revision check ------------------------------------------------------------------
dl() { # dl <function and args...> with the dev-loop flags in $DL_FLAGS -> OUT, RC
    set +e
    # shellcheck disable=SC2086
    OUT="$(cd "$R" && bash -c 'src="$1"; shift; set -- --stack p1 $DL_FLAGS_; source "$src"; FORCE=0; eval "$FN"' _ "$R/dev-loop.sh" 2>&1)"
    RC=$?; set -e
}
check() { DL_FLAGS_="${1:-}" FN="verify_running_rev" dl; }
export DL_FLAGS_="" FN=""

echo "$HEAD_REV" > "$FAKE/rev";  check
[ "$RC" = 0 ] || fail "HEAD exited $RC: $OUT"
ok "the revision check passes on HEAD"
echo "${HEAD_REV}+" > "$FAKE/rev"; check
[ "$RC" = 0 ] || fail "HEAD+ exited $RC: $OUT"
ok "the revision check passes on HEAD+"
echo 6b619e7a9030 > "$FAKE/rev"; check
[ "$RC" != 0 ] || fail "a different revision exited 0: $OUT"
printf '%s' "$OUT" | grep -q "revision 6b619e7a9030 but its tree HEAD is $HEAD_REV" || fail "did not name both revisions: $OUT"
ok "the revision check fails on another revision, naming both"
check --no-restart
[ "$RC" = 0 ] || fail "--no-restart exited $RC: $OUT"
printf '%s' "$OUT" | grep -q "running revision not checked" || fail "no skip message: $OUT"
ok "--no-restart skips the check and says so"

# --- the no-op exit -----------------------------------------------------------------------------
# shellcheck disable=SC2016  # the function body is evaluated inside dl's subshell
noop() { DL_FLAGS_="" FN='STAMP="$PWD/stamp"; touch "$STAMP"; if no_cycle_needed; then echo noop; else echo cycle; fi' dl; }
echo "$HEAD_REV" > "$FAKE/rev"; noop
[ "$OUT" = noop ] || fail "no source change on HEAD did not take the no-op exit: $OUT"
ok "no source change and a running HEAD takes the no-op exit"
echo 6b619e7a9030 > "$FAKE/rev"; noop
[ "$OUT" = cycle ] || fail "a stale running revision took the no-op exit: $OUT"
ok "a running revision other than HEAD runs the cycle"

printf '\nslice-deploy-rev: %d assertions passed\n' "$pass"
