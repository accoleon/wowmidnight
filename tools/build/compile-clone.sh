#!/usr/bin/env bash
#
# compile-clone.sh GITDIR DIR BRANCH REV - DIR holds REV on BRANCH, in a clone that borrows the objects of GITDIR.
#
# The checkout moves a branch of its own, never one of GITDIR, and rewrites only the files that differ, so the objects
# compiled from the rest stay valid.
#
set -euo pipefail
gitdir="$1" dir="$2" branch="$3" rev="$4"
borrow() { rm -rf "$dir"; git clone -q --shared --no-checkout "$gitdir" "$dir"; }
[ "$(cat "$dir/.git/objects/info/alternates" 2>/dev/null || true)" = "$gitdir/objects" ] || borrow
# The borrowed objects of the last revision can be gone (a rebase, then a gc): the clone is made anew.
git -C "$dir" checkout -q -f -B "$branch" "$rev" || { borrow; git -C "$dir" checkout -q -f -B "$branch" "$rev"; }
git -C "$dir" clean -q -fdx
[ "$(git -C "$dir" rev-parse HEAD)" = "$(git -C "$dir" rev-parse "$rev^{commit}")" ]
