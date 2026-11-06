#!/usr/bin/env bash
# order.sh - offline fixture for the selfupdate step order: fetch upstream, refresh the client, gate on
# (upstream knows the build, bots sits on origin/master), regenerate the wowdb2 tables from bots'
# headers, and only then build the extract image and extract. A fake upstream + clone, fake step
# scripts that log their calls. No docker, no network.
# shellcheck disable=SC2015,SC2016  # the `A && ok || fail` idiom; fake-script and SQL literals
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

R="$T/root"; S="$T/steam"; DS=src/server/game/DataStores
mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/dev-tools/wowdb2" "$R/client" "$R/data" \
         "$R/stacks/client-template/client" "$S"
cp "$SRC/tools/selfupdate/selfupdate" "$R/tools/selfupdate/"
cp "$SRC/tools/stack/lib.sh" "$R/tools/stack/"
binfo() { printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.%s||wow\n' "$1" > "$2/.build.info"; }
binfo 70391 "$S"; binfo 70000 "$R/client"; binfo 70000 "$R/stacks/client-template/client"
printf 'build=70000\n' > "$R/data/BUILD"
export WOW_CLIENT_SRC="$S" FAKE_LOG="$T/log"; : > "$FAKE_LOG"

# --- fake step scripts: each logs its name, and the stateful ones write what the real one would --------
fake() { printf '#!/usr/bin/env bash\necho "%s $*" >> "$FAKE_LOG"\n%s\n' "$2" "${3:-}" > "$R/$1"; chmod +x "$R/$1"; }
fake update-client.sh update-client "cp \"\$WOW_CLIENT_SRC/.build.info\" \"$R/client/\""
fake tools/selfupdate/vanilla-image.sh vanilla-image 'case "$*" in *--check*) echo "do: build"; exit 0 ;; esac'
fake extract-client-data.sh extract "printf 'build=70391\n' > \"$R/data/BUILD\""
fake stack.sh stack "cp \"$R/client/.build.info\" \"$R/stacks/client-template/client/\""
# gen_tables: the "tables" are the bots DB2Metadata.h it was handed; --check compares them
cat > "$R/dev-tools/wowdb2/gen_tables.py" <<'FAKE'
import os, sys
src = open(os.path.join(os.environ["WOWDB2_DATASTORES_DIR"], "DB2Metadata.h")).read()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables.out")
if "--check" in sys.argv:
    sys.exit(0 if os.path.exists(out) and open(out).read() == src else 1)
open(os.environ["FAKE_LOG"], "a").write("gen_tables " + src)
open(out, "w").write(src)
FAKE

# --- upstream U knows build 70000; the clone's bots carries one framework commit on it ----------------
U="$T/upstream"; git init -q -b master "$U"
( cd "$U" || exit; mkdir -p sql/updates/auth "$DS"
  printf 'INSERT INTO `build_info` VALUES\n(70000,12,1,5,NULL);\n' > sql/updates/auth/a.sql
  echo meta-up1 > "$DS/DB2Metadata.h"; : > "$DS/DB2LoadInfo.h"; : > "$DS/DB2Stores.cpp"
  git add .; git commit -qm base )
TC="$R/trinitycore"; git clone -q "$U" "$TC"
( cd "$TC" || exit; git checkout -qb bots; echo meta-bots1 > "$DS/DB2Metadata.h"; git commit -qam framework
  git checkout -qb scratch; echo meta-other > "$DS/DB2Metadata.h"; git commit -qam other )   # checkout != bots

run() { "$R/tools/selfupdate/selfupdate" 2>&1; }

# A: the client moved to 70391, upstream does not know it yet -> client refreshed, then a stop
out="$(run)"; rc=$?
ck "A: unknown build stops (exit 3)" "$rc" 3
has "A: stop names the known build" "$out" "knows client build 70000, not 70391"
ck "A: only the client ran" "$(cut -d' ' -f1 "$FAKE_LOG" | tr '\n' ' ')" "update-client "

# B: upstream ships the build; step 0 fetches it; bots is still on the old base -> rebase stop
( cd "$U" || exit
  printf 'INSERT INTO `build_info` VALUES\n(70391,12,1,5,NULL);\n' > sql/updates/auth/b.sql
  git add .; git commit -qm 'Core: Update to 12.1.5.70391' )
: > "$FAKE_LOG"; out="$(run)"; rc=$?
ck "B: stale bots stops (exit 3)" "$rc" 3
has "B: stop names the rebase" "$out" "bots is not on origin/master"
ck "B: nothing ran past the gate" "$(cat "$FAKE_LOG")" ""

# C: bots rebased -> tables from bots (not the working tree), then image, extract, template, in order
git -C "$TC" rebase -q origin/master bots && git -C "$TC" checkout -q scratch
: > "$FAKE_LOG"; out="$(run)"; rc=$?
ck "C: full run exits 0" "$rc" 0
ck "C: step order (the image --check probe aside)" "$(grep -v -- --check "$FAKE_LOG" | cut -d' ' -f1 | tr '\n' ' ')" "gen_tables vanilla-image extract stack "
ck "C: tables from bots, not the working tree" "$(grep '^gen_tables' "$FAKE_LOG")" "gen_tables meta-bots1"
has "C: gate passed" "$out" "knows build 70391; bots on it"

# D: re-run -> the fetch, then every step skips
: > "$FAKE_LOG"; out="$(run)"; rc=$?
ck "D: re-run exits 0" "$rc" 0
ck "D: nothing re-ran" "$(cat "$FAKE_LOG")" ""
ck "D: seven skips (version included)" "$(grep -c '^skip' <<<"$out")" 7

exit "$fail"
