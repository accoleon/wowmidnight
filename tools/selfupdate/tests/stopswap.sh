#!/usr/bin/env bash
# stopswap.sh - offline fixture for item 534 (2026-10-15 decision): extract-client-data.sh stages into
# data.new and swaps atomically (success, gate failure, stale data.new, --stop-live, other mounter),
# update-client.sh --check reports the realmlist gamebuild (and survives a dead live db), and the
# stack.sh new build gate's helper (rev_expected_build) reads the newest build_info row of a rev.
# A fake docker on PATH and a temp root: no real docker, no real data/, no model call.
# shellcheck disable=SC2015,SC2016  # the `A && ok || fail` idiom; fake-script literals
set -uo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
fail=0
ck() { if [ "$2" = "$3" ]; then echo "ok    $1"; else echo "FAIL  $1: got [$2] want [$3]"; fail=1; fi; }
has() { case "$2" in *"$3"*) echo "ok    $1" ;; *) echo "FAIL  $1: [$2] lacks [$3]"; fail=1 ;; esac; }
LIVE=wowmidnight-worldserver

R="$T/root"; mkdir -p "$R/tools/stack" "$R/tools/selfupdate" "$R/client" "$T/bin"
cp "$SRC/extract-client-data.sh" "$SRC/update-client.sh" "$R/"
cp "$SRC/tools/stack/lib.sh" "$R/tools/stack/"
cp "$SRC/tools/selfupdate/vanilla-image.sh" "$R/tools/selfupdate/"
printf 'Branch!STRING:0|Active!DEC:1|Version!STRING:0|KeyRing!HEX:16|Product!STRING:0\nus|1|12.1.5.70391||wow\n' > "$R/client/.build.info"

# fake docker: logs every call; FAKE_MOUNT=<container> makes `ps -q` list it (mounting $R/data) until
# a `stop`; FAKE_RESTART=1 makes a stage `run` bring it back (a mounter appearing mid-extraction)
cat > "$T/bin/docker" <<'FAKE'
#!/usr/bin/env bash
echo "docker $*" >> "$FAKE_LOG"
case "$1" in
  ps) if [ -n "${FAKE_MOUNT:-}" ] && [ ! -e "$FAKE_STATE/stopped" ]; then echo cid1; fi; exit 0 ;;
  stop) : > "$FAKE_STATE/stopped"; exit 0 ;;
  inspect) case "$*" in *"{{.Name}}"*) echo "/$FAKE_MOUNT" ;; *"range .Mounts"*) echo "$FAKE_DATA" ;; *"{{.Id}}"*) echo sha256:0123456789abcdef0123 ;; esac; exit 0 ;;
  image) case "$*" in *"{{.Id}}"*) echo sha256:0123456789abcdef0123 ;; esac; exit 0 ;;
  run) case "$*" in *"--name wow-"*) [ "${FAKE_RESTART:-0}" = 1 ] && rm -f "$FAKE_STATE/stopped" ;; esac
       case "$*" in *"command -v"*) exit 1 ;; *build-identity*) echo "revision=abc"; exit 0 ;; esac ;;
esac
exit 0
FAKE
printf '#!/usr/bin/env bash\nif [ "${FAKE_GATE:-ok}" = ok ]; then echo "Item  ok  10 rows"; exit 0; fi\necho "Spell  FAIL  layout hash"; exit 1\n' > "$T/bin/wowdb2"
chmod +x "$T/bin/docker" "$T/bin/wowdb2"
export PATH="$T/bin:$PATH" FAKE_LOG="$T/docker.log" FAKE_STATE="$T/state" FAKE_DATA="$R/data" WOWDB2="$T/bin/wowdb2" EXTRACT_REFLINK=auto

reset() { rm -rf "$R/data" "$R/data.new" "$R"/data.old.* "$R"/data.pre-* "$T/state"; mkdir -p "$R/data/dbc" "$T/state"
          printf 'build=70000\n' > "$R/data/BUILD"; : > "$R/data/dbc/old-marker"; : > "$FAKE_LOG"
          unset FAKE_MOUNT FAKE_RESTART; }
run() { (cd "$R" && ./extract-client-data.sh --image fake:img --no-dedupe --no-snapshot "$@" 2>&1); }
bld() { sed -n 's/^build=//p' "$R/data/BUILD"; }

# success: every stage ran against data.new, data/ was swapped, nothing left behind
reset; out="$(run)"; rc=$?
ck "success exits 0" "$rc" "0"
ck "data/BUILD is the new build" "$(bld)" "70391"
ck "swap left no data.new / data.old" "$(find "$R" -maxdepth 1 \( -name data.new -o -name "data.old.*" \) | wc -l)" "0"
grep -q "data.new:/trinity/data" "$FAKE_LOG" && echo "ok    stages mount data.new" || { echo "FAIL  stages did not mount data.new"; fail=1; }
grep -q "$R/data:/trinity/data" "$FAKE_LOG" && { echo "FAIL  a stage mounted data/ directly"; fail=1; } || echo "ok    no stage mounts data/"
ck "stage 1 cleared the copied dbc marker in the new tree" "$([ -e "$R/data/dbc/old-marker" ] && echo kept || echo gone)" "gone"
has "success names the swap" "$out" "swapped data.new into data/"

# gate failure: data/ untouched, data.new left for inspection
reset; out="$(FAKE_GATE=fail run)"; rc=$?
ck "gate failure exits non-zero" "$([ "$rc" != 0 ] && echo yes)" "yes"
ck "gate failure: data/BUILD still old" "$(bld)" "70000"
ck "gate failure: data/ marker intact" "$([ -e "$R/data/dbc/old-marker" ] && echo kept)" "kept"
ck "gate failure: data.new left in place" "$([ -d "$R/data.new" ] && echo yes)" "yes"
has "gate failure says data/ is untouched" "$out" "data/ is untouched"

# stale data.new (the state just left): refuse without --force and keep it; --force removes it
out="$(run)"; rc=$?
ck "stale data.new refused" "$([ "$rc" != 0 ] && echo yes)" "yes"
has "stale refusal names the staging tree" "$out" "stale staging tree"
ck "refusal keeps data.new" "$([ -d "$R/data.new" ] && echo yes)" "yes"
ck "refusal keeps data/ untouched" "$(bld)" "70000"
before="$(cd "$R" && find . | sort | md5sum)"
out="$(cd "$R" && ./extract-client-data.sh --image fake:img --dry-run 2>&1)"
has "dry-run names the data.new plan" "$out" "stage into data.new"
has "dry-run flags the stale data.new" "$out" "REFUSES - --resume keeps it"
ck "dry-run wrote nothing" "$(cd "$R" && find . | sort | md5sum)" "$before"
out="$(run --force)"; rc=$?
ck "--force replaces the stale data.new and succeeds" "$rc $(bld) $([ -e "$R/data.new" ] && echo left)" "0 70391 "

# --resume: after a gate failure is fixed, the re-run keeps data.new and skips the stamped stage 1
reset; FAKE_GATE=fail run >/dev/null; : > "$FAKE_LOG"
out="$(run --resume)"; rc=$?
ck "--resume after a gate failure succeeds" "$rc $(bld) $([ -e "$R/data.new" ] && echo left)" "0 70391 "
grep -q -- "--name wow-vmapassembler" "$FAKE_LOG" || { echo "FAIL  --resume did not run stage 3"; fail=1; }
grep -q -- "--name wow-mapextractor" "$FAKE_LOG" && { echo "FAIL  --resume re-ran stage 1"; fail=1; } || echo "ok    --resume skipped the finished stage 1"
has "--resume says it continues" "$out" "--resume: continuing in data.new"
out="$(run --resume --force)"; rc=$?
ck "--resume with --force is refused" "$([ "$rc" != 0 ] && echo yes)" "yes"

# a container that mounts data/: refused (not stopped); --stop-live only stops the live worldserver
reset; export FAKE_MOUNT=some-other-container
out="$(run --stop-live)"; rc=$?
ck "other mounter refused even with --stop-live" "$([ "$rc" != 0 ] && echo yes)" "yes"
grep -q "^docker stop" "$FAKE_LOG" && { echo "FAIL  stopped a foreign container"; fail=1; } || echo "ok    foreign container not stopped"
ck "other mounter: data/ untouched, no data.new" "$(bld) $([ -e "$R/data.new" ] && echo left)" "70000 "
reset; export FAKE_MOUNT=$LIVE
out="$(run)"; rc=$?
ck "live worldserver mounting data/ refused without --stop-live" "$([ "$rc" != 0 ] && echo yes)" "yes"
has "refusal names --stop-live" "$out" "--stop-live"
reset; export FAKE_MOUNT=$LIVE
out="$(run --stop-live)"; rc=$?
ck "--stop-live exits 0" "$rc" "0"
grep -q "^docker stop $LIVE" "$FAKE_LOG" && echo "ok    --stop-live stopped the live worldserver" || { echo "FAIL  no docker stop"; fail=1; }
ck "--stop-live run swapped" "$(bld)" "70391"
# a mounter appears during the extraction -> the swap re-check refuses, data/ untouched, data.new complete
reset; export FAKE_MOUNT=$LIVE FAKE_RESTART=1; : > "$T/state/stopped"
out="$(run)"; rc=$?
ck "mounter appearing before the swap refused" "$([ "$rc" != 0 ] && echo yes)" "yes"
has "re-check message" "$out" "mount data/ again"
ck "re-check: data/ untouched, data.new kept" "$(bld) $([ -d "$R/data.new" ] && echo kept)" "70000 kept"
unset FAKE_MOUNT FAKE_RESTART

# --- update-client.sh --check: realmlist gamebuild -----------------------------------------------
mkdir -p "$T/csrc/Data"
cp "$R/client/.build.info" "$T/csrc/.build.info"
chk() { (cd "$R" && WOW_CLIENT_SRC="$T/csrc" OBSERVE="$1" ./update-client.sh --check 2>&1 | grep '^realmlist'); }
printf '#!/usr/bin/env bash\nprintf "gamebuild\\n70391\\n"\n' > "$T/obs-ok"
printf '#!/usr/bin/env bash\nprintf "gamebuild\\n69933\\n"\n' > "$T/obs-old"
printf '#!/usr/bin/env bash\necho "db is not running" >&2\nexit 1\n' > "$T/obs-down"
chmod +x "$T"/obs-*
has "realmlist match" "$(chk "$T/obs-ok")" "70391 (matches client 70391)"
has "realmlist mismatch" "$(chk "$T/obs-old")" "69933 MISMATCHES client 70391"
ck "realmlist live db down" "$(chk "$T/obs-down" | sed 's/^realmlist *: //')" "unknown (live db not reachable)"

# --- stack.sh new's build gate helper: the newest build_info row of a rev ------------------------
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null
G="$T/core"; git init -q -b master "$G"; mkdir -p "$G/sql/updates/auth/master"
cat > "$G/sql/updates/auth/master/2026_09_19_00_auth.sql" <<'SQL'
INSERT INTO `build_info` (`build`,`majorVersion`,`minorVersion`,`bugfixVersion`,`hotfixVersion`) VALUES
(69933,12,1,0,NULL);
INSERT INTO `build_auth_key` VALUES
(69933,'Mac',1);
SQL
git -C "$G" add . && git -C "$G" commit -qm a && git -C "$G" tag old
cat > "$G/sql/updates/auth/master/2026_10_14_00_auth.sql" <<'SQL'
DELETE FROM `build_info` WHERE `build` IN (70391);
INSERT INTO `build_info` (`build`,`majorVersion`,`minorVersion`,`bugfixVersion`,`hotfixVersion`) VALUES
(70391,12,1,5,NULL);
SQL
git -C "$G" add . && git -C "$G" commit -qm b
# shellcheck source=/dev/null
source "$R/tools/stack/lib.sh"
ck "rev_expected_build old rev" "$(rev_expected_build "$G" old)" "69933"
ck "rev_expected_build tip" "$(rev_expected_build "$G" HEAD)" "70391"
ck "rev_expected_build unknown rev" "$(rev_expected_build "$G" nope)" ""
exit "$fail"
