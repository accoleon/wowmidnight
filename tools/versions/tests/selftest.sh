#!/usr/bin/env bash
# selftest.sh - offline fixture for tools/versions/versions and the versioned client/data/template trees:
# adopt, update-client.sh / extract-client-data.sh / stack.sh template --client-only writing a new build into
# its own directory and flipping the link, snapshot (datadir copy, image tag, drift refusal), rollback (links,
# :local, datadir, bots reset + hold branch, publish, watch verdict), prune, and the extract re-point.
# A fake docker on PATH, a scratch git repo for the core and a temp runtime root: no real docker, no live tree.
# shellcheck disable=SC2015,SC2016,SC2012,SC2010  # the `A && ok || fail` idiom; fake-script literals; ls over fixture names
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }
binfo() { mkdir -p "$2"; printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.%s||wow\n' "$1" > "$2/.build.info"; }

# --- the fake checkout (scripts under test) and runtime root ---------------------------------------
R="$T/root" RT="$T/rt"
mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/tools/lib" "$R/tools/versions" "$R/stacks" "$RT/stacks/client-template" "$T/bin" "$T/state"
cp "$SRC/update-client.sh" "$SRC/extract-client-data.sh" "$SRC/stack.sh" "$R/"
cp "$SRC/tools/stack/lib.sh" "$SRC/tools/stack/parse.py" "$SRC/tools/stack/runtime-trees.sh" "$SRC/tools/stack/readiness.sh" "$R/tools/stack/"
cp "$SRC/tools/selfupdate/vanilla-image.sh" "$R/tools/selfupdate/"
cp "$SRC/tools/lib/landing_lock.py" "$R/tools/lib/"
cp "$SRC/tools/versions/versions" "$R/tools/versions/"
for t in client data mysql; do ln -s "$RT/$t" "$R/$t"; done
ln -s "$RT/stacks/client-template" "$R/stacks/client-template"
binfo 70000 "$RT/client"; mkdir -p "$RT/client/Data" "$RT/client/_retail_" "$RT/stacks/client-template/client/_retail_"; echo old > "$RT/client/Data/marker"
mkdir -p "$RT/data/mmaps"; printf 'build=70000\n' > "$RT/data/BUILD"; : > "$RT/data/mmaps/.inputs.tsv"
binfo 70000 "$RT/stacks/client-template/client"; mkdir -p "$RT/stacks/client-template/prefix/pfx"
mkdir -p "$RT/data.pre-69000" "$RT/data.pre-68000"; printf 'build=69000\nextracted=2026-10-01T10:00:00-07:00\n' > "$RT/data.pre-69000/BUILD"
mkdir -p "$RT/mysql"; echo db-v1 > "$RT/mysql/rows"

export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
TC="$T/tc"; git init -q -b bots "$TC"; echo a > "$TC/f"; git -C "$TC" add f; git -C "$TC" commit -qm one
SHA1="$(git -C "$TC" rev-parse HEAD)"

# fake docker: every call logged; running containers / image tags kept as files under $FAKE_STATE
cat > "$T/bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
S="$FAKE_STATE"; tagf() { echo "$S/tag.$(echo "$1" | tr '/:' '__')"; }
case "$1" in
  inspect) n="${*: -1}"; case "$*" in *State.Running*) [ -e "$S/up.$n" ] && echo true || echo false ;;
                                        *Health*) echo healthy ;; *"range .Mounts"*) : ;; esac; exit 0 ;;
  stop) rm -f "$S/up.$2"; exit 0 ;;
  start) : > "$S/up.$2"; exit 0 ;;
  ps) exit 0 ;;
  tag) cp "$(tagf "$2")" "$(tagf "$3")" 2>/dev/null || exit 1; exit 0 ;;
  rmi) rm -f "$(tagf "$2")"; exit 0 ;;
  image) f="$(tagf "${*: -1}")"; [ -e "$f" ] || exit 1; case "$*" in *"{{.Id}}"*) cat "$f" ;; esac; exit 0 ;;
  run) case "$*" in *build-identity*) echo "revision=$(cat "$S/rev.$(cat "$(tagf "${@: -2:1}")" | tr -d '\n')" 2>/dev/null)" ;; *"command -v"*) exit 1 ;; esac; exit 0 ;;
  compose) for c in wowmidnight-db wowmidnight-bnetserver wowmidnight-worldserver; do : > "$S/up.$c"; done; exit 0 ;;
esac
exit 0
FAKE
printf '#!/usr/bin/env bash\necho "Item  ok  10 rows"\n' > "$T/bin/wowdb2"
printf '#!/usr/bin/env bash\necho "publish $(git -C "$WOW_VERSIONS_TC" rev-parse bots)" >> "$FAKE_LOG"\n' > "$T/bin/publish"
printf '#!/usr/bin/env bash\necho "health live: watch"\nexit "${FAKE_WATCH_RC:-0}"\n' > "$T/bin/watch"
chmod +x "$T/bin/"*
img() { echo "sha256:$2" > "$T/state/tag.trinitycore_trinitycore_$1"; echo "$3" > "$T/state/rev.sha256:$2"; }
img local aaaa1111aaaa "$SHA1"; echo sha256:feed > "$T/state/tag.fake_img"
for c in wowmidnight-db wowmidnight-bnetserver wowmidnight-worldserver; do : > "$T/state/up.$c"; done
export PATH="$T/bin:$PATH" FAKE_LOG="$T/docker.log" FAKE_STATE="$T/state" WOWDB2="$T/bin/wowdb2" EXTRACT_REFLINK=auto \
       RUNTIME_ROOT="$RT" WOW_VERSIONS_ROOT="$R" WOW_VERSIONS_TC="$TC" WOW_VERSIONS_REFLINK=auto WOW_VERSIONS_POLL=0 \
       WOW_VERSIONS_PUBLISH_CMD="$T/bin/publish" WOW_VERSIONS_WATCH_CMD="$T/bin/watch" WOW_LANDING_LOCK="$T/landing.lock"
V="$R/tools/versions/versions"
lnk() { readlink "$1"; }
# the version ids, oldest first (the tool's own order: created, to the microsecond)
vers() { python3 -c 'import json,glob,sys;ms=[json.load(open(f)) for f in glob.glob(sys.argv[1]+"/*.json")];print(" ".join(m["id"] for m in sorted(ms,key=lambda m:m["created"])))' "$RT/versions"; }

# --- adopt --------------------------------------------------------------------------------------------
before="$(cd "$RT" && find . | sort | md5sum)"
out="$("$V" adopt --keep-pre 69000 --drop-pre 68000 --dry-run 2>&1)"
has "adopt dry-run plans the client move" "$out" "would move $RT/client -> client-70000"
ck "adopt dry-run changes nothing" "$(cd "$RT" && find . | sort | md5sum)" "$before"
out="$("$V" adopt --keep-pre 69000 --drop-pre 68000 2>&1)"; rc=$?
ck "adopt exits 0" "$rc" "0"
ck "adopt: links" "$(lnk "$RT/client") $(lnk "$RT/data") $(lnk "$RT/stacks/client-template/client")" "client-70000 data-70000 client-70000"
ck "adopt: data.pre-69000 -> data-69000, 68000 deleted" "$([ -d "$RT/data-69000" ] && echo y)$([ -e "$RT/data.pre-68000" ] || echo y)" "yy"
ck "adopt: data-only manifest" "$(python3 -c 'import json,sys;m=json.load(open(sys.argv[1]));print(m["partial"],m["data_build"])' "$RT/versions/data-69000.json")" "True 69000"
has "adopt again: already versioned" "$("$V" adopt 2>&1)" "already versioned"
out="$("$V" rollback data-69000 2>&1)"; rc=$?
ck "rollback of a data-only version refused (2)" "$rc" "2"

# --- snapshot -----------------------------------------------------------------------------------------
img local bbbb2222bbbb "0000000000000000000000000000000000000000"
out="$("$V" snapshot 2>&1)"; rc=$?
ck "snapshot refuses image != bots tip (2)" "$rc" "2"
has "drift refusal names the contract" "$out" "safety contract"
img local aaaa1111aaaa "$SHA1"; : > "$FAKE_LOG"
out="$("$V" snapshot 2>&1)"; rc=$?
ck "snapshot exits 0" "$rc" "0"
V1="$(basename "$(ls "$RT"/versions/2*.json)" .json)"
ck "snapshot copied the datadir" "$(cat "$RT/mysql-$V1/rows")" "db-v1"
has "snapshot tagged the image" "$(cat "$FAKE_LOG")" "docker tag trinitycore/trinitycore:local trinitycore/trinitycore:version-$V1"
ck "snapshot stopped world before db, started db first" "$(grep -oE '^docker (stop|start) [a-z-]+' "$FAKE_LOG" | tr '\n' ',')" \
   "docker stop wowmidnight-worldserver,docker stop wowmidnight-bnetserver,docker stop wowmidnight-db,docker start wowmidnight-db,docker start wowmidnight-bnetserver,docker start wowmidnight-worldserver,"
ck "current-version names the snapshot" "$("$V" current-version)" "$V1"
ck "live is up after snapshot" "$(ls "$T/state" | grep -c '^up\.')" "3"

# --- an update: new client, data, template builds, new bots + image, the db written ------------------
binfo 70100 "$T/steam"; mkdir -p "$T/steam/Data"; echo new > "$T/steam/Data/marker"
out="$(cd "$R" && WOW_CLIENT_SRC="$T/steam" ./update-client.sh 2>&1)"; rc=$?; echo "$out" > "$T/uc.out"
ck "update-client exits 0" "$rc" "0"
ck "update-client: link flipped to client-70100" "$(lnk "$RT/client")" "client-70100"
ck "update-client: old client kept whole" "$(cat "$RT/client-70000/Data/marker") $(sed -n 2p "$RT/client-70000/.build.info" | cut -d'|' -f3)" "old 12.1.5.70000"
ck "update-client: new client has the new Data" "$(cat "$RT/client-70100/Data/marker")" "new"
rm -f "$T/state/up.wowmidnight-worldserver"
out="$(cd "$R" && ./extract-client-data.sh --image fake:img --no-dedupe --skip-layout-gate 2>&1)"; rc=$?
ck "extract exits 0" "$rc" "0"
ck "extract: data -> data-70100, data-70000 kept" "$(lnk "$RT/data") $(sed -n 's/^build=//p' "$RT/data-70000/BUILD")" "data-70100 70000"
ck "extract: no data.pre / data.new left" "$(find "$RT" -maxdepth 1 -name 'data.pre-*' -o -maxdepth 1 -name '*.new' | wc -l)" "0"
has "extract staged into data-70100.new" "$(cat "$FAKE_LOG")" "data-70100.new:/trinity/data"
has "extract says the old build is kept" "$out" "data-70000 kept"
out="$(cd "$R" && CLIENT_TEMPLATE="$RT/stacks/client-template" ./stack.sh template --client-only 2>&1)"; rc=$?; echo "$out" > "$T/tp.out"
ck "template --client-only exits 0" "$rc" "0"
ck "template: link flipped, old kept" "$(lnk "$RT/stacks/client-template/client") $([ -d "$RT/stacks/client-template/client-70000" ] && echo kept)" "client-70100 kept"
echo b > "$TC/f"; git -C "$TC" commit -qam two; SHA2="$(git -C "$TC" rev-parse HEAD)"
# live not yet promoted: :local is still the image V1 holds (built from SHA1) while the links and the bots tip moved
"$V" current-version >/dev/null 2>&1; ck "current-version: moved links and tip do not match (1)" "$?" "1"
ck "current-version --live-image accepts the version taken earlier in the update" "$("$V" current-version --live-image)" "$V1"
has "current-version --help documents --live-image" "$("$V" current-version --help)" "--live-image"
img local cccc3333cccc "$SHA2"; echo db-v2 > "$RT/mysql/rows"
: > "$T/state/up.wowmidnight-worldserver"

"$V" current-version >/dev/null 2>&1; ck "current-version after the update: none (1)" "$?" "1"
"$V" current-version --live-image >/dev/null 2>&1; ck "--live-image after :local was rebuilt: none (1)" "$?" "1"

# --- rollback -----------------------------------------------------------------------------------------
before="$(cd "$RT" && find . | sort | md5sum)"
out="$("$V" rollback "$V1" --dry-run 2>&1)"; rc=$?
ck "rollback dry-run exits 0, changes nothing" "$rc $(cd "$RT" && find . | sort | md5sum)" "0 $before"
has "rollback plan names the bots park" "$out" "parked as hold/rollback-${SHA2:0:12}"
echo dirty > "$TC/f"
out="$("$V" rollback "$V1" 2>&1)"; rc=$?
ck "rollback refuses a dirty core checkout (2)" "$rc" "2"
git -C "$TC" checkout -q -- f; : > "$FAKE_LOG"
out="$("$V" rollback "$V1" 2>&1)"; rc=$?
ck "rollback exits 0" "$rc" "0"
L1="$(sed -n 's/.*forward again: tools\/versions\/versions rollback \([^)]*\)).*/\1/p' <<<"$out")"
mf() { python3 -c 'import json,sys;m=json.load(open(sys.argv[1]));print(*[m.get(k) for k in sys.argv[2:]])' "$RT/versions/$1.json" "${@:2}"; }
ck "rollback: links back" "$(lnk "$RT/client") $(lnk "$RT/data") $(lnk "$RT/stacks/client-template/client")" "client-70000 data-70000 client-70000"
ck "rollback: :local is the version's image" "$(cat "$T/state/tag.trinitycore_trinitycore_local")" "sha256:aaaa1111aaaa"
ck "rollback: datadir restored" "$(cat "$RT/mysql/rows")" "db-v1"
ck "rollback: the state left is a version" "$(cat "$RT/mysql-$L1/rows") $(mf "$L1" client_build data_build template_build bots image_id)" \
   "db-v2 70100 70100 70100 $SHA2 sha256:cccc3333cccc"
ck "rollback: snapshot datadir untouched" "$(cat "$RT/mysql-$V1/rows")" "db-v1"
ck "rollback: bots reset, newer tip parked" "$(git -C "$TC" rev-parse bots) $(git -C "$TC" rev-parse "hold/rollback-${SHA2:0:12}")" "$SHA1 $SHA2"
has "rollback: published the reset bots" "$(cat "$FAKE_LOG")" "publish $SHA1"
has "rollback: recreated live" "$(cat "$FAKE_LOG")" "up -d --force-recreate db bnetserver worldserver"
has "rollback: ran the watch" "$out" "health live: watch"
ck "rollback: stopped before the flip" "$(grep -c '^docker stop' "$FAKE_LOG")" "3"
ck "rollback pruned to the target + the state left" "$(vers)" "$V1 $L1"
ck "rollback prune deleted the unused data-69000" "$([ -e "$RT/data-69000" ] || echo gone)" "gone"

# --- extract after a rollback re-points to the kept build -----------------------------------------------
rm -f "$T/state/up.wowmidnight-worldserver"
ln -sfn client-70100 "$RT/client"
out="$(cd "$R" && ./extract-client-data.sh --image fake:img --no-dedupe 2>&1)"; rc=$?
ck "extract after rollback: re-point only" "$rc $(lnk "$RT/data")" "0 data-70100"
has "re-point message" "$out" "already extracted for build 70100"
ln -sfn client-70000 "$RT/client"; ln -sfn data-70000 "$RT/data"; : > "$T/state/up.wowmidnight-worldserver"

# --- roll forward: the state left is an ordinary version ---------------------------------------------
echo db-v1b > "$RT/mysql/rows"
out="$("$V" rollback "$L1" 2>&1)"; rc=$?
ck "roll forward exits 0" "$rc" "0"
L2="$(sed -n 's/.*forward again: tools\/versions\/versions rollback \([^)]*\)).*/\1/p' <<<"$out")"
ck "roll forward: links, image, datadir, bots" \
   "$(lnk "$RT/client") $(lnk "$RT/data") $(lnk "$RT/stacks/client-template/client") $(cat "$T/state/tag.trinitycore_trinitycore_local") $(cat "$RT/mysql/rows") $(git -C "$TC" rev-parse bots)" \
   "client-70100 data-70100 client-70100 sha256:cccc3333cccc db-v2 $SHA2"
ck "roll forward kept the rolled-back datadir as $L2" "$(cat "$RT/mysql-$L2/rows")" "db-v1b"
ck "roll forward pruned the oldest" "$(vers)" "$L1 $L2"

# --- watch failure -> exit 1 ----------------------------------------------------------------------------
out="$(FAKE_WATCH_RC=1 "$V" rollback "$L2" 2>&1)"; rc=$?
ck "rollback with a failing watch exits 1" "$rc" "1"
has "the failure is named" "$out" "watch FAILED"

# --- a drifted live cannot be a version: its datadir is kept aside --------------------------------------
img local dddd4444dddd "0000000000000000000000000000000000000000"
out="$("$V" rollback "$L1" 2>&1)"; rc=$?
ck "drifted rollback exits 0" "$rc" "0"
has "drifted rollback says no version is taken" "$out" "no version of the state being left"
ck "drifted rollback kept the datadir aside" "$(ls -d "$RT"/mysql.rolledback-* | wc -l)" "1"

# --- prune ----------------------------------------------------------------------------------------------
ck "a failed watch skips the prune; the drifted rollback took no version" "$(vers | wc -w)" "3"
L3="$(vers | awk '{print $NF}')"
out="$("$V" prune --keep 1 --dry-run 2>&1)"
has "prune --keep 1 dry-run drops an older version" "$out" "would delete $RT/versions/$L2.json"
case "$out" in *"versions/$L1.json"*) echo "FAIL  prune would drop the version live runs ($L1)"; fail=1 ;; *) echo "ok    prune protects the version live runs" ;; esac
out="$("$V" prune --keep 1 2>&1)"; rc=$?
ck "prune --keep 1 exits 0" "$rc" "0"
ck "prune kept the newest + the live one" "$(vers)" "$L1 $L3"
ck "prune deleted the dropped datadir copy and untagged its image" "$([ -e "$RT/mysql-$L2" ] || echo gone) $([ -e "$T/state/tag.trinitycore_trinitycore_version-$L2" ] || echo gone)" "gone gone"
ck "prune kept one rolled-back datadir" "$(ls -d "$RT"/mysql.rolledback-* | wc -l)" "1"
"$V" status >/dev/null 2>&1; ck "status exits 0" "$?" "0"

# --- publish never blocks the rollback ------------------------------------------------------------------
botsof() { python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["bots"])' "$RT/versions/$1.json"; }
# a version whose bots differs from the current tip
other() { for v in $(vers); do [ "$(botsof "$v")" != "$(git -C "$TC" rev-parse bots)" ] && { echo "$v"; return; }; done; }
# (a) the restored bots does not contain origin/master -> the publish is skipped, live still comes up
OM="$(git -C "$TC" commit-tree -m upstream "$(git -C "$TC" rev-parse 'bots^{tree}')")"
git -C "$TC" update-ref refs/remotes/origin/master "$OM"
: > "$FAKE_LOG"
echo c > "$TC/f"; git -C "$TC" commit -qam three
T1="$(other)"
out="$("$V" rollback "$T1" --dry-run 2>&1)"
has "dry-run shows the publish skip" "$out" "skip the publish: bots $(botsof "$T1" | cut -c1-12) does not contain origin/master ${OM:0:12}"
out="$("$V" rollback "$T1" 2>&1)"; rc=$?
ck "rollback with a non-containing bots exits 0" "$rc" "0"
has "skipped publish is said" "$out" "skip the publish"
case "$(cat "$FAKE_LOG")" in *"publish "*) echo "FAIL  the publish ran"; fail=1 ;; *) echo "ok    the publish did not run" ;; esac
has "skip: live recreated" "$(cat "$FAKE_LOG")" "up -d --force-recreate db bnetserver worldserver"
has "skip: ran the watch" "$out" "health live: watch"
# (b) a failing publish only warns
git -C "$TC" update-ref -d refs/remotes/origin/master
printf '#!/usr/bin/env bash\necho "error: the branch does not contain origin/master" >&2\nexit 1\n' > "$T/bin/publish-fail"; chmod +x "$T/bin/publish-fail"
: > "$FAKE_LOG"
echo d > "$TC/f"; git -C "$TC" commit -qam four
T2="$(other)"
out="$(WOW_VERSIONS_PUBLISH_CMD="$T/bin/publish-fail" "$V" rollback "$T2" 2>&1)"; rc=$?
ck "rollback with a failing publish exits 0" "$rc" "0"
has "failed publish warns" "$out" "publish failed (rc 1: error: the branch does not contain origin/master); framework/bots.bundle still holds the previous tip"
has "failed publish: live recreated" "$(cat "$FAKE_LOG")" "up -d --force-recreate db bnetserver worldserver"
has "failed publish: ran the watch" "$out" "health live: watch"
[ "$fail" = 0 ] || { cat "$T/uc.out" "$T/tp.out" 2>/dev/null | tail -40; }
exit "$fail"
