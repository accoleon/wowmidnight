#!/usr/bin/env bash
# addons.sh - offline fixture for the addon refresh at an unchanged client build: selfupdate step 1 runs
# `update-client.sh --addons-only` and step 6 `stack.sh template --client-only` when the AddOns trees differ
# (path, size, mtime), and both skip once the trees match. The real update-client.sh and stack.sh run in a
# scratch root with their copies of lib.sh; the steps that need docker or the core are fakes. A name with two
# spaces stands in for `RXPReloaded  Retail`. No docker, no network, no model call.
# shellcheck disable=SC2015,SC2016  # the `A && ok || fail` idiom; fake-script literals
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

R="$T/root"; S="$T/steam"; DS=src/server/game/DataStores; CT="$R/stacks/client-template"
mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/dev-tools/wowdb2" "$R/data" "$CT/real-70391/_retail_/Interface" \
         "$S/_retail_/Interface" "$S/Data" "$R/real-client-70391/_retail_/Interface"
cp "$SRC/tools/selfupdate/selfupdate" "$R/tools/selfupdate/"
cp "$SRC/tools/stack/lib.sh" "$SRC/tools/stack/parse.py" "$SRC/tools/stack/runtime-trees.sh" "$SRC/tools/stack/readiness.sh" "$R/tools/stack/"
cp "$SRC/update-client.sh" "$SRC/stack.sh" "$R/"
binfo() { printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.%s||wow\n' "$1" > "$2/.build.info"; }
# ./client and the template's client are links to a build directory, as in a versioned runtime
ln -s real-client-70391 "$R/client"; ln -s real-70391 "$CT/client"; mkdir -p "$CT/prefix/pfx"
for d in "$S" "$R/client" "$CT/client"; do binfo 70391 "$d"; done
printf 'build=70391\n' > "$R/data/BUILD"; printf 'build=70391\n' > "$CT/REVISION"
export WOW_CLIENT_SRC="$S" FAKE_LOG="$T/log"; : > "$FAKE_LOG"

# the Steam addons: two addons, one with a double-space name
AS="$S/_retail_/Interface/AddOns"; mkdir -p "$AS/Alpha" "$AS/RXPReloaded  Retail"
echo a1 > "$AS/Alpha/Alpha.toc"; echo r1 > "$AS/RXPReloaded  Retail/R.toc"
cp -a "$AS" "$R/client/_retail_/Interface/AddOns"; cp -a "$AS" "$CT/client/_retail_/Interface/AddOns"

# fakes for the steps this test does not cover
fake() { printf '#!/usr/bin/env bash\necho "%s $*" >> "$FAKE_LOG"\n' "$2" > "$R/$1"; chmod +x "$R/$1"; }
fake tools/selfupdate/vanilla-image.sh vanilla-image; fake extract-client-data.sh extract
cat > "$R/dev-tools/wowdb2/gen_tables.py" <<'FAKE'
import os, sys
src = open(os.path.join(os.environ["WOWDB2_DATASTORES_DIR"], "DB2Metadata.h")).read()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables.out")
sys.exit(0 if os.path.exists(out) and open(out).read() == src else 1)
FAKE
U="$T/upstream"; git init -q -b master "$U"
( cd "$U" || exit; mkdir -p sql/updates/auth "$DS"
  printf 'INSERT INTO `build_info` VALUES\n(70391,12,1,5,NULL);\n' > sql/updates/auth/a.sql
  echo meta > "$DS/DB2Metadata.h"; : > "$DS/DB2LoadInfo.h"; : > "$DS/DB2Stores.cpp"; git add .; git commit -qm base )
git clone -q "$U" "$R/trinitycore"; git -C "$R/trinitycore" branch bots origin/master
cp "$U/$DS/DB2Metadata.h" "$R/dev-tools/wowdb2/tables.out"

line() { grep -E "^(ok|skip|do|stop) +$2 " <<<"$1"; }
dry() { "$R/tools/selfupdate/selfupdate" --dry-run 2>&1; }
runit() { "$R/tools/selfupdate/selfupdate" 2>&1; }

# A: everything equal -> skip on both
out="$(dry)"
has "A: client skips, addons match" "$(line "$out" client)" "./client already at build 70391, addons match"
has "A: template skips, addons match" "$(line "$out" "client template")" "client-template already at build 70391, addons match"

# B: the Steam client gained an addon and updated one (same name, other size) -> do on both, in a dry run
mkdir -p "$AS/Beta  New"; echo b > "$AS/Beta  New/B.toc"; echo r1-longer > "$AS/RXPReloaded  Retail/R.toc"
out="$(dry)"
has "B: dry run does client" "$(line "$out" client)" "do    client"
has "B: dry run uses --addons-only" "$(line "$out" client)" "update-client.sh --addons-only"
has "B: dry run does the template" "$(line "$out" "client template")" "do    client template"
ck "B: the dry run changed nothing" "$(find "$R/client/_retail_/Interface/AddOns" | wc -l)" "5"

# C: update-client.sh --check reports the content drift
out="$("$R/update-client.sh" --check 2>&1)"
has "C: --check counts the changed paths" "$out" "AddOns : 3 changed (path, size or mtime differs from the source)"

# D: a real run refreshes ./client (through the link, which stays), then the template
out="$(runit)"; rc=$?; [ "$rc" = 0 ] || echo "$out" | tail -8
ck "D: run exits 0" "$rc" 0
ck "D: ./client link kept" "$(readlink "$R/client")" "real-client-70391"
ck "D: ./client addons now the Steam tree" "$(diff -r "$AS" "$R/client/_retail_/Interface/AddOns" >/dev/null && echo same)" "same"
ck "D: the double-space addon arrived" "$(cat "$R/client/_retail_/Interface/AddOns/Beta  New/B.toc")" "b"
ck "D: template link kept" "$(readlink "$CT/client")" "real-70391"
ck "D: template addons now ./client's" "$(diff -r "$AS" "$CT/client/_retail_/Interface/AddOns" >/dev/null && echo same)" "same"
has "D: REVISION notes the addon-only refresh" "$(cat "$CT/REVISION")" "note=addon-only refresh at build 70391"
ck "D: mtimes survive the reflink copy" "$(stat -c %Y "$AS/Alpha/Alpha.toc")" "$(stat -c %Y "$CT/client/_retail_/Interface/AddOns/Alpha/Alpha.toc")"
ck "D: no new client-<build> directory" "$(find "$R" -maxdepth 1 -name 'client-*' | wc -l)" "0"

# E: re-run -> skip on both
out="$(runit)"
has "E: client skips" "$(line "$out" client)" "skip  client"
has "E: template skips" "$(line "$out" "client template")" "skip  client template"

# F: a source with no AddOns removes the copies (wholesale), the template follows
rm -rf "$S/_retail_/Interface"
out="$(dry)"; has "F: dry run does client" "$(line "$out" client)" "do    client"
runit >/dev/null
ck "F: ./client copy removed" "$([ -e "$R/client/_retail_/Interface/AddOns" ] && echo present || echo absent)" "absent"
ck "F: template copy removed" "$([ -e "$CT/client/_retail_/Interface/AddOns" ] && echo present || echo absent)" "absent"
out="$(runit)"; has "F: re-run skips" "$(line "$out" client)" "skip  client"

# G: --addons-only is refused when the build differs
binfo 70400 "$S"
out="$("$R/update-client.sh" --addons-only 2>&1)"; rc=$?
ck "G: refused on a build mismatch" "$([ "$rc" != 0 ] && echo refused)" "refused"
has "G: names the full refresh" "$out" "needs the source build"
exit "$fail"
