#!/usr/bin/env bash
# selftest.sh - tools/usage/usage offline: temp WOW_STATE_DIR, synthetic status-line JSON, no model calls.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../usage"
ROADMAP="$HERE/../../roadmap/roadmap"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export WOW_STATE_DIR="$TMP/state"
mkdir -p "$WOW_STATE_DIR"
IN="$WOW_STATE_DIR/statusline-input.json"
NOW="$(date +%s)"

# put_input <h5%> <h5 resets_in_s> <wk%> <wk resets_in_s>
put_input() {
    printf '{"rate_limits":{"five_hour":{"used_percentage":%s,"resets_at":%s},"seven_day":{"used_percentage":%s,"resets_at":%s}}}' \
        "$1" "$((NOW + $2))" "$3" "$((NOW + $4))" >"$IN"
}
route() { run "$TOOL" route "$@"; }
DAY=86400
WK_HALF=$((DAY * 7 / 2)) # weekly window half over: linear pace 50%

put_input 26 9060 50 $WK_HALF
run "$TOOL" now; exit_is "now exits 0" 0 "$RC"
contains "now shows 5h" "5h 26% (resets 2h" "$OUT"
contains "now shows wk" "wk 50% (resets 3d" "$OUT"
contains "now shows age" "reading " "$OUT"
absent "fresh reading does not warn" "warning" "$OUT"
touch -d '10 minutes ago' "$IN"
run "$TOOL" now; contains "stale reading warns" "warning: reading is" "$OUT"
run "$TOOL" now --json; contains "json carries h5" '"h5": 26.0' "$OUT"

echo '{"model":{}}' >"$IN"
run "$TOOL" now; exit_is "no rate_limits -> 3" 3 "$RC"; contains "says unavailable" "unavailable" "$OUT"
rm -f "$IN"
run "$TOOL" route tooling; exit_is "no file -> 3" 3 "$RC"

# ---- mark / delta
put_input 26 9060 8 $((DAY * 3))
run "$TOOL" mark 77 start; exit_is "mark start" 0 "$RC"
run "$TOOL" mark 77 show; contains "mark show has h5" '"h5": 26.0' "$OUT"
put_input 31 9060 9 $((DAY * 3))
run "$TOOL" delta 77; check "delta text" "pro 5h 26→31% wk 8→9%" "$OUT"
put_input 3 18000 9 $((DAY * 3))
run "$TOOL" delta 77; contains "5h reset handled" "5h window reset during run" "$OUT"; absent "no negative delta" "→3%" "$OUT"
run "$TOOL" delta 999; exit_is "delta without mark -> 2" 2 "$RC"

# ---- handback: the run/after split (hooks run `usage handback` with no item)
rm -rf "$WOW_STATE_DIR/usage-marks"
run "$TOOL" handback; exit_is "handback with no marks -> 0" 0 "$RC"; check "handback with no marks is silent" "" "$OUT"
put_input 30 9060 8 $((DAY * 3))
run "$TOOL" mark 78 start
put_input 31 9060 8 $((DAY * 3))
run "$TOOL" handback; contains "handback names the item" "handback 78: 5h 31%" "$OUT"
put_input 32 9060 9 $((DAY * 3))
run "$TOOL" handback; exit_is "second handback" 0 "$RC"
put_input 34 9060 9 $((DAY * 3))
run "$TOOL" delta 78
check "delta split" "pro 5h 30→34% wk 8→9% (run 5h 30→32% wk 8→9%, after 5h 32→34% wk 9→9%)" "$OUT"
run "$TOOL" handback 999; exit_is "handback unknown item -> 2" 2 "$RC"
rm -f "$WOW_STATE_DIR/usage-marks/78.json"

# ---- route bands (on pace unless wk is changed)
put_input 10 9000 50 $WK_HALF; route 20; check "30 <65 -> sonnet" "sonnet" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 20; check "70 in [65,80) -> deepseek" "deepseek" "${OUT%%:*}"
put_input 70 9000 50 $WK_HALF; route 20; check "90 >=80 -> main-only" "main-only" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 14; check "64 -> sonnet" "sonnet" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 15; check "65 -> deepseek" "deepseek" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 29; check "79 -> deepseek" "deepseek" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 30; check "80 -> main-only" "main-only" "${OUT%%:*}"
put_input 10 9000 50 $WK_HALF; route tooling; contains "named estimate tooling" "est 5%" "$OUT"
route slice; contains "named estimate slice" "est 5%" "$OUT"
route followup; contains "named estimate followup" "est 2%" "$OUT"
# ahead of pace (wk 70 vs 50): fill 50, so 40+20=60 -> deepseek (sonnet at fill 65)
put_input 40 9000 70 $WK_HALF; route 20; check "ahead of pace -> fill 50" "deepseek" "${OUT%%:*}"; contains "reason names ahead" "ahead of" "$OUT"
# behind pace + 5h reset in 30 min: fill 75, so 60+10=70 -> sonnet (deepseek at fill 65)
put_input 60 1800 20 $WK_HALF; route 10; check "behind + reset soon -> fill 75" "sonnet" "${OUT%%:*}"
put_input 60 9000 20 $WK_HALF; route 10; check "behind, reset far -> fill 65" "deepseek" "${OUT%%:*}"
route 5 --json; contains "route json" '"route": "deepseek"' "$OUT"
run "$TOOL" route bogus; exit_is "bad estimate -> 2" 2 "$RC"

# ---- pi cost
J="$TMP/pi.jsonl"
cat >"$J" <<'EOT'
{"type":"session","id":"x"}
{"type":"message","message":{"role":"system","content":""}}
{"type":"message","message":{"role":"assistant","model":"deepseek-flash","usage":{"cost":{"total":0.01}}}}
not json
{"type":"message_end","message":{"role":"assistant","model":"deepseek-flash","usage":{"cost":{"total":0.0025}}}}
{"type":"message_update","message":{"role":"assistant","usage":{"cost":{"total":5}}}}
EOT
run "$TOOL" pi "$J"; check "pi cost sum" 'delegate cost: $0.0125, 2 calls, model deepseek-flash' "$OUT"
run "$TOOL" pi "$TMP/missing.jsonl"; contains "pi missing -> unavailable" "unavailable" "$OUT"

# ---- roadmap record --commit hook, in a throwaway git repo with a tool-built master
R="$TMP/repo"
mkdir -p "$R"
git -C "$R" init -q
git -C "$R" config user.email t@t
git -C "$R" config user.name t
"$ROADMAP" --root "$R" import - >/dev/null <<'EOT'
{"num": 10, "qualifier": "", "aliases": "", "lifecycle": "open", "verified": "no", "priority": 3, "depends_on": [], "note": "", "what": "a thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 11, "qualifier": "", "aliases": "", "lifecycle": "open", "verified": "no", "priority": 3, "depends_on": [], "note": "", "what": "b thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
EOT
put_input 26 9060 8 $((DAY * 3))
run "$TOOL" mark 10 start
put_input 31 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "did it" --commit; exit_is "record with mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "evidence has delta" "did it; pro 5h 26→31% wk 8→9% [mark " "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=0; else RC=1; fi; exit_is "open item keeps the mark" 0 "$RC"
run "$TOOL" handback
put_input 33 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "landed" --commit; exit_is "second record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "segment rewritten in place" "did it; pro 5h 26→33% wk 8→9% (run 5h 26→31% wk 8→9%, after 5h 31→33% wk 9→9%) [mark " "$OUT"
check "one segment per mark" "1" "$(grep -o 'pro 5h' <<<"$OUT" | wc -l | tr -d ' ')"
put_input 34 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --lifecycle delivered --commit; exit_is "delivering record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "final segment" "pro 5h 26→34%" "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=1; else RC=0; fi; exit_is "delivered consumes the mark" 0 "$RC"
run "$ROADMAP" --root "$R" record 11 --append-evidence "plain" --commit; exit_is "record without mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 11 --fields delivered
absent "no delta without mark" "pro 5h" "$OUT"
run "$TOOL" mark 11 start
run "$ROADMAP" --root "$R" record 11 --append-evidence "more" --no-usage --commit; exit_is "--no-usage record" 0 "$RC"
run "$ROADMAP" --root "$R" show 11 --fields delivered
absent "--no-usage skips delta" "pro 5h" "$OUT"
[ -e "$WOW_STATE_DIR/usage-marks/11.json" ]; exit_is "--no-usage keeps mark" 0 "$?"
rm -f "$IN"
run "$ROADMAP" --root "$R" record 11 --append-evidence "nodata" --commit; exit_is "record with mark but no data" 0 "$RC"

finish usage
