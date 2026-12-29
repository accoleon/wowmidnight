#!/usr/bin/env bash
#
# tsan.sh - tools/tsan/tsan's report reading, offline: a fake `docker` serves a canned worldserver log
# (`docker logs`) and a canned llvm-symbolizer (`docker exec -i … llvm-symbolizer-19`). A race whose
# access is in a Bots function fails; an upstream race a Bots function only reached passes; a duplicate
# counts once; a suppressions.txt entry turns the failure into a suppressed line; an entry without a
# reason is a usage error. No stack, no build (~1 s after uv's env is cached).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fails=0
ok() { printf 'ok   %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }

mkdir -p "$TMP/tool" "$TMP/bin"
cp "$ROOT/tools/tsan/tsan" "$TMP/tool/tsan"
chmod +x "$TMP/tool/tsan"

ESC=$'\x1b'
cat >"$TMP/log" <<LOG
2026-11-07 boot line
${ESC}[1m${ESC}[31mWARNING: ThreadSanitizer: data race (pid=1)${ESC}[0m
  Write of size 8 at 0x1 by thread T3:
    #0 <null> <null> (worldserver+0x10) (BuildId: aa)
    #1 <null> <null> (worldserver+0x11) (BuildId: aa)

  Previous write of size 8 at 0x1 by main thread:
    #0 <null> <null> (worldserver+0x12) (BuildId: aa)

  Thread T3 (tid=9, running) created by main thread at:
    #0 <null> <null> (worldserver+0x40) (BuildId: aa)

SUMMARY: ThreadSanitizer: data race (/usr/local/bin/worldserver+0x10) (BuildId: aa)
WARNING: ThreadSanitizer: data race (pid=1)
  Write of size 8 at 0x1 by thread T4:
    #0 <null> <null> (worldserver+0x10) (BuildId: aa)
    #1 <null> <null> (worldserver+0x11) (BuildId: aa)

  Previous write of size 8 at 0x1 by main thread:
    #0 <null> <null> (worldserver+0x12) (BuildId: aa)

SUMMARY: ThreadSanitizer: data race (/usr/local/bin/worldserver+0x10) (BuildId: aa)
WARNING: ThreadSanitizer: data race (pid=1)
  Read of size 8 at 0x2 by thread T5:
    #0 <null> <null> (worldserver+0x20) (BuildId: aa)
    #1 <null> <null> (worldserver+0x21) (BuildId: aa)

  Previous write of size 8 at 0x2 by thread T6:
    #0 <null> <null> (worldserver+0x22) (BuildId: aa)

SUMMARY: ThreadSanitizer: data race (/usr/local/bin/worldserver+0x20) (BuildId: aa)
LOG

# The symbolizer: 0x10 is std::map::operator[] (a system header) inlined into BotProbe::Tick, so the
# write's innermost project frame is the Bots function; 0x20 is upstream code a Bots caller (0x21) reached.
cat >"$TMP/bin/docker" <<'PY'
#!/usr/bin/env python3
import json, sys
TABLE = {
    "0x10": [["std::map<int,int>::operator[](int const&)", "/usr/include/c++/14/bits/stl_map.h", 511],
             ["BotProbe::Tick()", "/src/src/server/game/Bots/BotProbe.cpp", 12]],
    "0x11": [["BotAI::UpdateAI(unsigned int)", "/src/src/server/game/Bots/BotAI.cpp", 360]],
    "0x12": [["BotMgr::Update(unsigned int)", "/src/src/server/game/Bots/BotMgr.cpp", 255]],
    "0x20": [["RealmList::GetCurrentRealmId() const", "/src/src/server/shared/Realm/RealmList.cpp", 221]],
    "0x21": [["BotQuestMgr::ActSegEnd()", "/src/src/server/game/Bots/BotQuestMgr.cpp", 6021]],
    "0x22": [["RealmList::UpdateRealms()", "/src/src/server/shared/Realm/RealmList.cpp", 197]],
}
if sys.argv[1] == "logs":
    sys.stdout.write(open(__import__("os").environ["FAKE_LOG"]).read())
    sys.exit(0)
for line in sys.stdin:
    a = line.strip()
    rows = TABLE.get(a, [["??", "??", 0]])
    print(json.dumps({"Address": a, "Symbol": [{"FunctionName": f, "FileName": p, "Line": n} for f, p, n in rows]}))
PY
chmod +x "$TMP/bin/docker"

run() { PATH="$TMP/bin:$PATH" FAKE_LOG="$TMP/log" "$TMP/tool/tsan" report --container x --builder y --obj z 2>&1; }

out=$(run); rc=$?
if [ "$rc" = 1 ]; then ok "a race whose access is in a Bots function exits 1"; else bad "exit $rc, want 1: $out"; fi
if grep -q "3 report(s), 2 distinct: 1 in the bot framework, 0 suppressed, 1 upstream only" <<<"$out"; then ok "the duplicate counts once; the reached upstream race is upstream only"; else bad "summary: $out"; fi
if grep -q "tsan: upstream: .*RealmList.cpp:" <<<"$out"; then ok "an upstream race is named by its innermost frames"; else bad "upstream: $out"; fi
if grep -q "BotProbe::Tick()  server/game/Bots/BotProbe.cpp:12" <<<"$out"; then ok "the failing report names the Bots frame with its file:line"; else bad "frame: $out"; fi

printf 'BotProbe::Tick  the probe map is per-thread in this fixture\n' >"$TMP/tool/suppressions.txt"
out=$(run); rc=$?
if [ "$rc" = 0 ] && grep -q "suppressed (the probe map is per-thread in this fixture)" <<<"$out"; then ok "a suppressions.txt entry turns the failure into a suppressed line"; else bad "suppressed: rc $rc $out"; fi

printf 'BotProbe::Tick\n' >"$TMP/tool/suppressions.txt"
out=$(run); rc=$?
if [ "$rc" = 2 ] && grep -q "has no reason" <<<"$out"; then ok "a reason-less suppression is a usage error"; else bad "reasonless: rc $rc $out"; fi

if [ "$fails" = 0 ]; then echo "tsan: all assertions passed"; else echo "tsan: $fails failed"; exit 1; fi
