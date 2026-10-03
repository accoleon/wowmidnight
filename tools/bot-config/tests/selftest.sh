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

FAILED=0
check() { if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected: %s\n      actual  : %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi; }
contains() { case "$3" in *"$2"*) printf 'PASS  %s\n' "$1" ;;
    *) printf 'FAIL  %s\n      missing: %s\n      in     : %s\n' "$1" "$2" "$3" >&2; FAILED=1 ;; esac; }
absent() { case "$3" in *"$2"*) printf 'FAIL  %s\n      unexpected: %s\n' "$1" "$2" >&2; FAILED=1 ;;
    *) printf 'PASS  %s\n' "$1" ;; esac; }
exit_is() { if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected exit %s, got %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi; }
run() { OUT="$("$@" 2>&1)" && RC=0 || RC=$?; }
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

if [ "$FAILED" = "0" ]; then echo "selftest OK"; else echo "selftest FAILED" >&2; fi
exit "$FAILED"
