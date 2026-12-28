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
mkdir -p "$TMP/bin"; printf '#!/bin/sh\n' >"$TMP/bin/docker"; chmod +x "$TMP/bin/docker"
export PATH="$TMP/bin:$PATH"                  # no slice runs, whatever the host does
export WOW_TRANSCRIPT_ROOTS="$TMP/projects"   # item 572: never scan the real transcripts
mkdir -p "$WOW_STATE_DIR"
IN="$WOW_STATE_DIR/statusline-input.json"
NOW="$(date +%s)"

# put_input <h5%> <h5 resets_in_s> <wk%> <wk resets_in_s>
put_input() {
    printf '{"rate_limits":{"five_hour":{"used_percentage":%s,"resets_at":%s},"seven_day":{"used_percentage":%s,"resets_at":%s}}}' \
        "$1" "$((NOW + $2))" "$3" "$((NOW + $4))" >"$IN"
}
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

# ---- mark / delta (every mark is a main mark)
put_input 26 9060 8 $((DAY * 3))
run "$TOOL" mark 77 start; exit_is "mark start" 0 "$RC"
run "$TOOL" mark 77 start --route main; exit_is "--route main is still accepted" 0 "$RC"
run "$TOOL" mark 79 start --route sonnet; exit_is "a non-main route is refused" 2 "$RC"
run "$TOOL" mark 79 start --if-absent; exit_is "--if-absent is gone" 2 "$RC"
run "$TOOL" mark 77 show; contains "mark show has h5" '"h5": 26.0' "$OUT"; contains "mark is a main mark" '"route": "main"' "$OUT"
put_input 31 9060 9 $((DAY * 3))
run "$TOOL" delta 77; check "delta text" "pro 5h 26→31% wk 8→9%" "$OUT"
put_input 3 18000 9 $((DAY * 3))
run "$TOOL" delta 77; contains "5h reset handled" "5h window reset during run" "$OUT"; absent "no negative delta" "→3%" "$OUT"
# an early reset keeps resets_at (a wk 45->0 drop at an unchanged wk_resets_at): a drop is a reset
put_input 50 9060 44 $((DAY * 3)); run "$TOOL" mark 76 start
put_input 2 9060 1 $((DAY * 3))
run "$TOOL" delta 76; check "mid-run reset at unchanged resets_at: both named" "pro 5h window reset during run wk window reset during run" "$OUT"
run "$TOOL" delta 76 --json
check "delta --json carries no per-segment quota percent" "False False" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("h5" in d["segments"][0], "wk" in d["total"])')"
run "$TOOL" delta 999; exit_is "delta without mark -> 2" 2 "$RC"

# ---- handback closes a main segment on its own item's mark only
rm -rf "$WOW_STATE_DIR/usage-marks"
run "$TOOL" handback; exit_is "handback without an item -> 2" 2 "$RC"
run "$TOOL" handback 78; exit_is "handback with no mark -> 2" 2 "$RC"
run "$TOOL" handback --hook; exit_is "--hook is gone" 2 "$RC"
run "$TOOL" handback --run-end 78; exit_is "--run-end is gone" 2 "$RC"
put_input 30 9060 8 $((DAY * 3))
run "$TOOL" mark 78 start
run "$TOOL" mark 88 start
put_input 31 9060 8 $((DAY * 3))
run "$TOOL" handback 78; check "handback names only its item" "handback 78: main segment closed" "$OUT"
run "$TOOL" mark 78 show; absent "the closed segment has an end" '"end": null' "$OUT"
run "$TOOL" mark 88 show; contains "another open mark is untouched" '"end": null' "$OUT"
run "$TOOL" handback 999; exit_is "handback unknown item -> 2" 2 "$RC"
rm -f "$WOW_STATE_DIR/usage-marks/88.json" "$WOW_STATE_DIR/usage-marks/78.json"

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
run "$TOOL" mark 10 start
put_input 31 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "did it"; exit_is "record with mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "evidence has delta" "did it; pro 5h 26→31% wk 8→9% [mark " "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=0; else RC=1; fi; exit_is "open item keeps the mark" 0 "$RC"
run "$TOOL" handback 10
put_input 33 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --append-evidence "landed"; exit_is "second record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "segment rewritten in place" "did it; pro 5h 26→33% wk 8→9% [mark " "$OUT"
check "one segment per mark" "1" "$(grep -o 'pro 5h' <<<"$OUT" | wc -l | tr -d ' ')"
put_input 34 9060 9 $((DAY * 3))
run "$ROADMAP" --root "$R" record 10 --lifecycle delivered; exit_is "delivering record" 0 "$RC"
run "$ROADMAP" --root "$R" show 10 --fields delivered
contains "final segment" "pro 5h 26→34%" "$OUT"
if [ -e "$WOW_STATE_DIR/usage-marks/10.json" ]; then RC=1; else RC=0; fi; exit_is "delivered consumes the mark" 0 "$RC"
run "$ROADMAP" --root "$R" record 11 --append-evidence "plain"; exit_is "record without mark" 0 "$RC"
run "$ROADMAP" --root "$R" show 11 --fields delivered
absent "no delta without mark" "pro 5h" "$OUT"
run "$TOOL" mark 11 start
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
for k in sys.argv[1].split("."): d=d[int(k) if k.isdigit() else k]
print(d)' "$1"; }
"$ROADMAP" --root "$R" add --num 12 --what "twelve" >/dev/null
put_full 40 10 1.00 s1 claude-opus-5
run "$TOOL" mark 12 start --model claude-sonnet-5-5; exit_is "mark with a model" 0 "$RC"
run "$TOOL" mark 12 show; contains "mark stores the route" '"route": "main"' "$OUT"; contains "mark stores usd" '"usd": 1.0' "$OUT"
run "$TOOL" mark 13 start --route gpt; exit_is "unknown route -> 2" 2 "$RC"
put_full 43 11 1.80 s1 claude-opus-5
run "$TOOL" delta 12 --json; exit_is "delta --json" 0 "$RC"
J="$OUT"
check "segment usd delta (same session)" "0.8" "$(printf '%s' "$J" | jget segments.0.usd)"
check "total usd delta" "0.8" "$(printf '%s' "$J" | jget total.usd)"
check "route is main" "main" "$(printf '%s' "$J" | jget route)"
check "agent is main" "main" "$(printf '%s' "$J" | jget agent)"
check "now_model is the status line's" "claude-opus-5" "$(printf '%s' "$J" | jget now_model)"
run "$TOOL" delta 12; contains "text line" "pro 5h 40→43% wk 10→11%" "$OUT"
put_full 43 11 0.20 s2 claude-opus-5
run "$TOOL" delta 12 --json
check "usd is NULL when the session changed" "None" "$(printf '%s' "$OUT" | jget segments.0.usd)"
check "and says why" "session changed" "$(printf '%s' "$OUT" | jget segments.0.note)"

# roadmap record writes one main row per segment, keyed by the mark, and a repeat rewrites it in place
put_full 43 11 1.80 s1 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "first"; exit_is "record 12" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "one row: the main segment" "1,run,main,main,0.8,None,None" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); r=d[0]; print(len(d),r["phase"],r["route"],r["agent"],r["usd_api"],r["pro_5h_pct"],r["pro_wk_pct"],sep=",")')"
put_full 45 12 2.30 s1 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "second"; exit_is "record 12 again" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "idempotent: still one row, rewritten in place" "1,1.3" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d),d[0]["usd_api"],sep=",")')"
put_full 45 12 0.10 s9 claude-opus-5
run "$ROADMAP" --root "$R" record 12 --append-evidence "third"; exit_is "record after a session change" 0 "$RC"
run "$ROADMAP" --root "$R" run list 12 --json
check "session change: usd NULL, noted, still one row" "1,None,session changed; segment open at record" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); r=d[0]; print(len(d),r["usd_api"],r["note"],sep=",")')"
run "$ROADMAP" --root "$R" cost 12; contains "cost for the item" "| 12 | 1 |" "$OUT"
absent "cost has no amortized or quota columns" "amortized" "$OUT"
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
check "switch closes the old main segment" "1,True,0.5" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin); s=d["segments"]; print(len(s), s[0]["ended_at"] is not None, s[0]["usd"], sep=",")')"
run "$TOOL" delta 16 --json
check "the new item's segment is open" "None" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(json.load(sys.stdin)["segments"][-1]["ended_at"])')"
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
check "record with no mark falls back to the transcript + history" "main,0.4,None" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; d=json.load(sys.stdin)[0]; print(d["route"], d["usd_api"], d["pro_5h_pct"], sep=",")')"
unset WOW_ROADMAP_ROOT
# ---- subagent rows: record writes one row per subagent transcript naming the item, tokens and times, no $
"$ROADMAP" --root "$R" add --num 17 --what "seventeen" >/dev/null
PA="$TMP/projects/sess17"; mkdir -p "$PA/subagents" "$TMP/projects/other/subagents"
python3 - "$TMP/projects" "$NOW" "$WOW_STATE_DIR" <<'PY'
import json, os, sys
from datetime import datetime, timezone
pj, now, state = sys.argv[1], int(sys.argv[2]), sys.argv[3]
iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
def sub(session, aid, meta, first):
    entries = [{"type": "user", "timestamp": iso(first), "message": {"content": "do the thing"}}]
    for i, (mid, out) in enumerate((("a1", 20), ("a2", 30))):
        entries.append({"type": "assistant", "timestamp": iso(first + 10 + i * 10),
                        "message": {"id": mid, "model": "claude-sonnet-5-5", "stop_reason": "tool_use",
                                    "usage": {"input_tokens": 3, "output_tokens": out, "cache_read_input_tokens": 100,
                                              "cache_creation_input_tokens": 10},
                                    "content": [{"type": "tool_use", "id": f"{aid}-t{i}", "name": "Bash", "input": {}}]}})
    d = f"{pj}/{session}/subagents"
    with open(f"{d}/agent-{aid}.jsonl", "w") as f:
        f.write("\n".join(json.dumps(e) for e in entries) + "\n")
    with open(f"{d}/agent-{aid}.meta.json", "w") as f:
        json.dump(meta, f)
sub("sess17", "q17", {"agentType": "wow_tooling", "description": "item 17: tooling", "model": "sonnet"}, now - 200)
sub("other", "z17", {"agentType": "wow_slice", "description": "item 17: slice", "model": "opus"}, now - 200)
sub("sess17", "n18", {"agentType": "wow_tooling", "description": "item 18: other", "model": "sonnet"}, now - 200)
snap = {"ts": now - 300, "h5": 40.0, "wk": 10.0, "h5_resets_at": now + 9060, "wk_resets_at": now + 3 * 86400,
        "usd": 1.0, "session_id": "sess17", "model": "claude-opus-5"}
os.makedirs(f"{state}/usage-marks", exist_ok=True)
with open(f"{state}/usage-marks/17.json", "w") as f:
    json.dump({**snap, "route": "main", "agent": "main", "segments": [{"start": snap, "end": None}]}, f)
PY
put_full 41 10 3.00 sess17 claude-opus-5
run "$TOOL" agents 17 --json; exit_is "agents --json" 0 "$RC"
check "agents: only the subagents naming the item" "q17,z17" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(",".join(sorted(a["agent_id"] for a in json.load(sys.stdin)["agents"])))')"
run "$ROADMAP" --root "$R" record 17 --append-evidence "agents"; exit_is "record 17" 0 "$RC"
run "$ROADMAP" --root "$R" run list 17 --json
check "a main row and two agent rows" "3" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
check "main segment row carries the $" "main,2.0" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"].startswith("mark:")][0]; print(r["route"],r["usd_api"],sep=",")')"
check "agent row: source, route, agent, model, calls, tokens, time, no $" "agent:q17,sonnet,wow_tooling,sonnet,2,56,20,None" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"]=="agent:q17"][0]; print(r["source"],r["route"],r["agent"],r["model"],r["tool_calls"],r["tokens"],r["duration_s"],r["usd_api"],sep=",")')"
check "agent row: model id and cache from the transcript" "claude-sonnet-5-5,200,20" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"]=="agent:q17"][0]; print(r["model_id"],r["cache_read"],r["cache_create"],sep=",")')"
contains "agent in the item's main segment is noted" "$ in the session's main segment" "$OUT"
check "agent of another session is not attributed" "opus,\$ not attributed: no main segment of this item in its session" \
  "$(printf '%s' "$OUT" | python3 -c 'import json,sys; r=[x for x in json.load(sys.stdin) if x["source"]=="agent:z17"][0]; print(r["route"],r["note"],sep=",")')"
run "$ROADMAP" --root "$R" record 17 --append-evidence "again"; exit_is "record 17 again" 0 "$RC"
run "$ROADMAP" --root "$R" run list 17 --json
check "a second record rewrites, never duplicates" "3" "$(printf '%s' "$OUT" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)))')"
rm -f "$WOW_STATE_DIR/usage-marks/17.json"
rm -rf "$TMP/projects/sess17" "$TMP/projects/other"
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

# pace and the API ledger: the edge cases live in test_pace.py (unittest, its own temp dirs)
run python3 "$HERE/test_pace.py"; exit_is "pace/ledger unit tests" 0 "$RC"
run python3 "$HERE/test_offers.py"; exit_is "offers unit tests" 0 "$RC"
[ "$RC" = 0 ] || printf '%s\n' "$OUT" >&2
run python3 "$HERE/test_billing.py"; exit_is "billing policy unit tests" 0 "$RC"
[ "$RC" = 0 ] || printf '%s\n' "$OUT" >&2

finish usage
