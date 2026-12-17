#!/usr/bin/env bash
#
# bootstrap.sh selftest - ./bootstrap.sh against two local bare repositories standing in for upstream
# TrinityCore and the framework fork (no network, no docker):
#   1. a fresh root: trinitycore/ is cloned with origin = upstream, remote `fork`, refs/heads/bots
#      = the fork's tip, HEAD on bots; the runtime directories exist; RUNTIME_ROOT is honoured
#   2. a second run changes nothing (same HEAD, same refs) and exits 0
#   3. --dry-run on a fresh root creates nothing
#   4. an existing trinitycore/ whose origin is another repository is refused, and left untouched
#   5. a trinitycore/ that is not a git clone is refused
#   6. an existing clone without the fork remote gets it and the bots branch, HEAD untouched
#   7. an unknown option is rejected
#
# Usage: tools/stack/tests/bootstrap.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
# A scratch repository must not inherit this one's git environment (hooks export GIT_INDEX_FILE).
unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t

fail=0
ok()  { printf 'ok    %s\n' "$1"; }
bad() { printf 'FAIL  %s\n' "$1"; fail=1; }
check() { # check <label> <command...>
    local label="$1"; shift
    if "$@" >/dev/null 2>&1; then ok "$label"; else bad "$label"; fi
}

# shellcheck disable=SC2329  # invoked through check "$@"
no_match() { ! grep -q "$1" "$2"; }
# shellcheck disable=SC2329  # invoked through check "$@"
no_fork_remote() { ! git -C "$1" remote get-url fork; }

# Upstream: master with one commit. Fork: the same history plus a bots commit.
git init -q --bare -b master "$TMP/upstream.git"
git init -q -b master "$TMP/work"
echo a >"$TMP/work/a"; git -C "$TMP/work" add a; git -C "$TMP/work" commit -q -m base
git -C "$TMP/work" push -q "$TMP/upstream.git" master
git -C "$TMP/work" checkout -q -b bots
echo b >"$TMP/work/b"; git -C "$TMP/work" add b; git -C "$TMP/work" commit -q -m framework
git init -q --bare -b master "$TMP/fork.git"
git -C "$TMP/work" push -q "$TMP/fork.git" master bots
BOTS_TIP="$(git -C "$TMP/work" rev-parse bots)"

# root <name> - a scratch checkout holding a copy of the script and the libs it sources.
root() {
    local r="$TMP/$1"
    mkdir -p "$r/tools/stack"
    cp "$REPO/bootstrap.sh" "$r/"
    cp "$REPO/tools/stack/lib.sh" "$REPO/tools/stack/runtime-trees.sh" "$r/tools/stack/"
    printf '%s' "$r"
}
export UPSTREAM_URL="$TMP/upstream.git" FRAMEWORK_URL="$TMP/fork.git"

# 1 + 2
R="$(root fresh)"
export RUNTIME_ROOT="$TMP/rt"
(cd "$R" && ./bootstrap.sh >"$TMP/out1" 2>&1) || { cat "$TMP/out1"; bad "fresh run exits 0"; }
S="$R/trinitycore"
check "origin is upstream" test "$(git -C "$S" remote get-url origin)" = "$UPSTREAM_URL"
check "remote fork is the framework repository" test "$(git -C "$S" remote get-url fork)" = "$FRAMEWORK_URL"
check "refs/heads/bots is the fork tip" test "$(git -C "$S" rev-parse refs/heads/bots)" = "$BOTS_TIP"
check "HEAD is bots" test "$(git -C "$S" symbolic-ref --short HEAD)" = bots
check "the framework commit is checked out" test -f "$S/b"
check "origin/master exists" git -C "$S" rev-parse --verify -q refs/remotes/origin/master
for d in client data mysql tdb logs/worldserver logs/bnetserver stacks/active; do check "checkout dir $d" test -d "$R/$d"; done
for d in framework roadmap locks reference/media reference/pages reference/cores; do check "runtime dir $d" test -d "$RUNTIME_ROOT/$d"; done
before="$(git -C "$S" for-each-ref --format='%(refname) %(objectname)'; git -C "$S" rev-parse HEAD)"
(cd "$R" && ./bootstrap.sh >"$TMP/out2" 2>&1) || { cat "$TMP/out2"; bad "second run exits 0"; }
check "second run changes no ref" test "$before" = "$(git -C "$S" for-each-ref --format='%(refname) %(objectname)'; git -C "$S" rev-parse HEAD)"
check "second run clones nothing" no_match cloning "$TMP/out2"

# 3
R="$(root dry)"
(cd "$R" && RUNTIME_ROOT="$TMP/rt-dry" ./bootstrap.sh --dry-run >/dev/null 2>&1) || bad "dry-run exits 0"
check "--dry-run creates no clone" test ! -e "$R/trinitycore"
check "--dry-run creates no runtime root" test ! -e "$TMP/rt-dry"
check "--dry-run creates no directory" test ! -e "$R/mysql"

# 4
R="$(root other-origin)"
git clone -q "$TMP/fork.git" "$R/trinitycore"
if (cd "$R" && ./bootstrap.sh >"$TMP/out4" 2>&1); then bad "a foreign origin is refused"; else ok "a foreign origin is refused"; fi
check "the refusal names the origin" grep -q "expected $UPSTREAM_URL" "$TMP/out4"
check "the refused clone has no fork remote" no_fork_remote "$R/trinitycore"
check "the refusal creates no runtime directory" test ! -e "$R/mysql"

# 5
R="$(root not-git)"
mkdir -p "$R/trinitycore"; echo x >"$R/trinitycore/file"
if (cd "$R" && ./bootstrap.sh >/dev/null 2>&1); then bad "a non-git trinitycore/ is refused"; else ok "a non-git trinitycore/ is refused"; fi

# 6
R="$(root partial)"
git clone -q "$TMP/upstream.git" "$R/trinitycore"
(cd "$R" && ./bootstrap.sh >"$TMP/out6" 2>&1) || { cat "$TMP/out6"; bad "an upstream-only clone is completed"; }
check "the fork remote is added" test "$(git -C "$R/trinitycore" remote get-url fork)" = "$FRAMEWORK_URL"
check "bots is fetched" test "$(git -C "$R/trinitycore" rev-parse refs/heads/bots)" = "$BOTS_TIP"
check "HEAD stays on master" test "$(git -C "$R/trinitycore" symbolic-ref --short HEAD)" = master

# 7
if (cd "$R" && ./bootstrap.sh --definitely-not-a-flag >/dev/null 2>&1); then bad "an unknown option is rejected"; else ok "an unknown option is rejected"; fi

[ "$fail" = 0 ] && echo "bootstrap selftest: all passed"
exit "$fail"
