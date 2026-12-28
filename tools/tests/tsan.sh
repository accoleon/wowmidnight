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

run() { PATH="$TMP/bin:$PATH" FAKE_LOG="$TMP/log" "$TMP/tool/tsan" report --container x --builder y 2>&1; }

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

# `needs`: the diff's shared-state declarations decide whether a landing runs the gate.
G="$TMP/repo"
git init -q -b bots "$G"
mkdir -p "$G/src/server/game/Bots" "$G/src/server/game/Maps"
printf 'class BotFooMgr\n{\n    int _count = 0;\n};\n' >"$G/src/server/game/Bots/BotFooMgr.h"
printf 'void BotAI::Tick()\n{\n    int x = 1;\n}\n' >"$G/src/server/game/Bots/BotAI.cpp"
printf '// map\n' >"$G/src/server/game/Maps/Map.cpp"
gitc() { git -C "$G" -c user.name=t -c user.email=t@t "$@"; }
gitc add -A && gitc commit -qm base
step() {   # step <expected rc> <label> <file> <content>: commit the change, ask `needs` about it
    printf '%b' "$4" >"$G/$3"
    gitc commit -qam "$2"
    "$TMP/tool/tsan" needs --repo "$G" --base HEAD~1 --tip HEAD >"$TMP/needs.out" 2>&1
    local rc=$?
    if [ "$rc" = "$1" ]; then ok "needs: $2 -> rc $rc"; else bad "needs: $2: rc $rc, want $1: $(cat "$TMP/needs.out")"; fi
}
step 1 "a plain logic change in BotAI.cpp" src/server/game/Bots/BotAI.cpp 'void BotAI::Tick()\n{\n    int x = 2;\n}\n'
step 1 "a static constexpr" src/server/game/Bots/BotAI.cpp 'void BotAI::Tick()\n{\n    static constexpr int N = 3;\n}\n'
step 0 "a new manager member" src/server/game/Bots/BotFooMgr.h 'class BotFooMgr\n{\n    int _count = 0;\n    std::map<int, int> _seen;\n};\n'
step 0 "a function-local static map" src/server/game/Bots/BotAI.cpp 'void BotAI::Tick()\n{\n    static std::map<int, int> seen;\n}\n'
step 0 "a mutex" src/server/game/Bots/BotAI.cpp 'void BotAI::Tick()\n{\n    std::lock_guard<std::mutex> g(_m);\n}\n'
printf 'void BotAI::Tick()\n{\n}\n' >"$G/src/server/game/Bots/BotAI.cpp"   # a removed lock is a change of shared state too
gitc commit -qam "drop the mutex"
step 1 "a static function returning a template" src/server/game/Bots/BotAI.cpp 'static std::optional<uint8> DeathCallOf(Player* bot);\nstatic std::vector<Row> const& Rows()\n'
step 1 "a static function with a parameter list over lines" src/server/game/Bots/BotAI.cpp 'static std::size_t Living(Controller& controller, Player* tank,\n    uint32 x);\n'
step 1 "a static const table" src/server/game/Bots/BotAI.cpp 'static Position const RitualPosition = { 6706.72f, -4218.65f };\nstatic char const* const Names[] = { "none" };\n'
step 1 "a thread_local" src/server/game/Bots/BotAI.cpp 'static thread_local std::vector<int> joins;\n'
step 1 "a comment naming a mutex" src/server/game/Bots/BotAI.cpp '// a std::mutex and a static std::map<int, int> are not here\n'
step 0 "a mutable pointer to const" src/server/game/Bots/BotAI.cpp 'static Foo const* current = nullptr;\n'
step 0 "a static container of const pointers" src/server/game/Bots/BotAI.cpp 'static std::vector<Foo const*> table;\n'
step 0 "a static with a constructor argument" src/server/game/Bots/BotAI.cpp 'static std::vector<int> table(10);\n'
step 0 "a static instance" src/server/game/Bots/BotAI.cpp 'static PreyHuntMgr instance;\n'
step 0 "core map code" src/server/game/Maps/Map.cpp '// map, changed\n'

# `after`: one run at a time on the newest recorded tip; a race opens one item; a run that cannot be made keeps its landings.
mkdir -p "$TMP/runtime" "$TMP/tools/lib" "$TMP/tools/tsan"
cp "$ROOT/tools/tsan/tsan" "$TMP/tools/tsan/tsan"
cp "$ROOT/tools/lib/landing_lock.py" "$TMP/tools/lib/"
cat >"$TMP/bin/gate" <<'SH'
#!/bin/bash
echo "gate $2 stack=$WOW_TSAN_STACK" >>"$AFTER_CALLS"
while [ -e "$TMP_DIR/hold" ]; do sleep 0.1; done
cat "$TMP_DIR/gate.out" 2>/dev/null
exit "$(cat "$TMP_DIR/gate.rc" 2>/dev/null || echo 0)"
SH
cat >"$TMP/bin/roadmap" <<'SH'
#!/bin/bash
if [ "$1" = --json ]; then grep -qF "$3" "$TMP_DIR/items" 2>/dev/null && echo '[{"num": 1}]' || echo '[]'; exit 0; fi
printf '%s\n' "$*" >>"$TMP_DIR/items"
echo "add" >>"$AFTER_CALLS"
SH
chmod +x "$TMP/bin/gate" "$TMP/bin/roadmap"
export TMP_DIR="$TMP" AFTER_CALLS="$TMP/after.log"
after() { RUNTIME_ROOT="$TMP/runtime" WOW_TSAN_GATE_CMD="$TMP/bin/gate" WOW_ROADMAP_CMD="$TMP/bin/roadmap" "$TMP/tools/tsan/tsan" after "$@" 2>&1; }
PEND="$TMP/runtime/queue/tsan-pending.json"
: >"$AFTER_CALLS"
out=$(after --base a0 --tip b1 --items 1,2); rc=$?
if [ "$rc" = 0 ] && [ "$(cat "$AFTER_CALLS")" = "gate b1 stack=tsan-after" ] && [ ! -e "$PEND" ]; then ok "after: a clean run covers the landing on its own stack"; else bad "after clean: rc $rc $out"; fi
until_grep() { for _ in $(seq 300); do grep -q "$1" "$2" 2>/dev/null && return; sleep 0.1; done; }   # up to 30 s
: >"$AFTER_CALLS"; touch "$TMP/hold"
after --base b1 --tip c1 --items 3 >/dev/null & until_grep "gate c1" "$AFTER_CALLS"
after --base c1 --tip c2 --items 4 >/dev/null & until_grep '"tip": "c2"' "$PEND"
after --base c2 --tip c3 --items 5 >/dev/null & until_grep '"tip": "c3"' "$PEND"
rm -f "$TMP/hold"; wait
if [ "$(cat "$AFTER_CALLS")" = "$(printf 'gate c1 stack=tsan-after\ngate c3 stack=tsan-after')" ] && [ ! -e "$PEND" ]; then ok "after: landings made during a run share one run on the newest tip"; else bad "after shared: $(cat "$AFTER_CALLS")"; fi
printf 'tsan: race in the bot framework:\n  data race\n    Write of size 8\n      BotProbe::Tick()  server/game/Bots/BotProbe.cpp:12\n' >"$TMP/gate.out"; echo 1 >"$TMP/gate.rc"; : >"$AFTER_CALLS"
after --base c3 --tip d1 --items 6,7 >/dev/null
sed -i 's/cpp:12/cpp:15/' "$TMP/gate.out"
after --base d1 --tip d2 --items 8 >/dev/null
if [ "$(grep -c '^add' "$AFTER_CALLS")" = 1 ] && grep -q "item(s) 6, 7" "$TMP/items" && grep -q -- "--priority 1" "$TMP/items" \
    && grep -q "ThreadSanitizer race: BotProbe::Tick()" "$TMP/items"; then ok "after: a race opens one priority 1 item naming the landed items; the same race again opens none"; else bad "after race: $(cat "$AFTER_CALLS" "$TMP/items")"; fi
echo 2 >"$TMP/gate.rc"; : >"$AFTER_CALLS"
after --base d2 --tip e1 --items 9 >/dev/null; rc=$?
echo 0 >"$TMP/gate.rc"
if [ "$rc" = 2 ] && grep -q '"items": \["9"\]' "$PEND" && out=$(after --base e1 --tip e2 --items 10) && grep -q "item(s) 9, 10" <<<"$out" && [ ! -e "$PEND" ]; then ok "after: a run that could not be made leaves its landings to the next"; else bad "after rc 2: rc $rc $(cat "$PEND" 2>/dev/null) $out"; fi

if [ "$fails" = 0 ]; then echo "tsan: all assertions passed"; else echo "tsan: $fails failed"; exit 1; fi
