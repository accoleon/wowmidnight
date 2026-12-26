#!/usr/bin/env bash
#
# dev-loop-build-fail.sh - dev-loop.sh's cycle: a failed build ends non-zero with no deploy line and
# keeps the old stamp; a source edit made during a cycle stays newer than the stamp; the deploy line
# names the revision the build stamped into the binary, and warns when it is not the tree's HEAD; the
# cmake configure and build run niced in the builder.
#
# No daemon, no containers, no build: dev-loop.sh is SOURCED (it stops before its entry-point flow
# when sourced), `ensure_builder` and `migration_preflight` are replaced, and a fake `docker` answers
# the calls build() and deploy() make. The source tree is a scratch git repo.
#
# Usage: tools/stack/tests/dev-loop-build-fail.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
# exec [-u U:G -e E -w /] <ctr> <cmd...>
printf '%s\n' "$*" >> "${FAKE_CALLS:-/dev/null}"
case "${1:-}" in
    exec)
        shift
        builder=0
        while [ $# -gt 0 ]; do
            case "$1" in
                -u|-e|-w) builder=1; shift 2 ;;
                *) break ;;
            esac
        done
        shift   # the container
        [ "${1:-}" != nice ] || shift 3
        case "${1:-}" in
            cmake)
                [ "${FAKE_BUILD_FAIL:-0}" != 1 ] || { echo 'error: unused variable [-Werror]' >&2; exit 1; }
                if [ -n "${FAKE_TOUCH:-}" ]; then sleep 0.05; touch "$FAKE_TOUCH"; fi
                exit 0 ;;
            sh) echo /build/bin/x/bin; exit 0 ;;
            md5sum) if [ "$builder" = 1 ]; then echo "builderhash  $2"; else echo "targethash  $2"; fi; exit 0 ;;
            find) exit 0 ;;
            ldd) echo 'libc.so.6 => /lib/libc.so.6'; exit 0 ;;
            *) exit 1 ;;
        esac ;;
    cp)
        # builder -> host: create the destination file
        case "$2" in *:*) case "$3" in *:*) ;; *) printf 'binary\n' > "$3" ;; esac ;; esac
        exit 0 ;;
    *) exit 0 ;;
esac
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

SRC="$TMP/tree"
mkdir -p "$SRC/src" "$SRC/sql" "$SRC/cmake" "$TMP/build/src/genrev" "$TMP/deploy"
printf 'int main(){}\n' > "$SRC/src/a.cpp"
touch "$SRC/CMakeLists.txt"
git -C "$SRC" init -q -b probe
git -C "$SRC" add -A
git -C "$SRC" -c user.email=t@t -c user.name=t commit -q -m init
HEAD_REV="$(git -C "$SRC" rev-parse HEAD | cut -c1-12)"

STAMPFILE="$TMP/stamp"
HEADER="$TMP/build/src/genrev/revision_data.h"

# run_cycle - one cycle of the working-tree dev-loop.sh in a subshell -> OUT (stdout) ERR, RC
run_cycle() {
    set +e
    OUT="$(
        SRC="$SRC" BUILD_DIR="$TMP/build" DEPLOY_DIR="$TMP/deploy" BUILDER=fake-builder JOBS=2 \
        WORLD_CONTAINER=fake-world BNET_CONTAINER=fake-bnet \
        bash -c '
            root="$1"; stamp="$2"; set --
            source "$root/dev-loop.sh"
            STAMP="$stamp"
            ensure_builder() { :; }
            migration_preflight() { :; }
            DEPLOY=1; RESTART=0; FORCE=1
            cycle
        ' _ "$REAL" "$STAMPFILE" 2>"$TMP/err"
    )"
    RC=$?; set -e
    ERR="$(cat "$TMP/err")"
}

printf '#define TRINITY_GIT_COMMIT_HASH "%s"\n' "${HEAD_REV}+" > "$HEADER"
rm -f "$TMP/deploy"/.last-*.md5

# (a) a failing build
touch -d '2020-01-01 00:00:00' "$STAMPFILE"
before="$(stat -c %Y "$STAMPFILE")"
FAKE_BUILD_FAIL=1 run_cycle
[ "$RC" != 0 ] || fail "a failed build exited 0: $OUT $ERR"
ok "a failed build exits non-zero"
printf '%s' "$OUT" | grep -q 'deployed' && fail "a failed build printed a deploy line: $OUT"
ok "a failed build prints no deploy line"
printf '%s' "$ERR" | grep -q 'build failed - nothing deployed' || fail "no failure message on stderr: $ERR"
ok "a failed build says so on stderr"
[ "$(stat -c %Y "$STAMPFILE")" = "$before" ] || fail "a failed build moved the stamp"
ok "a failed build leaves the old stamp in place"

# (b) an edit made during the cycle stays newer than the stamp
FAKE_TOUCH="$SRC/src/edited.cpp" run_cycle
[ "$RC" = 0 ] || fail "a good cycle exited $RC: $OUT $ERR"
[ -f "$SRC/src/edited.cpp" ] || fail "the fake did not touch the edit"
[ "$SRC/src/edited.cpp" -nt "$STAMPFILE" ] || fail "an edit made during the cycle is not newer than the stamp"
ok "an edit made during the cycle is newer than the stamp"
changed="$(SRC="$SRC" BUILD_DIR="$TMP/build" bash -c 'root="$1"; stamp="$2"; set --; source "$root/dev-loop.sh"; STAMP="$stamp"; changed_since_stamp && echo yes || echo no' _ "$REAL" "$STAMPFILE")"
[ "$changed" = yes ] || fail "the next run does not see the edit (would say 'no source change')"
ok "the next plain run sees the edit"
[ ! -e "$STAMPFILE.next" ] || fail "the pending stamp was left behind"
ok "a successful cycle leaves no pending stamp"

# (c) the deploy line carries the revision
rm -f "$TMP/deploy"/.last-*.md5
run_cycle
[ "$RC" = 0 ] || fail "a good cycle exited $RC: $OUT $ERR"
printf '%s' "$OUT" | grep -q "worldserver: deployed to fake-world (.*revision ${HEAD_REV}+)" || fail "the deploy line lacks the revision: $OUT"
ok "the deploy line names the built revision"
printf '%s' "$ERR" | grep -q 'warning' && fail "a matching revision warned: $ERR"
ok "a built revision matching the tree HEAD does not warn"

# a build that does not hold the tree's HEAD warns with both revisions
printf '#define TRINITY_GIT_COMMIT_HASH "%s"\n' "aaaaaaaaaaaa" > "$HEADER"
rm -f "$TMP/deploy"/.last-*.md5
run_cycle
printf '%s' "$ERR" | grep -q "carries revision aaaaaaaaaaaa but the tree HEAD is $HEAD_REV" || fail "no mismatch warning naming both revisions: $ERR"
ok "a built revision that is not the tree HEAD warns, naming both"

# (d) the configure and the build run niced, at 19 or at BUILDER_NICE
# niced_cycle <want> - a configure and a build; every cmake exec must be niced at <want>
niced_cycle() {
    : > "$TMP/calls"
    FAKE_CALLS="$TMP/calls" SRC="$SRC" BUILD_DIR="$TMP/build" DEPLOY_DIR="$TMP/deploy" BUILDER=fake-builder JOBS=2 \
        bash -c '
            root="$1"; stamp="$2"; set --
            source "$root/dev-loop.sh"
            STAMP="$stamp"
            ensure_builder() { :; }
            CONFIGURE=1
            configure_if_needed
            build
        ' _ "$REAL" "$STAMPFILE" >/dev/null 2>"$TMP/err" || fail "configure and build failed: $(cat "$TMP/err")"
    grep -q ' cmake -S ' "$TMP/calls" || fail "no configure was run: $(cat "$TMP/calls")"
    grep -q ' cmake --build ' "$TMP/calls" || fail "no build was run: $(cat "$TMP/calls")"
    bare="$(grep ' cmake ' "$TMP/calls" | grep -v " fake-builder nice -n $1 cmake " || true)"
    [ -z "$bare" ] || fail "a cmake exec is not at nice $1: $bare"
}
unset BUILDER_NICE
niced_cycle 19
ok "the configure and the build run at nice 19"
BUILDER_NICE=7 niced_cycle 7
ok "BUILDER_NICE overrides the nice value"

# (e) a builder that is up gets one loop per user that keeps everything in it niced
: > "$TMP/calls"
FAKE_CALLS="$TMP/calls" SRC="$SRC" BUILDER=fake-builder bash -c 'root="$1"; set --; source "$root/dev-loop.sh"; keep_builder_nice' _ "$REAL" 2>/dev/null
[ "$(grep -c "^exec -d .*fake-builder sh -c exec 9" "$TMP/calls")" = 3 ] || fail "not three nice loops: $(cat "$TMP/calls")"
[ "$(grep -c ' sh 19$' "$TMP/calls")" = 3 ] || fail "a nice loop does not carry 19: $(cat "$TMP/calls")"
ok "three loops keep the builder's users at nice 19"

printf '\ndev-loop-build-fail: %d assertions passed\n' "$pass"
