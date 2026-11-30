#!/usr/bin/env bash
#
# parse-selftest.sh - fixture cases for tools/stack/parse.py (stack.sh / dev-loop parsing) and the
# four tools/client/*.py helpers lifted out of client.sh (item 394). Offline, stdlib python only.
#
# Usage: tools/stack/tests/parse-selftest.sh
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
P="$ROOT/tools/stack/parse.py"; C="$ROOT/tools/client"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
pass=0; fail=0
eq() { # eq <name> <want> <got>
    if [ "$2" = "$3" ]; then pass=$((pass+1)); else fail=$((fail+1)); printf 'FAIL %s\n  want: %q\n  got:  %q\n' "$1" "$2" "$3"; fi
}
rc() { # rc <name> <want-rc> <cmd...>
    local n="$1" w="$2"; shift 2; "$@" >/dev/null 2>&1; eq "$n rc" "$w" "$?"
}

# GUIDE_TABLES (stack.sh) covers every table the guide compiler's build SQL inserts into
want="$(grep -oE 'INSERT INTO bot_[a-z_]+' "$ROOT/tools/guide-compiler/compile_guides.py" | awk '{print $3}' | sort -u)"
have="$(sed -n '/^GUIDE_TABLES=(/,/)/p' "$ROOT/stack.sh" | grep -oE 'bot_[a-z_]+' | sort -u)"
eq guide-tables-nonempty "yes" "$([ -n "$want" ] && echo yes || echo no)"
eq guide-tables-cover-compiler "" "$(comm -23 <(printf '%s\n' "$want") <(printf '%s\n' "$have") | tr '\n' ' ')"

# guide-fingerprint
eq fp-two "1,2," "$(printf 'characters.a\t1\ncharacters.b\t2\n' | python3 "$P" guide-fingerprint)"
eq fp-empty "" "$(printf '' | python3 "$P" guide-fingerprint)"

# schema-catchup: a column and a table the target lacks; a column it has is left alone
printf 'a\tid\na\ttxt\n' > "$T/cols"
# shellcheck disable=SC2016  # the backticks are SQL identifier quotes
src='a\tCREATE TABLE `a` (\\n  `id` int NOT NULL,\\n  `txt` varchar(9) DEFAULT NULL,\\n  `spell_id` int unsigned DEFAULT NULL COMMENT '"'"'x\\\\ty'"'"',\\n  PRIMARY KEY (`id`)\\n) ENGINE=InnoDB\nb\tCREATE TABLE `b` (\\n  `id` int NOT NULL\\n) ENGINE=InnoDB\n'
# shellcheck disable=SC2016,SC2059  # backticks are SQL quotes; $src is the printf fixture format
eq sc-add "$(printf '%s\n' 'ALTER TABLE `a` ADD COLUMN `spell_id` int unsigned DEFAULT NULL COMMENT '"'"'x\ty'"'"';' \
    'CREATE TABLE IF NOT EXISTS `b` (' '  `id` int NOT NULL' ') ENGINE=InnoDB;')" \
    "$(printf "$src" | python3 "$P" schema-catchup --target-columns "$T/cols")"
printf 'a\tid\na\ttxt\na\tspell_id\nb\tid\n' > "$T/cols"
# shellcheck disable=SC2059  # $src is the printf fixture format
eq sc-none "" "$(printf "$src" | python3 "$P" schema-catchup --target-columns "$T/cols")"

# queue-state: the latest row (highest id) for the branch; none, another branch, bad JSON and a non-list give nothing
eq qs-latest "failed" "$(printf '[{"id":1,"branch":"b","state":"landed"},{"id":3,"branch":"b","state":"failed"},{"id":2,"branch":"b","state":"landed"}]' | python3 "$P" queue-state --branch b)"
eq qs-other "" "$(printf '[{"id":1,"branch":"a","state":"landed"}]' | python3 "$P" queue-state --branch b)"
eq qs-bad "" "$(printf 'not json' | python3 "$P" queue-state --branch b)"
eq il-found "delivered" "$(printf '5\tverified\tP1\n77\tdelivered\tP2\n' | python3 "$P" item-lifecycle --item 77)"
eq il-exact "" "$(printf '777\tdelivered\tP2\n' | python3 "$P" item-lifecycle --item 77)"
eq il-empty "" "$(printf '' | python3 "$P" item-lifecycle --item 77)"
eq qs-notlist "" "$(printf '{"branch":"b","state":"landed"}' | python3 "$P" queue-state --branch b)"

# world-port
eq wp-found "8085" "$(printf '# c\nWorldServerPort = 8085\nOther=1\n' | python3 "$P" world-port)"
eq wp-tight "0" "$(printf 'WorldServerPort=0\r\n' | python3 "$P" world-port)"
eq wp-none "" "$(printf 'RealmID = 1\n#WorldServerPort = 8085\n' | python3 "$P" world-port)"
eq wp-empty "" "$(printf '' | python3 "$P" world-port)"
eq wp-first "1" "$(printf 'WorldServerPort = 1\nWorldServerPort = 2\n' | python3 "$P" world-port)"

# kib-delta / template-delta
eq kib "2" "$(python3 "$P" kib-delta --before 100 --after 2148)"
eq kib-neg "-2" "$(python3 "$P" kib-delta --before 4000 --after 1952)"
eq td-shared $'delta_kib=1\ndelta_pct=0\nshared=1' \
    "$(python3 "$P" template-delta --before 0 --after 1024 --datadir-bytes $((1<<30)))"
eq td-copied $'delta_kib=1048576\ndelta_pct=100\nshared=0' \
    "$(python3 "$P" template-delta --before 0 --after $((1<<30)) --datadir-bytes $((1<<30)))"
eq td-zero $'delta_kib=5\ndelta_pct=?\nshared=0' \
    "$(python3 "$P" template-delta --before 0 --after 5120 --datadir-bytes 0)"

# build-jobs
eq bj-0 "28" "$(python3 "$P" build-jobs --busy 0)"
eq bj-1 "28" "$(python3 "$P" build-jobs --busy 1)"
eq bj-5 "8" "$(python3 "$P" build-jobs --busy 5)"
eq bj-3 "9" "$(python3 "$P" build-jobs --busy 3)"
eq bj-opt "10" "$(python3 "$P" build-jobs --busy 4 --total 40 --floor 2)"

# client/bar_json_matches.py
b() { printf '%s' "$1" | python3 "$C/bar_json_matches.py" "$2" "$3" >/dev/null 2>&1; echo $?; }
eq bar-field 0 "$(b '{"fields":{"hp":"24"}}' hp 24)"
eq bar-top 0 "$(b '{"version":3}' version 3)"
eq bar-miss 1 "$(b '{"fields":{"hp":5}}' hp 6)"
eq bar-absent 1 "$(b '{"fields":{}}' hp 6)"
eq bar-notok 2 "$(b '{"ok":false}' hp 6)"
eq bar-bad 2 "$(b 'nope' hp 6)"
eq bar-str 0 "$(b '{"fields":{"s":"abc"}}' s abc)"

# client/json_pretty.py
printf '{"a":[1,2]}' > "$T/raw"
out="$(python3 "$C/json_pretty.py" "$T/raw" "$T/o.json")"
eq jp-rc 0 "$?"
eq jp-print "$(python3 -c 'import json;print(json.dumps({"a":[1,2]},indent=2))')" "$out"
eq jp-file '{"a": [1, 2]}' "$(python3 -c 'import json,sys;print(json.dumps(json.load(open(sys.argv[1]))))' "$T/o.json")"
printf 'x' > "$T/bad"; rc jp-bad 1 python3 "$C/json_pretty.py" "$T/bad" "$T/o2.json"

# client/savedvars_extract.py
printf 'WowTestHarnessDB = {\n["json"] = "{\\"k\\":1}",\n}\n' > "$T/sv.lua"
out="$(python3 "$C/savedvars_extract.py" "$T/sv.lua" "$T/sv.json")"
eq sv-rc 0 "$?"
eq sv-print $'{\n  "k": 1\n}' "$out"
eq sv-file $'{\n  "k": 1\n}' "$(cat "$T/sv.json")"
printf 'nothing\n' > "$T/none.lua"; rc sv-none 1 python3 "$C/savedvars_extract.py" "$T/none.lua" "$T/n.json"

# client/ops_json.py
j="$(python3 "$C/ops_json.py" "$ROOT" 'shot|<slice>|take a shot' 'x|y')"
eq ops-rc 0 "$?"
eq ops-json "client.sh shot <slice> take a shot x" \
    "$(printf '%s' "$j" | python3 -c 'import json,sys;d=json.load(sys.stdin);o=d["ops"];print(d["program"],o[0]["op"],o[0]["args"],o[0]["summary"],o[1]["op"])')"

printf 'parse-selftest: %d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
