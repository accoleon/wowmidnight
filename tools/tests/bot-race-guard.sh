#!/usr/bin/env bash
#
# bot-race-guard.sh - the item-437 guard (trap bot-mgr-shared-container-race) against a tiny fake Bots
# tree: a locked write and a Load/ctor write pass, an unguarded write and a write after the lock's
# scope are findings, an allowlisted member passes, a reason-less allowlist entry fails. Offline,
# stdlib python, ~0.1 s. The real tree is checked too when trinitycore/ exists (a worktree has none).
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
TOOL="$ROOT/tools/bot-race-guard/bot-race-guard"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
B="$TMP/Bots"
mkdir -p "$B"
fails=0
ok() { printf 'ok   %s\n' "$1"; }
bad() { printf 'FAIL %s\n' "$1"; fails=$((fails + 1)); }

cat >"$B/BotGood.h" <<'H'
class BotGood
{
public:
    static BotGood* instance();
    BotGood();
    void Load();
    void Tick(int k);
private:
    std::mutex _m;
    std::map<int, int> _locked;     // written under a lock
    std::set<int> _startup;         // written in Load / ctor only
    int _plain = 0;
};
#define sBotGood BotGood::instance()
H
cat >"$B/BotGood.cpp" <<'H'
#include "BotGood.h"
BotGood::BotGood() { _startup.insert(1); }
void BotGood::Load() { _startup.clear(); _startup.emplace(2); }
void BotGood::Tick(int k)
{
    std::lock_guard<std::mutex> lock(_m);
    _locked[k] = 1;
    if (k) { _locked.erase(k); }
}
H
cat >"$B/BotBad.h" <<'H'
class BotBad
{
public:
    static BotBad* instance();
    void Tick(int k);
    void Late(int k);
    void Stop(int k);
private:
    std::mutex _m;
    std::unordered_map<int, int> _unguarded;
    std::map<int, int> _afterScope;
    std::map<int, int> _allowed;
    std::vector<std::set<int>> _vecOfSets;
};
H
cat >"$B/BotBad.cpp" <<'H'
void BotBad::Tick(int k)
{
    // _unguarded[k] = 5; in a comment is not a write
    _unguarded[k] = 1;
}
void BotBad::Late(int k)
{
    {
        std::scoped_lock guard(_m);
        _afterScope[k] = 1;
    }
    _afterScope.erase(k);
}
void BotBad::Stop(int k)
{
    _allowed.clear();
    _vecOfSets[0].insert(k);
}
H
cat >"$B/NotSingleton.h" <<'H'
class NotSingleton { public: void F(); private: std::map<int,int> _m; };
H
cat >"$B/NotSingleton.cpp" <<'H'
void NotSingleton::F() { _m[1] = 2; }
H

run() { OUT="$("$TOOL" "$@" 2>"$TMP/err")"; RC=$?; }

printf 'BotBad::_allowed  documented in the fixture\n' >"$TMP/allow.txt"
run --bots-dir "$B" --allowlist "$TMP/allow.txt"
if [ "$RC" = 1 ]; then ok "findings exit 1"; else bad "exit $RC, wanted 1"; fi
want=(
    "BotBad.cpp:4 BotBad::_unguarded written in Tick() without a lock"
    "BotBad.cpp:12 BotBad::_afterScope written in Late() without a lock"
    "BotBad.cpp:17 BotBad::_vecOfSets written in Stop() without a lock"
)
for w in "${want[@]}"; do
    if grep -qxF "$w" <<<"$OUT"; then ok "finding: $w"; else bad "missing finding: $w"; fi
done
if [ "$(wc -l <<<"$OUT")" = 3 ]; then ok "exactly 3 finding lines"; else bad "finding count: $OUT"; fi
if grep -q "BotGood\|NotSingleton\|_allowed" <<<"$OUT"; then bad "false positive in: $OUT"; else ok "good/non-singleton/allowlisted members are silent"; fi

run --bots-dir "$B" --allowlist "$TMP/allow.txt" --json
if grep -q '"member": "_unguarded"' <<<"$OUT"; then ok "--json carries the finding"; else bad "--json: $OUT"; fi

printf 'BotBad::_unguarded  fixture reason\nBotBad::_afterScope@Late  fixture reason\nBotBad::_vecOfSets  fixture reason\nBotBad::_allowed  fixture reason\n' >"$TMP/all.txt"
run --bots-dir "$B" --allowlist "$TMP/all.txt"
if [ "$RC" = 0 ] && grep -q "ok (" <<<"$OUT"; then ok "fully allowlisted exits 0"; else bad "allowlisted: rc=$RC $OUT"; fi

printf 'BotBad::_unguarded\nBotBad::_afterScope  r\nBotBad::_vecOfSets  r\nBotBad::_allowed  r\n' >"$TMP/noreason.txt"
run --bots-dir "$B" --allowlist "$TMP/noreason.txt"
if [ "$RC" = 1 ] && grep -q "has no reason" <<<"$OUT"; then ok "reason-less allowlist entry fails"; else bad "no-reason: rc=$RC $OUT"; fi

run --bots-dir "$TMP/missing"
if [ "$RC" = 2 ]; then ok "missing tree exits 2"; else bad "missing tree rc=$RC"; fi
run --bots-dir "$TMP/missing" --if-present
if [ "$RC" = 0 ]; then ok "--if-present skips a missing tree"; else bad "if-present rc=$RC"; fi

REAL="$ROOT/trinitycore/src/server/game/Bots"
if [ -d "$REAL" ]; then
    run --bots-dir "$REAL"
    if [ "$RC" = 0 ]; then ok "real Bots tree is clean against the allowlist"; else bad "real tree: $OUT"; fi
else
    echo "skip real Bots tree (no trinitycore/ in this checkout)"
fi

if [ "$fails" = 0 ]; then echo "bot-race-guard: all assertions passed"; else echo "bot-race-guard: $fails failed"; exit 1; fi
