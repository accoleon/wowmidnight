#!/usr/bin/env bash
# rebase.sh - offline fixture for item 534 gaps 11 + 13: vanilla-image.sh rebases the extract ref onto a
# moved origin/master in a scratch worktree (clean case, conflict case, already-current case), and
# extract-client-data.sh --dry-run predicts the mmaps mode from what the snapshot WILL contain.
# A fake git "trinitycore" clone with an upstream that moves; fake docker (no image) and a fake
# build-trinitycore.sh that only logs its arguments. No model call, no real docker, no network.
# shellcheck disable=SC2016,SC2015,SC2012  # fake-script literals; the `A && ok || fail` idiom; ls of our own tmp dir
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

R="$T/root"; mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/client" "$R/data" "$T/bin" "$T/scratch"
cp "$SRC/extract-client-data.sh" "$R/"
cp "$SRC/tools/stack/lib.sh" "$R/tools/stack/"
cp "$SRC/tools/selfupdate/vanilla-image.sh" "$R/tools/selfupdate/"
printf '#!/usr/bin/env bash\necho "build-trinitycore $*" >> "$FAKE_LOG"\n' > "$R/build-trinitycore.sh"
printf '#!/usr/bin/env bash\necho "docker $*" >> "$FAKE_LOG"\nexit 1\n' > "$T/bin/docker"
chmod +x "$R/build-trinitycore.sh" "$T/bin/docker"
export PATH="$T/bin:$PATH" FAKE_LOG="$T/log" REBASE_SCRATCH="$T/scratch"; : > "$FAKE_LOG"
printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.70391||wow\n' > "$R/client/.build.info"

# --- upstream U + the clone trinitycore ------------------------------------------------------------
U="$T/upstream"; git init -q -b master "$U"
( cd "$U" || exit; seq 1 20 > a.txt; seq 1 20 > b.txt; git add .; git commit -qm base )
git clone -q "$U" "$R/trinitycore"; TC="$R/trinitycore"
g() { git -C "$TC" "$@"; }
base="$(g rev-parse HEAD)"
g checkout -q -b exp/clean;    echo tool > "$TC/tool.txt"; g add .; g commit -qm "fast tool"
g checkout -q -b exp/conf "$base"; sed -i 's/^10$/ten-exp/' "$TC/b.txt"; g commit -qam "exp touches b"
g checkout -q -b bots "$base"   # the checkout's own branch must stay put
bots_before="$(g rev-parse bots)"
# upstream moves: a.txt (no conflict) and b.txt line 10 (conflicts with exp/conf)
( cd "$U" || exit; sed -i 's/^2$/two-up/' a.txt; git commit -qam "up a"; sed -i 's/^10$/ten-up/' b.txt; git commit -qam "up b" )
g fetch -q origin; up="$(g rev-parse origin/master)"
vi() { "$R/tools/selfupdate/vanilla-image.sh" --build 70391 "$@"; }

# --check / --print-rev never rebase, they report the base status
out="$(vi --ref exp/clean --check 2>&1)"
has "check: needs rebase" "$out" "needs rebase onto ${up:0:12}"
case "$out" in do:*|*"do: "*) echo "ok    check says do" ;; *) echo "FAIL  check: $out"; fail=1 ;; esac
has "print-rev: base status" "$(vi --ref exp/clean --print-rev 2>&1)" "base: needs rebase onto ${up:0:12}"
ck "check created no branch" "$(g branch --list 'exp/clean-on-*')" ""

# clean rebase -> new branch, build from it, original ref untouched, nothing pushed
orig="$(g rev-parse exp/clean)"
out="$(vi --ref exp/clean 2>&1)"; rc=$?
ck "clean rebase exits 0" "$rc" "0"
nb="exp/clean-on-${up:0:10}"; new="$(g rev-parse "$nb" 2>/dev/null)"
[ -n "$new" ] && echo "ok    branch $nb created" || { echo "FAIL  no branch: $out"; fail=1; }
ck "rebased branch sits on origin/master" "$(g merge-base "$nb" origin/master)" "$up"
ck "original ref untouched" "$(g rev-parse exp/clean)" "$orig"
ck "refs/heads/bots untouched" "$(g rev-parse bots)" "$bots_before"
ck "main working tree branch untouched" "$(g rev-parse --abbrev-ref HEAD)" "bots"
ck "scratch worktree removed" "$(g worktree list | wc -l) $(ls "$T/scratch" | wc -l)" "1 0"
has "build uses the rebased sha" "$(cat "$FAKE_LOG")" "build-trinitycore --no-framework --rev $new --tag trinitycore/trinitycore:extract-70391"
has "prints the push command" "$out" "GIT_SSH_COMMAND='ssh -i ~/.ssh/id_ed25519 -o IdentitiesOnly=yes' git -C"
has "push command is not executed" "$out" "(not run)"
ck "rebased tree carries the upstream change" "$(g show "$new:a.txt" | sed -n 2p)" "two-up"
ck "rebased tree carries the tool" "$(g show "$new:tool.txt")" "tool"
# a second look reuses the branch (idempotent: same sha), --check names it
out="$(vi --ref exp/clean --check 2>&1)"
has "check after: rebased -> sha" "$out" "rebased -> ${new:0:12}"
: > "$FAKE_LOG"; vi --ref exp/clean >/dev/null 2>&1
ck "rebuild reuses the same sha" "$(g rev-parse "$nb")" "$new"
has "second build targets the same sha" "$(cat "$FAKE_LOG")" "--rev $new"
has "print-rev after: rebased" "$(vi --ref exp/clean --print-rev)" "base: rebased -> ${new:0:12}"

# conflict -> refuse, abort cleanly, name the path, leave nothing behind
: > "$FAKE_LOG"
out="$(vi --ref exp/conf 2>&1)"; rc=$?
ck "conflict exits non-zero" "$([ "$rc" != 0 ] && echo yes)" "yes"
has "conflict names the path" "$out" "b.txt"
has "conflict says rebase by hand" "$out" "rebase exp/conf by hand"
ck "conflict leaves no scratch worktree" "$(g worktree list | wc -l) $(ls "$T/scratch" | wc -l)" "1 0"
ck "conflict leaves no branch" "$(g branch --list 'exp/conf-on-*')" ""
ck "conflict did not build" "$(grep -c build-trinitycore "$FAKE_LOG")" "0"
ck "conflict left main tree clean" "$(g status --short | wc -l)" "0"

# ref already on origin/master -> current, built as is
g checkout -q -b exp/cur origin/master; echo t2 > "$TC/t2.txt"; g add .; g commit -qm cur; g checkout -q bots
out="$(vi --ref exp/cur --check 2>&1)"; has "current base" "$out" "base: current"
: > "$FAKE_LOG"; vi --ref exp/cur >/dev/null 2>&1
has "current ref built as is" "$(cat "$FAKE_LOG")" "--rev $(g rev-parse exp/cur) "
ck "current: no rebased branch" "$(g branch --list 'exp/cur-on-*')" ""

# --- gap 13: dry-run prediction from what the snapshot WILL contain --------------------------------
printf 'build=70000\n' > "$R/data/BUILD"
dry() { (cd "$R" && ./extract-client-data.sh --image fake:img --dry-run "$@" 2>&1); }
out="$(dry)"; has "no sidecar anywhere -> full" "$out" "mmaps=full (no data.pre-70000/mmaps/.inputs.tsv)"
mkdir -p "$R/data/mmaps"; : > "$R/data/mmaps/.inputs.tsv"
out="$(dry)"; has "snapshot will be taken from data/ -> incremental" "$out" "mmaps=incremental from data.pre-70000"
out="$(dry --no-snapshot)"; has "no snapshot, none exists -> full" "$out" "mmaps=full"
out="$(dry --full)"; has "--full -> full" "$out" "mmaps=full"
# an existing snapshot is kept: its own sidecar decides, whatever data/ holds
mkdir -p "$R/data.pre-70000/mmaps"
out="$(dry)"; has "existing snapshot w/o sidecar -> full" "$out" "mmaps=full (no data.pre-70000/mmaps/.inputs.tsv)"
: > "$R/data.pre-70000/mmaps/.inputs.tsv"; rm "$R/data/mmaps/.inputs.tsv"
out="$(dry)"; has "existing snapshot with sidecar -> incremental" "$out" "mmaps=incremental from data.pre-70000"
exit "$fail"
