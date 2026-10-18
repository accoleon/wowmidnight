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
export WOW_TRANSCRIPT_ROOTS="$TMP/projects"   # item 572: never scan the real transcripts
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
printf '{"ts":%s,"h5":12,"wk":40,"h5_resets_at":%s,"wk_resets_at":%s,"usd":1.5,"session_id":"s","model":"m"}\n' \
    "$((NOW - 20))" "$((NOW + 9060))" "$((NOW + WK_HALF))" >"$WOW_STATE_DIR/usage-history.jsonl"
run "$TOOL" now; exit_is "no rate_limits, history present -> 0 (item 574)" 0 "$RC"
contains "falls back to the newest history row" "5h 12% (resets 2h" "$OUT"
rm -f "$IN" "$WOW_STATE_DIR/usage-history.jsonl"
run "$TOOL" route tooling; exit_is "no file -> 3" 3 "$RC"

# ---- mark / delta
put_input 26 9060 8 $((DAY * 3))
run "$TOOL" mark 77 start --route sonnet; exit_is "mark start" 0 "$RC"
run "$TOOL" mark 79 start; exit_is "mark start without --route refused (item 425)" 2 "$RC"
run "$TOOL" mark 77 show; contains "mark show has h5" '"h5": 26.0' "$OUT"
put_input 31 9060 9 $((DAY * 3))
run "$TOOL" delta 77; check "delta text" "pro 5h 26→31% wk 8→9%" "$OUT"
put_input 3 18000 9 $((DAY * 3))
run "$TOOL" delta 77; contains "5h reset handled" "5h window reset during run" "$OUT"; absent "no negative delta" "→3%" "$OUT"
# an early reset keeps resets_at (2026-10-14 plan change: wk 45->0 at an unchanged wk_resets_at): a drop is a reset (item 583)
put_input 50 9060 44 $((DAY * 3)); run "$TOOL" mark 76 start --route sonnet
put_input 2 9060 1 $((DAY * 3))
run "$TOOL" delta 76; check "mid-phase reset at unchanged resets_at: both named" "pro 5h window reset during run wk window reset during run" "$OUT"
run "$TOOL" delta 76 --json
check "mid-phase reset at unchanged resets_at: h5 and wk null" "None None" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; t=json.load(sys.stdin)["total"]; print(t["h5"], t["wk"])')"
run "$TOOL" delta 999; exit_is "delta without mark -> 2" 2 "$RC"

# ---- handback: the run/after split, on the finishing run's own mark only (item 582)
rm -rf "$WOW_STATE_DIR/usage-marks"
run "$TOOL" handback; exit_is "handback without an item -> 2 (item 582)" 2 "$RC"
run "$TOOL" handback --run-end 78; exit_is "run-end handback with no mark -> 0" 0 "$RC"; check "run-end handback with no mark is silent" "" "$OUT"
put_input 30 9060 8 $((DAY * 3))
run "$TOOL" mark 78 start --route sonnet
run "$TOOL" mark 88 start --route sonnet
put_input 31 9060 8 $((DAY * 3))
run "$TOOL" handback 78; check "handback names only its item" "handback 78: 5h 31% wk 8%" "$OUT"
run "$TOOL" mark 88 show; absent "another open mark is untouched (item 582)" '"handback"' "$OUT"
put_input 32 9060 9 $((DAY * 3))
run "$TOOL" handback --run-end 78; exit_is "second handback" 0 "$RC"
put_input 34 9060 9 $((DAY * 3))
run "$TOOL" delta 78
check "delta split" "pro 5h 30→34% wk 8→9% (run 5h 30→32% wk 8→9%, after 5h 32→34% wk 9→9%)" "$OUT"
run "$TOOL" handback 999; exit_is "handback unknown item -> 2" 2 "$RC"
# --hook: the item comes from the SubagentStop payload's agent .meta.json description, else its first prompt
mkdir -p "$TMP/sub"
printf '{"description":"wow_tooling item 88: x"}' >"$TMP/sub/a1.meta.json"; : >"$TMP/sub/a1.jsonl"
printf '{"agent_transcript_path":"%s"}' "$TMP/sub/a1.jsonl" | { run "$TOOL" handback --hook; printf '%s' "$OUT" >"$TMP/hook.out"; }
check "hook handback stamps the described item" "handback 88: 5h 34% wk 9%" "$(cat "$TMP/hook.out")"
run "$TOOL" delta 78; contains "hook handback for 88 leaves 78's run end" "(run 5h 30→32%" "$OUT"
printf '{"type":"user","message":{"role":"user","content":"brief for #78"}}\n' >"$TMP/sub/a2.jsonl"
printf '{"agent_transcript_path":"%s"}' "$TMP/sub/a2.jsonl" | { run "$TOOL" handback --hook; printf '%s' "$OUT" >"$TMP/hook.out"; }
check "hook falls back to the first prompt" "handback 78: 5h 34% wk 9%" "$(cat "$TMP/hook.out")"
printf '{"type":"user","message":{"role":"user","content":"no number"}}\n' >"$TMP/sub/a3.jsonl"
printf '{"agent_transcript_path":"%s"}' "$TMP/sub/a3.jsonl" | { run "$TOOL" handback --hook; printf '%s:%s' "$RC" "$OUT" >"$TMP/hook.out"; }
check "hook with no item is a silent 0" "0:" "$(cat "$TMP/hook.out")"
rm -f "$WOW_STATE_DIR/usage-marks/88.json"
rm -f "$WOW_STATE_DIR/usage-marks/78.json"

# ---- route bands (on pace unless wk is changed)
put_input 10 9000 50 $WK_HALF; route 20; check "30 <65 -> sonnet" "sonnet" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 20; check "70 in [65,80) -> deepseek" "deepseek" "${OUT%%:*}"
put_input 70 9000 50 $WK_HALF; route 20; check "90 >=80 -> main-only" "main-only" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 14; check "64 -> sonnet" "sonnet" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 15; check "65 -> deepseek" "deepseek" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 29; check "79 -> deepseek" "deepseek" "${OUT%%:*}"
put_input 50 9000 50 $WK_HALF; route 30; check "80 -> main-only" "main-only" "${OUT%%:*}"
# a missing master falls back to the hand-set constants (item 494); the data path is estimates.sh
export WOW_ROADMAP_ROOT="$TMP/no-master"
put_input 10 9000 50 $WK_HALF; route tooling; contains "named estimate tooling fallback" "est tooling 5% (fallback constant 5%" "$OUT"
route slice; contains "named estimate slice fallback" "est slice 5% (fallback constant 5%" "$OUT"
route followup; contains "named estimate followup fallback" "est followup 2% (fallback constant 2%" "$OUT"
unset WOW_ROADMAP_ROOT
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
run "$TOOL" pi "$J"
# shellcheck disable=SC2016  # a literal dollar amount
check "pi cost sum" 'delegate cost: $0.0125, 2 calls, model deepseek-flash' "$OUT"
run "$TOOL" pi "$TMP/missing.jsonl"; contains "pi missing -> unavailable" "unavailable" "$OUT"

# ---- roadmap record's usage step (every record, item 721), in a throwaway git repo with a tool-built master
R="$TMP/repo"
mkdir -p "$R"
git -C "$R" init -q
git -C "$R" config user.email t@t
git -C "$R" config user.name t
"$ROADMAP" --root "$R" import - >/dev/null <<'EOT'
{"num": 10, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 3, "depends_on": [], "note": "", "what": "a thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
{"num": 11, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 3, "depends_on": [], "note": "", "what": "b thing", "delivered": "", "artifact": "", "pointer": "—", "date": null}
EOT
put_input 26 9060 8 $((DAY * 3))
run "$TOOL" mark 10 start --route sonnet
put_input 31 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "did it"; exit_is "record with mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "evidence has delta" "did it; pro 5h 26→31% wk 8→9% [mark " "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=0; else RC=1; fi; exit_is "open item keeps the mark" 0 "$RC"
run "$TOOL" handback 10
put_input 33 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "landed"; exit_is "second record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "segment rewritten in place" "did it; pro 5h 26→33% wk 8→9% (run 5h 26→31% wk 8→9%, after 5h 31→33% wk 9→9%) [mark " "$OUT"
check "one segment per mark" "1" "$(grep -o 'pro 5h' <<<"$OUT" | wc -l | tr -d ' ')"
put_input 34 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --lifecycle delivered; exit_is "delivering record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "final segment" "pro 5h 26→34%" "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=1; else RC=0; fi; exit_is "delivered consumes the mark" 0 "$RC"
run "$ROADMAP" --root "$R" record 11 --append-evidence "plain"; exit_is "record without mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 11 --fields delivered
absent "no delta without mark" "pro 5h" "$OUT"
run "$TOOL" mark 11 start --route sonnet
run "$ROADMAP" --root "$R" record 11 --append-evidence "more" --no-usage; exit_is "--no-usage record" 0 "$RC"
run "$ROADMAP" --root "$R" show 11 --fields delivered
absent "--no-usage skips delta" "pro 5h" "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/11.json" ]; then RC=0; else RC=1; fi; exit_is "--no-usage keeps mark" 0 "$RC"
rm -f "$IN"
run "$ROADMAP" --root "$R" record 11 --append-evidence "nodata"; exit_is "record with mark but no data" 0 "$RC"

# ---- item 423: usage delta --json, session-scoped usd, and the mark mirrored into item_runs
# put_full <h5%> <wk%> <usd> <session_id> <model>: a status-line input with cost and session
put_full() {
    printf '{"session_id":"%s","model":{"id":"%s"},"cost":{"total_cost_usd":%s},"rate_limits":{"five_hour":{"used_percentage":%s,"resets_at":%s},"seven_day":{"used_percentage":%s,"resets_at":%s}}}' \
        "$4" "$5" "$3" "$1" "$((NOW + 9060))" "$2" "$((NOW + DAY * 3))" >"$IN"
}
jget() { python3 -c 'import json,sys; d=json.load(sys.stdin)
for k in sys.argv[1].split("."): d=d[k]
print(d)' "$1"; }
"$ROADMAP" --root "$R" add --num 12 --what "twelve" >/dev/null
put_full 40 10 1.00 s1 claude-opus-5
run "$TOOL" mark 12 start --route sonnet --model claude-sonnet-5-5 --agent wow_tooling; exit_is "mark with route, model and agent" 0 "$RC"
run "$TOOL" mark 12 start --route haiku --if-absent; contains "--if-absent keeps the open mark" "kept the open mark" "$OUT"
run "$TOOL" mark 12 show; contains "--if-absent left the route alone" '"route": "sonnet"' "$OUT"; contains "mark stores the agent" '"agent": "wow_tooling"' "$OUT"
run "$TOOL" mark 12 show; contains "mark stores the route" '"route": "sonnet"' "$OUT"; contains "mark stores usd" '"usd": 1.0' "$OUT"
run "$TOOL" mark 13 start --route gpt; exit_is "unknown route -> 2" 2 "$RC"
put_full 41 10 1.50 s1 claude-opus-5
run "$TOOL" handback 12
put_full 43 11 1.80 s1 claude-opus-5
run "$TOOL" delta 12 --json; exit_is "delta --json" 0 "$RC"
J="$OUT"
check "run h5 delta" "1.0" "$(printf '%s' "$J" | jget run.h5)"
check "run usd delta (same session)" "0.5" "$(printf '%s' "$J" | jget run.usd)"
check "after usd delta" "0.3" "$(printf '%s' "$J" | jget after.usd)"
check "after wk delta" "1.0" "$(printf '%s' "$J" | jget after.wk)"
check "total h5 delta" "3.0" "$(printf '%s' "$J" | jget total.h5)"
check "route comes from the mark" "sonnet" "$(printf '%s' "$J" | jget route)"
check "agent comes from the mark" "wow_tooling" "$(printf '%s' "$J" | jget agent)"
check "now_model is the status line's" "claude-opus-5" "$(printf '%s' "$J" | jget now_model)"
run "$TOOL" delta 12; contains "text line unchanged" "pro 5h 40→43% wk 10→11% (run 5h 40→41% wk 10→10%, after 5h 41→43% wk 10→11%)" "$OUT"
put_full 43 11 0.20 s2 claude-opus-5
run "$TOOL" delta 12 --json
check "usd is NULL when the session changed" "None" "$(printf '%s' "$OUT" | jget after.usd)"
check "and says why" "session changed" "$(printf '%s' "$OUT" | jget after.note)"

# roadmap record writes both rows, keyed by the mark, and a repeat rewrites them in place
put_full 43 11 1.80 s1 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "first"; exit_is "record 12" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "two rows: run + orchestration" "orchestration,run" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(",".join(sorted(r["phase"] for r in json.load(sys.stdin))))')"
check "run row carries the route, model, usd, pct" "sonnet,claude-sonnet-5-5,0.5,0.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["phase"]=="run"][0]; print(r["route"],r["model"],r["usd_api"],r["pro_wk_pct"],sep=",")')"
check "orchestration row is main on the status-line model" "main,claude-opus-5,0.3,1.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["phase"]=="orchestration"][0]; print(r["route"],r["model"],r["usd_api"],r["pro_wk_pct"],sep=",")')"
check "source is keyed by the mark" "1" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len({r["source"] for r in json.load(sys.stdin)}))')"
put_full 45 12 2.30 s1 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "second"; exit_is "record 12 again" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "idempotent: still two rows" "2" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
check "orchestration rewritten in place" "0.8,2.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["phase"]=="orchestration"][0]; print(r["usd_api"],r["pro_wk_pct"],sep=",")')"
put_full 45 12 0.10 s9 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "third"; exit_is "record after a session change" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "session change: usd NULL, noted, still two rows" "2,None,session changed" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); r=[x for x in d if x["phase"]=="orchestration"][0]; print(len(d),r["usd_api"],r["note"],sep=",")')"
run "$ROADMAP" --root "$R" cost 12; contains "cost for the item" "| 12 | 2 |" "$OUT"
# a mark with no handback is one open run row
"$ROADMAP" --root "$R" add --num 13 --what "thirteen" >/dev/null
put_full 50 12 5.00 s1 claude-opus-5
run "$TOOL" mark 13 start --route deepseek --model deepseek-flash
put_full 51 12 5.25 s1 claude-opus-5
run "$ROADMAP" --root "$R" record 13 --append-evidence "no handback"; exit_is "record 13" 0 "$RC"
run "$ROADMAP" --root "$R" run list 13 --json
check "no handback: one open run row, deepseek usd left to the delegate row" "1,run,None,None" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d),d[0]["phase"],d[0]["ended_at"],d[0]["usd_api"],sep=",")')"
contains "main-session \$ during a deepseek run is noted as overlap" "main session overlapped (\$0.25 api-equiv)" "$OUT"
# a deepseek run: the mark (main-session hand-off -> take-back) is the run's time, the delegate row keeps $ only
"$ROADMAP" --root "$R" add --num 14 --what "fourteen" >/dev/null
put_full 52 12 6.00 s1 claude-opus-5
run "$TOOL" mark 14 start --route deepseek --model deepseek-flash --agent wow_tooling
DS="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
"$ROADMAP" --root "$R" run add 14 --route deepseek --model deepseek-flash --agent wow_tooling --started "$DS" --duration 300 --usd 0.09 --calls 41 --source delegate:t.jsonl >/dev/null
run "$TOOL" handback 14
run "$ROADMAP" --root "$R" record 14 --append-evidence "ds"; exit_is "record 14" 0 "$RC"
run "$ROADMAP" --root "$R" run list 14 --json
check "deepseek: mark row timed, delegate row keeps \$ with no duration" "True,None,0.09,True" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); m=[x for x in d if x["phase"]=="run" and x["source"].startswith("mark:")][0]; g=[x for x in d if x["source"].startswith("delegate:")][0]; print(m["duration_s"] is not None, g["duration_s"], g["usd_api"], "pi wall clock 300s" in g["note"], sep=",")')"
# main-session work (user 2026-10-09): the prompt hook opens/switches/resumes main segments, SessionEnd closes
export WOW_ROADMAP_ROOT="$R"
"$ROADMAP" --root "$R" add --num 15 --what "fifteen" >/dev/null
"$ROADMAP" --root "$R" add --num 16 --what "sixteen" >/dev/null
"$ROADMAP" --root "$R" add --num 150 --what "one-fifty" >/dev/null
hook() { printf '{"session_id":"s1","prompt":%s}' "$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1]))' "$1")" | "$TOOL" "$2"; }
put_full 60 20 7.00 s1 claude-opus-5
hook "nothing to see in 5h 9%" on-prompt
if [ -e "$WOW_STATE_DIR/usage-marks/150.json" ]; then RC=1; else RC=0; fi; exit_is "a prompt naming no item marks nothing" 0 "$RC"
hook "work on 150 please" on-prompt
run "$TOOL" mark 150 show; contains "bare open item: main mark opened" '"route": "main"' "$OUT"
hook "item 15 and item 16" on-prompt
run "$TOOL" mark 15 show; exit_is "a prompt naming two items marks neither" 2 "$RC"
put_full 62 20 7.50 s1 claude-opus-5
hook "now #16" on-prompt
run "$TOOL" delta 150 --json
check "switch closes the old main segment" "1,True,2.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); s=d["segments"]; print(len(s), s[0]["ended_at"] is not None, s[0]["h5"], sep=",")')"
run "$TOOL" handback --run-end 16
run "$TOOL" delta 16 --json
check "a run-end handback (SubagentStop, delegate) leaves a main segment open" "None" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["segments"][-1]["ended_at"])')"
put_full 63 20 7.75 s1 claude-opus-5
hook "back to 150" on-prompt
run "$TOOL" delta 150 --json
check "returning resumes: a second segment" "2" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["segments"]))')"
hook "" on-session-end
run "$TOOL" delta 150 --json
check "SessionEnd closes the open segment" "False" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["segments"][-1]["ended_at"] is None)')"
run "$ROADMAP" --root "$R" record 150 --append-evidence "main"; exit_is "record 150" 0 "$RC"
run "$ROADMAP" --root "$R" run list 150 --json
check "one main run row per segment" "2,main,main" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d), d[0]["route"], d[0]["agent"], sep=",")')"
# the fallback: no mark, a transcript prompt naming the item, a history reading before it
T0=$((NOW - 600))
printf '{"ts":%s,"h5":50,"wk":20,"h5_resets_at":%s,"wk_resets_at":%s,"usd":1.0,"session_id":"s2","model":"claude-opus-5"}\n' \
    "$((T0 - 60))" "$((NOW + 9060))" "$((NOW + DAY * 3))" >"$WOW_STATE_DIR/usage-history.jsonl"
TR="$TMP/transcript.jsonl"
python3 - "$TR" "$T0" <<'PY'
import json, sys
from datetime import datetime, timezone
t = datetime.fromtimestamp(int(sys.argv[2]), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
with open(sys.argv[1], "w") as f:
    f.write(json.dumps({"type": "user", "timestamp": "2020-01-01T00:00:00.000Z", "message": {"content": "<command-name>/clear</command-name> 15"}}) + "\n")
    f.write(json.dumps({"type": "user", "timestamp": t, "message": {"content": "finish item 15 today"}}) + "\n")
PY
run "$TOOL" mark 15 start --from-transcript --transcript "$TR"; contains "from-transcript opens at the prompt" "opened from the transcript" "$OUT"
rm -f "$WOW_STATE_DIR/usage-marks/15.json"
printf '{"session_id":"s2","transcript_path":"%s","model":{"id":"claude-opus-5"},"cost":{"total_cost_usd":1.4},"rate_limits":{"five_hour":{"used_percentage":53,"resets_at":%s},"seven_day":{"used_percentage":20,"resets_at":%s}}}' \
    "$TR" "$((NOW + 9060))" "$((NOW + DAY * 3))" >"$IN"
run "$ROADMAP" --root "$R" record 15 --append-evidence "fallback"; exit_is "record 15" 0 "$RC"
run "$ROADMAP" --root "$R" run list 15 --json
check "record with no mark falls back to the transcript + history" "main,3.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin)[0]; print(d["route"], d["pro_5h_pct"], sep=",")')"
unset WOW_ROADMAP_ROOT
# pi_session_info backs both the backfill and delegate: first user text, tokens, timestamps
SJ="$TMP/session.jsonl"
printf '%s\n' '{"type":"session","timestamp":"2026-10-09T10:00:00.000Z"}' \
    '{"type":"message","timestamp":"2026-10-09T10:00:05.000Z","message":{"role":"user","content":"hello item 5"}}' \
    '{"type":"message","timestamp":"2026-10-09T10:10:00.000Z","message":{"role":"assistant","model":"m","usage":{"input":3,"output":4,"cost":{"total":0.5}}}}' >"$SJ"
check "pi_session_info" "hello item 5|7|2026-10-09T10:00:00.000Z|2026-10-09T10:10:00.000Z" "$(python3 - "$TOOL" "$SJ" <<'PY'
import sys
from importlib.machinery import SourceFileLoader
import importlib.util
l = SourceFileLoader("u", sys.argv[1]); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("u", l)); l.exec_module(m)
i = m.pi_session_info(sys.argv[2])
print(i["first_user"], i["tokens"], i["first_ts"], i["last_ts"], sep="|")
PY
)"

# ---- item 572: per-model tokens from transcripts (main = the session's own file, sub = subagents naming the item)
PJ="$TMP/projects"; mkdir -p "$PJ/s1/subagents"
python3 - "$PJ" <<'PY'
import json, sys
pj = sys.argv[1]
def a(mid, model, ts, out, stop="end_turn", side=False, cr=100):
    return json.dumps({"type": "assistant", "timestamp": ts, "isSidechain": side, "message": {"id": mid, "model": model,
        "stop_reason": stop, "usage": {"input_tokens": 3, "output_tokens": out, "cache_read_input_tokens": cr,
        "cache_creation_input_tokens": 10}}})
with open(f"{pj}/s1.jsonl", "w") as f:
    f.write("\n".join([json.dumps({"type": "user", "message": {"content": "work on item 77"}}),
        a("m1", "claude-opus-5-5", "2026-10-16T10:00:00Z", 50), a("m1", "claude-opus-5-5", "2026-10-16T10:00:00Z", 50),
        a("m2", "claude-haiku-5-5", "2026-10-16T10:01:00Z", 5), a("m3", "claude-opus-5-5", "2026-10-16T12:00:00Z", 999),
        a("m4", "claude-opus-5-5", "2026-10-16T10:02:00Z", 7, side=True)]) + "\n")
with open(f"{pj}/s1/subagents/agent-x.jsonl", "w") as f:
    f.write("\n".join([json.dumps({"type": "user", "message": {"content": "Roadmap item 77: do it"}}),
        a("s1", "claude-sonnet-5-5", "2026-10-16T10:05:00Z", 16, stop=None),
        a("s2", "claude-sonnet-5-5", "2026-10-16T10:06:00Z", 40)]) + "\n")
with open(f"{pj}/s1/subagents/agent-y.jsonl", "w") as f:
    f.write("\n".join([json.dumps({"type": "user", "message": {"content": "Roadmap item 78"}}),
        a("y1", "claude-sonnet-5-5", "2026-10-16T10:05:00Z", 1000)]) + "\n")
PY
touch -d '2026-10-16 13:00 UTC' "$PJ/s1.jsonl" "$PJ"/s1/subagents/*.jsonl
printf '%s' '[{"key":"m","item":77,"kind":"main","session":"s1","since":"2026-10-16T09:59:00Z","until":"2026-10-16T11:00:00Z"},{"key":"b","item":77,"kind":"main","since":"2026-10-16T09:59:00Z","until":"2026-10-16T11:00:00Z"},{"key":"s","item":77,"kind":"sub","since":"2026-10-16T09:59:00Z"}]' >"$TMP/rows.json"
run "$TOOL" models --rows "$TMP/rows.json"; exit_is "models --rows" 0 "$RC"
check "main: window, dedup by message id, sidechain excluded, most output first" \
  "claude-opus-5-5:50:100:1 claude-haiku-5-5:5:100:1" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(" ".join(f"{m["model_id"]}:{m["output_tokens"]}:{m["cache_read"]}:{m["calls"]}" for m in d["m"]))')"
check "main without a session: a transcript naming the item" "2" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["b"]))')"
check "sub: only the subagent naming the item; partial output flagged" "claude-sonnet-5-5:56:2:1" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin)["s"]; print(" ".join(f"{m["model_id"]}:{m["output_tokens"]}:{m["calls"]}:{m["partial_calls"]}" for m in d))')"

# item 721: the master resolves like `roadmap where` - a linked worktree's .git file names the main checkout
mkdir -p "$TMP/wt/main/.git/worktrees/x" "$TMP/wt/linked"
printf 'gitdir: %s\n' "$TMP/wt/main/.git/worktrees/x" > "$TMP/wt/linked/.git"
pyusage() { python3 -c 'import importlib.machinery as m,importlib.util as u,sys
l=m.SourceFileLoader("usage",sys.argv[1]); s=u.spec_from_loader("usage",l); mod=u.module_from_spec(s); l.exec_module(mod)
print(eval(sys.argv[2], {"mod": mod, "a": sys.argv[3:]}))' "$TOOL" "$@"; }
check "main_checkout from a linked worktree and from main" "$TMP/wt/main $TMP/wt/main" \
  "$(pyusage 'mod.main_checkout(a[0]) + " " + mod.main_checkout(a[1])' "$TMP/wt/linked" "$TMP/wt/main")"
check "ROADMAP_DB wins when no root is named" "$TMP/x.sqlite" \
  "$(env -u WOW_ROADMAP_ROOT ROADMAP_DB="$TMP/x.sqlite" bash -c "$(declare -f pyusage); TOOL='$TOOL'; pyusage 'mod.roadmap_db_path()'")"
check "RUNTIME_ROOT names the shared master" "$TMP/rt/roadmap/items.sqlite" \
  "$(env -u WOW_ROADMAP_ROOT -u ROADMAP_DB RUNTIME_ROOT="$TMP/rt" bash -c "$(declare -f pyusage); TOOL='$TOOL'; pyusage 'mod.roadmap_db_path()'")"

finish usage
