#!/usr/bin/env bash
# full.sh - offline fixture for `selfupdate --full`: steps 7-12 (bots rebase, tables commit, publish, build,
# promote, db template) after steps 0-6. A fake upstream + clone, a root git repo on main, fake step scripts
# (work.sh, build-trinitycore.sh, stack.sh, tools/framework/framework, tools/versions/versions) that log
# their calls, and a fake docker. No real docker, no network, no model call.
# shellcheck disable=SC2015,SC2016  # the `A && ok || fail` idiom; fake-script literals
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }
hasnt() { case "$2" in *"$3"*) echo "FAIL  $1: [$2] has [$3]" ; fail=1 ;; *) echo "ok    $1" ;; esac; }

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null

R="$T/root"; S="$T/steam"; DS=src/server/game/DataStores
mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/tools/framework" "$R/tools/versions" "$R/framework" \
         "$R/dev-tools/wowdb2" "$R/client-70000" "$R/data" "$R/stacks/client-template/client" "$S" "$T/bin"
ln -s client-70000 "$R/client"
cp "$SRC/tools/selfupdate/selfupdate" "$R/tools/selfupdate/"
cp "$SRC/tools/stack/lib.sh" "$R/tools/stack/"
binfo() { printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.%s||wow\n' "$1" > "$2/.build.info"; }
binfo 70391 "$S"; binfo 70000 "$R/client"; binfo 70000 "$R/stacks/client-template/client"
printf 'build=70000\n' > "$R/data/BUILD"
export WOW_CLIENT_SRC="$S" FAKE_LOG="$T/log" FAKE_T="$T"; : > "$FAKE_LOG"
echo 1 > "$T/imgrev"; echo 1 > "$T/liverev"

fake() { printf '#!/usr/bin/env bash\necho "%s $*" >> "$FAKE_LOG"\n%s\n' "$2" "${3:-}" > "$R/$1"; chmod +x "$R/$1"; }
fake update-client.sh update-client "cp \"\$WOW_CLIENT_SRC/.build.info\" \"$R/client/\"; rm -f \"\$FAKE_T/links-unmoved\""
fake tools/selfupdate/vanilla-image.sh vanilla-image 'case "$*" in *--check*) echo "do: build"; exit 0 ;; esac'
fake extract-client-data.sh extract "printf 'build=70391\n' > \"$R/data/BUILD\""
fake stack.sh stack 'case "$*" in
  *--client-only*) cp "'"$R"'/client/.build.info" "'"$R"'/stacks/client-template/client/" ;;
  *) mkdir -p "'"$R"'/stacks/db-template"; echo "revision=$(git -C "'"$R"'/trinitycore" rev-parse bots | cut -c1-9)" > "'"$R"'/stacks/db-template/REVISION" ;;
esac'
# work.sh: rebase (conflict on request), publish (--dry-run says whether the bundle is in sync)
fake framework/work.sh work 'case "$1 $2" in
  "rebase ") [ ! -e "$FAKE_T/rebase-conflict" ] || { echo "CONFLICT (content): Merge conflict in sql/x.sql"; exit 1; }
             git -C "'"$R"'/trinitycore" rebase -q origin/master bots && git -C "'"$R"'/trinitycore" checkout -q scratch; rm -f "$FAKE_T/synced" ;;
  "publish --dry-run") if [ -e "$FAKE_T/synced" ]; then echo "Bundle already up to date (2 commit(s))"; else echo "Dry run: would write bots.bundle"; fi ;;
  "publish ") : > "$FAKE_T/synced"; echo "Bundle written" ;;
esac'
fake build-trinitycore.sh build '[ ! -e "$FAKE_T/build-fail" ] || { echo "error: compile failed"; exit 1; }
git -C "'"$R"'/trinitycore" rev-parse bots > "$FAKE_T/imgrev"'
fake tools/framework/framework framework '[ "${FAKE_PROMOTE_RC:-0}" = 0 ] || { echo "watch: FAILED - 2 crash(es)"; exit "$FAKE_PROMOTE_RC"; }
git -C "'"$R"'/trinitycore" rev-parse bots > "$FAKE_T/liverev"'
# versions: snapshot takes v-first; the plain check matches only while the links have not moved
cat > "$R/tools/versions/versions" <<'FAKE'
#!/usr/bin/env bash
case "$1 ${2:-}" in
  "snapshot ") echo "versions snapshot" >> "$FAKE_LOG"; echo "ok: version v-first taken"; : > "$FAKE_T/vtaken"; : > "$FAKE_T/links-unmoved" ;;
  "current-version ") [ -e "$FAKE_T/vtaken" ] && [ -e "$FAKE_T/links-unmoved" ] && { echo v-first; exit 0; }; exit 1 ;;
  "current-version --live-image") [ -e "$FAKE_T/vtaken" ] && { echo v-first; exit 0; }; exit 1 ;;
esac
FAKE
chmod +x "$R/tools/versions/versions"
cat > "$T/bin/docker" <<'FAKE'
#!/usr/bin/env bash
case "$1 $2" in
  "image inspect") echo sha256:cccc3333cccc4444 ;;
  "run --rm") echo "revision=$(cat "$FAKE_T/imgrev")" ;;
  "exec wowmidnight-worldserver") echo "TrinityCore rev. $(cat "$FAKE_T/liverev") (master branch)" ;;
  *) echo "docker $*" >> "$FAKE_LOG" ;;
esac
FAKE
chmod +x "$T/bin/docker"; export PATH="$T/bin:$PATH"
cat > "$R/dev-tools/wowdb2/gen_tables.py" <<'FAKE'
import os, sys
src = open(os.path.join(os.environ["WOWDB2_DATASTORES_DIR"], "DB2Metadata.h")).read()
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables.out")
if "--check" in sys.argv:
    sys.exit(0 if os.path.exists(out) and open(out).read() == src else 1)
open(os.environ["FAKE_LOG"], "a").write("gen_tables\n")
open(out, "w").write(src)
FAKE

# --- upstream knows 70000; the clone's bots carries one commit; then upstream ships 70391 --------------
U="$T/upstream"; git init -q -b master "$U"
( cd "$U" || exit; mkdir -p sql/updates/auth "$DS"
  printf 'INSERT INTO `build_info` VALUES\n(70000,12,1,5,NULL);\n' > sql/updates/auth/a.sql
  echo meta-up1 > "$DS/DB2Metadata.h"; : > "$DS/DB2LoadInfo.h"; : > "$DS/DB2Stores.cpp"
  git add .; git commit -qm base )
TC="$R/trinitycore"; git clone -q "$U" "$TC"
( cd "$TC" || exit; git checkout -qb bots; echo meta-bots1 > "$DS/DB2Metadata.h"; git commit -qam framework
  git checkout -qb scratch )
( cd "$U" || exit
  printf 'INSERT INTO `build_info` VALUES\n(70391,12,1,5,NULL);\n' > sql/updates/auth/b.sql
  git add .; git commit -qm 'Core: Update to 12.1.5.70391' )
git -C "$TC" fetch -q origin   # the plan (--dry-run) does not fetch: it reads what an earlier run fetched
git -C "$TC" rev-parse bots > "$T/imgrev"; cp "$T/imgrev" "$T/liverev"

# the root repo on main with a tracked tables.py (the file the tables step commits)
mkdir -p "$R/dev-tools/wowdb2/wowdb2"; echo "tables v1" > "$R/dev-tools/wowdb2/wowdb2/tables.py"
git init -q -b main "$R"; git -C "$R" add dev-tools/wowdb2/wowdb2/tables.py; git -C "$R" commit -qm tables
echo "tables v2" > "$R/dev-tools/wowdb2/wowdb2/tables.py"

run() { "$R/tools/selfupdate/selfupdate" "$@" 2>&1; }
names() { sed -n -E 's/^(ok|skip|do|stop) +(upstream|version|client template|client|core gate|wowdb2 tables|extract image|extract|bots rebase|tables commit|publish|build|promote|db template) .*/\2/p' <<<"$1" | tr '\n' ','; }

# 1: --full --dry-run lists every step 0..12, changes nothing, goes on past a stop
out="$(run --full --dry-run)"; rc=$?
ck "1: dry-run exits 0" "$rc" 0
ck "1: every step 0..12 is listed, in order (the gate plans the early rebase)" "$(names "$out")" "upstream,version,client,core gate,bots rebase,wowdb2 tables,extract image,extract,client template,bots rebase,tables commit,publish,build,promote,db template,"
has "1: the core gate says step 7 rebases first" "$out" "step 7 rebases first"
has "1: version would snapshot" "$out" "would run: $R/tools/versions/versions snapshot"
has "1: rebase is a do" "$out" "do    bots rebase"
has "1: tables commit is a do" "$out" "do    tables commit    would run: git -C $R commit"
has "1: publish is a do" "$out" "do    publish"
has "1: build is skipped (image on the bots tip)" "$out" "skip  build"
has "1: promote is skipped (live on the bots tip)" "$out" "skip  promote"
ck "1: the dry-run ran no step" "$(grep -v -- --check "$FAKE_LOG" | grep -cE '^(update-client|extract|stack|build|framework|versions|vanilla-image|gen_tables)|^work (rebase|publish)$')" 0
ck "1: the dry-run committed nothing" "$(git -C "$R" rev-list --count HEAD)" 1
ck "1: no flag, no --full: no remainder in the plan" "$(grep -c 'Remaining manual steps' <<<"$out")" 0

# 2: a rebase conflict stops with exit 3 and the --continue next action; nothing after it ran
touch "$T/rebase-conflict"; : > "$FAKE_LOG"
out="$(run --full)"; rc=$?
ck "2: conflict stops (exit 3)" "$rc" 3
has "2: the conflict text is shown" "$out" "CONFLICT (content)"
has "2: stop names --continue" "$out" "framework/work.sh rebase --continue"
has "2: stop names the re-run" "$out" "re-run tools/selfupdate/selfupdate --full"
hasnt "2: nothing after the rebase ran" "$(cut -d' ' -f1 "$FAKE_LOG" | tr '\n' ' ')" "build"
ck "2: ran snapshot, client, rebase only" "$(cut -d' ' -f1-2 "$FAKE_LOG" | tr '\n' ',')" "versions snapshot,update-client ,work rebase,"
ck "2: the root repo is unchanged" "$(git -C "$R" rev-list --count HEAD)" 1
rm -f "$T/rebase-conflict"; binfo 70000 "$R/client"; rm -f "$T/vtaken" "$T/links-unmoved"   # the client link moved back: a fresh update

# 3 + 4: the conflict resolved; the run rebases, re-runs, accepts the earlier version (no second snapshot),
# commits the tables, publishes, builds, and the failed promote watch stops with the rollback point
: > "$FAKE_LOG"; rm -f "$T/vtaken" "$T/links-unmoved"; export FAKE_PROMOTE_RC=1
out="$(run --full --item 1110)"; rc=$?
ck "3: failed promote watch stops (exit 3)" "$rc" 3
has "3: stop names the rollback" "$out" "tools/versions/versions rollback v-first"
has "3: stop carries the watch's last line" "$out" "watch: FAILED - 2 crash(es)"
has "3: the promote got the item" "$(cat "$FAKE_LOG")" "framework promotion promote --item 1110"
ck "3: no template refresh line" "$(grep -c '^stack template$' "$FAKE_LOG")" 0
ck "4: one snapshot, in the first pass" "$(grep -c '^versions snapshot' "$FAKE_LOG")" 1
has "4: the re-run accepted the earlier version" "$out" "version v-first covers live's image cccc3333cccc (taken before this update)"
has "4: the rebase re-ran selfupdate" "$out" "re-running selfupdate"
ck "4: bots sits on origin/master after" "$(git -C "$TC" merge-base bots origin/master)" "$(git -C "$TC" rev-parse origin/master)"
ck "4: step order (snapshot once, then the rebase, then 3-6, then 8-11; the image probe aside)" "$(grep -vE '^(docker|work publish --dry)' "$FAKE_LOG" | cut -d' ' -f1-2 | tr '\n' ',')" \
   "versions snapshot,update-client ,work rebase,gen_tables,vanilla-image --build,vanilla-image --build,extract --stop-live,stack template,work publish,build ,framework promotion,"
sub="$(git -C "$R" log -1 --format=%s)"
has "3: the tables commit names the bots sha" "$sub" "bots $(git -C "$TC" rev-parse bots | cut -c1-12)"
has "3: the tables commit names the client build" "$sub" "client build 70391"
ck "3: the tables commit holds only tables.py" "$(git -C "$R" show --name-only --format= HEAD)" "dev-tools/wowdb2/wowdb2/tables.py"

# 5: tables.py modified with other staged changes stops, before publish
echo "tables v3" > "$R/dev-tools/wowdb2/wowdb2/tables.py"; echo other > "$R/other.txt"; git -C "$R" add other.txt
: > "$FAKE_LOG"; out="$(run --full)"; rc=$?
ck "5: other staged changes stop (exit 3)" "$rc" 3
has "5: stop names the staged file" "$out" "other.txt"
hasnt "5: nothing after the tables step ran" "$(cat "$FAKE_LOG")" "publish"
git -C "$R" reset -q; git -C "$R" checkout -q -b side
out="$(run --full)"; rc=$?
ck "5: a root checkout not on main stops (exit 3)" "$rc" 3
has "5: stop names the branch" "$out" "'side', not main"
git -C "$R" checkout -q main; rm -f "$R/other.txt"

# 6: the promote works: promote, then the db template (a promote ran, so the template is refreshed)
unset FAKE_PROMOTE_RC; : > "$FAKE_LOG"
out="$(run --full)"; rc=$?
ck "6: exits 0" "$rc" 0
ck "6: tables commit, then promote, then the template" "$(grep -E '^(framework|stack template$)' "$FAKE_LOG" | cut -d' ' -f1 | tr '\n' ',')" "framework,stack,"
ck "6: the tables.py commit landed" "$(git -C "$R" status --porcelain -- dev-tools/wowdb2/wowdb2/tables.py)" ""

# 7: a second run after success: every step skips (the template is at the bots tip, live is not promoted)
: > "$FAKE_LOG"; out="$(run --full)"; rc=$?
ck "7: re-run exits 0" "$rc" 0
ck "7: nothing ran" "$(grep -vE '^(docker|work publish --dry)' "$FAKE_LOG")" ""
ck "7: thirteen skips" "$(grep -c '^skip' <<<"$out")" 13
has "7: the template skip names its rule" "$out" "the db template is at bots"

# 8: a failed build stops with the build message and runs neither promote nor the template
git -C "$TC" checkout -q bots; echo meta-bots2 > "$TC/$DS/DB2Metadata.h"; git -C "$TC" commit -qam more; git -C "$TC" checkout -q scratch
rm -f "$T/synced"; touch "$T/build-fail"; : > "$FAKE_LOG"
out="$(run --full)"; rc=$?
ck "8: failed build stops (exit 3)" "$rc" 3
has "8: stop says the build failed" "$out" "the build failed: fix it, then re-run selfupdate --full"
ck "8: promote and template did not run" "$(grep -cE '^(framework|stack template$)' "$FAKE_LOG")" 0

# without --full the plan still ends in the manual remainder, now pointing at --full
out="$(run --dry-run)"
has "no --full: the remainder points at --full" "$out" "selfupdate --full"
hasnt "no --full: step 7 is not run" "$out" "tables commit"
has "--help documents --full" "$("$R/tools/selfupdate/selfupdate" --help)" "--full          also run steps 7-12"
exit "$fail"
