#!/usr/bin/env bash
#
# selftest.sh - the `wow-bot-config` CLI contract, offline (no docker, no network).
#
#   list                 -> every Key = value; --grep filters; --json
#   show                 -> the key's comment block + value line; a key that shares a block still gets it
#   show <missing>       -> exit 2
#   search               -> matches the key name or its comment block
#   where                -> the literal key's read sites under trinitycore/src
#   files                -> reports which of the three paths exist
#   --root before/after  -> both resolve
#   drift                -> missing / unread / renamed / default / conflict findings, a prefix-built read and a
#                           wrapper read are not flagged; exit 1 on drift, 0 clean, 2 on a usage error
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../wow-bot-config"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
F="$TMP/fixture"
mkdir -p "$F/configs/bots.d" "$F/trinitycore/src"

cat >"$F/configs/bots.d/bots.conf" <<'CONF'
[worldserver]

#
#    Bot.Enabled
#        Description: Start the framework at world startup.
#        Default:     0

Bot.Enabled = 1

#
#    Bot.Race / Bot.Class
#        Description: the test bot's race and class.
#        Default:     1 / 1

Bot.Race = 1
Bot.Class = 1
CONF

cat >"$F/trinitycore/src/fake.cpp" <<'CPP'
bool f() { return sConfigMgr->GetBoolDefault("Bot.Enabled", false); }
bool g() { return sConfigMgr->GetBoolDefault("Bot.Class", 1); }
CPP

# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
R=("$TOOL" --root "$F")

# ------------------------------------------------------------------ list
run "${R[@]}" list
exit_is "list exits 0" 0 "$RC"
contains "list prints a key and value" "Bot.Enabled = 1" "$OUT"
contains "list counts the keys" "3 key(s)" "$OUT"
run "${R[@]}" list --grep '^Bot\.Race'
contains "list --grep filters" "Bot.Race = 1" "$OUT"
absent "list --grep drops others" "Bot.Enabled" "$OUT"

# ------------------------------------------------------------------ show
run "${R[@]}" show Bot.Enabled
exit_is "show exits 0" 0 "$RC"
contains "show prints the block" "Start the framework at world startup" "$OUT"
contains "show prints the value line" "Bot.Enabled = 1" "$OUT"
run "${R[@]}" show Bot.Class
contains "a shared block is found from its last key" "test bot's race and class" "$OUT"
run "${R[@]}" show Bot.Nope
exit_is "an unknown key is a usage error" 2 "$RC"
run "${R[@]}" show bot.enabled
contains "show is case-insensitive" "Start the framework" "$OUT"
run "${R[@]}" show Bot.Enabled --json
contains "show --json carries the block" '"block"' "$OUT"

# ------------------------------------------------------------------ search
run "${R[@]}" search race
contains "search reads the comment block" "Bot.Race" "$OUT"
run "${R[@]}" search '('
exit_is "a bad regex is a usage error" 2 "$RC"

# ------------------------------------------------------------------ where
run "${R[@]}" where Bot.Class
exit_is "where exits 0" 0 "$RC"
contains "where finds the read site" "fake.cpp" "$OUT"
contains "where names the key" "Bot.Class" "$OUT"

# ------------------------------------------------------------------ files
run "${R[@]}" files
contains "files names the conf" "configs/bots.d/bots.conf" "$OUT"
contains "files reports the missing .dist" "missing trinitycore/src/server/worldserver/worldserver.conf.dist" "$OUT"

# ------------------------------------------------------------------ root placement
run "$TOOL" --root "$F" list --grep Enabled
exit_is "root before the subcommand resolves" 0 "$RC"
run "$TOOL" list --root "$F" --grep Enabled
exit_is "root after the subcommand resolves" 0 "$RC"

# ------------------------------------------------------------------ missing conf
mkdir -p "$TMP/empty"
run "$TOOL" --root "$TMP/empty" list
exit_is "a missing conf is a usage error" 2 "$RC"

# ------------------------------------------------------------------ drift
# A fake src dir read by --src; the conf seeds every kind of finding.
D="$TMP/drift"
mkdir -p "$D/src/Bots"
cat >"$D/src/Bots/reads.cpp" <<'CPP'
// sConfigMgr->GetBoolDefault("Bot.InComment", true) is not a read
namespace { float Cfg(char const* key, float def) { return sConfigMgr->GetFloatDefault(key, def); } }
void f()
{
    sConfigMgr->GetBoolDefault("Bot.Read.Both", true);
    sConfigMgr->GetIntDefault("Bot.Read.Missing", 5);
    sConfigMgr->GetIntDefault("Bot.Read.Mismatch", 10);
    sConfigMgr->GetFloatDefault("Bot.Read.Numeric", 2.0f);
    sConfigMgr->GetBoolDefault("Bot.Read.Bool", true);
    sConfigMgr->GetIntDefault("Bot.Read.NonLiteral", SOME_CONSTANT);
    sConfigMgr->GetIntDefault("Bot.Read.Conflict", 1);
    sConfigMgr->GetIntDefault(
        "Bot.Read.Conflict", 2);
    float w = Cfg("Bot.Read.Wrapped", 7.0f);
    std::string const prefix = "Bot.Built." + name + ".";
    sConfigMgr->GetStringDefault(prefix + "Maps", "");
}
static constexpr std::pair<char const*, char const*> RENAMED_KEYS[] =
{
    { "Bot.Old.Name",  "Bot.New.Name" },
    { "Bot.Old.Other", "Bot.Read.Both" },
};
void g() { sConfigMgr->GetBoolDefault("Bot.New.Name", false); }
CPP
cat >"$D/drift.conf" <<'CONF'
#
#    Bot.Read.Both
#        Default:     1 - (Enabled)

Bot.Read.Both = 0

#
#    Bot.Read.Mismatch
#        Default:     11

Bot.Read.Mismatch = 10

#
#    Bot.Read.Numeric
#        Default:     2

Bot.Read.Numeric = 2.0

Bot.Read.Bool = 1
Bot.Read.NonLiteral = 3
Bot.Read.Conflict = 1
Bot.Read.Wrapped = 7
Bot.Built.Alpha.Maps = "1 2"
Bot.Unread.Key = 1
Bot.Old.Name = 1
Bot.New.Name = 1
CONF
# the clean pair: every key read, one tuned value over a different default, nothing seeded
cat >"$D/clean.conf" <<'CONF'
#
#    Bot.Read.Both
#        Default:     1 - (Enabled)

Bot.Read.Both = 0
Bot.Read.Numeric = 2
Bot.Read.Bool = true
Bot.Read.Wrapped = 7
Bot.Built.Alpha.Maps = "1 2"
Bot.New.Name = 1
CONF
cat >"$D/clean.cpp" <<'CPP'
void f()
{
    sConfigMgr->GetBoolDefault("Bot.Read.Both", true);
    sConfigMgr->GetFloatDefault("Bot.Read.Numeric", 2.0f);
    sConfigMgr->GetBoolDefault("Bot.Read.Bool", 1);
    sConfigMgr->GetFloatDefault("Bot.Read.Wrapped", 7.0f);
    sConfigMgr->GetStringDefault("Bot.Built." + n + ".Maps", "");
    sConfigMgr->GetBoolDefault("Bot.New.Name", false);
}
CPP
mkdir -p "$D/cleansrc"
mv "$D/clean.cpp" "$D/cleansrc/"

run "$TOOL" drift --src "$D/src" --conf "$D/drift.conf"
exit_is "drift with findings exits 1" 1 "$RC"
contains "drift: a read the conf lacks" "$(printf 'missing\tBot.Read.Missing\t')" "$OUT"
contains "drift: a conf key nothing reads" "$(printf 'unread\tBot.Unread.Key\t')" "$OUT"
contains "drift: an old name in the conf" "$(printf 'renamed\tBot.Old.Name\tBot.Old.Name -> Bot.New.Name')" "$OUT"
contains "drift: a Default: comment that differs" "$(printf 'default\tBot.Read.Mismatch\tDefault: comment 11, C++ 10')" "$OUT"
absent "drift: Default: 1 equals a C++ true" "Bot.Read.Both" "$OUT"
contains "drift: one key, two C++ defaults" "$(printf 'conflict\tBot.Read.Conflict\t')" "$OUT"
absent "drift: 1 equals 1.0 (no finding)" "Bot.Read.Numeric" "$OUT"
absent "drift: a prefix-built read is read" "Bot.Built.Alpha.Maps" "$OUT"
absent "drift: a wrapper read is read" "Bot.Read.Wrapped" "$OUT"
absent "drift: a non-literal default is skipped" "Bot.Read.NonLiteral" "$OUT"
absent "drift: an old name is not a missing read" "missing	Bot.Old" "$OUT"
absent "drift: a commented-out read is not a read" "Bot.InComment" "$OUT"
absent "drift: a tuned value line is not a default mismatch" "Bot.Read.Bool" "$OUT"
run "$TOOL" drift --src "$D/src" --conf "$D/drift.conf" --json
exit_is "drift --json exits 1" 1 "$RC"
contains "drift --json carries the kind" '"kind": "unread"' "$OUT"

run "$TOOL" drift --src "$D/cleansrc" --conf "$D/clean.conf"
exit_is "a clean drift exits 0" 0 "$RC"
check "a clean drift prints nothing" "" "$OUT"
run "$TOOL" drift --src "$D/nope" --conf "$D/clean.conf"
exit_is "drift with a missing --src is a usage error" 2 "$RC"

finish
