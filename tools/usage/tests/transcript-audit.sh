#!/usr/bin/env bash
# transcript-audit.sh - tools/usage/transcript-audit offline over a synthetic subagent transcript.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../transcript-audit"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
D="$TMP/proj/sess/subagents"
mkdir -p "$D"
# Three calls: a poll loop (60 s), a refused grep, an errored python; two assistant turns. Before them a
# call from 2026-10-09 (outside --since 2026-10-11); after them one that stalled 2,000 s.
cat >"$D/agent-x.jsonl" <<'J'
{"type":"assistant","timestamp":"2026-10-09T10:00:00Z","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":50},"content":[{"type":"tool_use","id":"o","name":"Bash","input":{"command":"ls"}}]}}
{"type":"user","timestamp":"2026-10-09T10:00:05Z","message":{"content":[{"type":"tool_result","tool_use_id":"o","content":"x"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:00:00Z","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":1000},"content":[{"type":"tool_use","id":"a","name":"Bash","input":{"command":"cd /x && until grep -q DONE f; do sleep 5; done"}}]}}
{"type":"user","timestamp":"2026-10-11T10:01:00Z","message":{"content":[{"type":"tool_result","tool_use_id":"a","content":"DONE"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:01:01Z","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":3000},"content":[{"type":"tool_use","id":"b","name":"Bash","input":{"command":"grep -rn foo ."}},{"type":"tool_use","id":"c","name":"Bash","input":{"command":"python3 x.py"}}]}}
{"type":"user","timestamp":"2026-10-11T10:01:02Z","message":{"content":[{"type":"tool_result","tool_use_id":"b","is_error":true,"content":"PreToolUse:Bash hook error: noise-guard: recursive grep"},{"type":"tool_result","tool_use_id":"c","is_error":true,"content":"Exit code 1"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:01:03Z","message":{"content":[{"type":"tool_use","id":"s","name":"Bash","input":{"command":"sed -i s/a/b/ f"}}]}}
{"type":"user","timestamp":"2026-10-11T10:34:23Z","message":{"content":[{"type":"tool_result","tool_use_id":"s","content":""}]}}
not json
J
touch "$D/agent-x.jsonl"

run "$TOOL" --dir "$TMP/proj" --since 2026-10-11
exit_is "audit exits 0" 0 "$RC"
contains "summary counts the run and calls" "runs 1  run-min 1  tool calls 4" "$OUT"
contains "turns and context" "turns median 2 (max 2)  ctx 1010->3010" "$OUT"
contains "errors split" "1 hook refusals, 1 other" "$OUT"
contains "poll loop bucketed" "Bash poll/wait         1        60" "$OUT"
contains "cd prefix stripped from the family" "until " "$OUT"
contains "refusal keyed by guard" "1  noise-guard" "$OUT"
contains "stalled call left out of wall" "stalled calls (> 900 s, left out): 1 = 2000 s" "$OUT"
absent "stalled call not a family" "sed " "$OUT"
run "$TOOL" --dir "$TMP/proj" --since 2026-10-11 --stall 3000
contains "--stall raises the cap" "sed " "$OUT"
run "$TOOL" --dir "$TMP/proj" --since 2026-10-09
contains "an older window counts the older call" "tool calls 5" "$OUT"
run "$TOOL" --dir "$TMP/proj" --since 2026-10-09 --until 2026-10-10
contains "--until closes the window" "tool calls 1" "$OUT"
run "$TOOL" --dir "$TMP/proj" --since 2026-10-11 --json
exit_is "json exits 0" 0 "$RC"
contains "json summary" '"hook_refusals": 1' "$OUT"
contains "json stalled" '"stalled_calls": 1' "$OUT"
# Item 452: one model call written as three records (thinking + two parallel tool_use) is one turn, and
# --turns names each turn's step: orient (a read before any edit/build), recover (after an error), edit.
D2="$TMP/p2/sess/subagents"
mkdir -p "$D2"
echo '{"agentType":"wow_slice"}' >"$D2/agent-y.meta.json"
cat >"$D2/agent-y.jsonl" <<'J'
{"type":"assistant","timestamp":"2026-10-11T10:00:00Z","message":{"id":"m1","usage":{"input_tokens":100},"content":[{"type":"thinking","thinking":""}]}}
{"type":"assistant","timestamp":"2026-10-11T10:00:00Z","message":{"id":"m1","usage":{"input_tokens":100},"content":[{"type":"tool_use","id":"r1","name":"Read","input":{}}]}}
{"type":"assistant","timestamp":"2026-10-11T10:00:00Z","message":{"id":"m1","usage":{"input_tokens":100},"content":[{"type":"tool_use","id":"r2","name":"Bash","input":{"command":"grep -n x f"}}]}}
{"type":"user","timestamp":"2026-10-11T10:00:01Z","message":{"content":[{"type":"tool_result","tool_use_id":"r1","content":"x"},{"type":"tool_result","tool_use_id":"r2","is_error":true,"content":"Exit code 2"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:00:02Z","message":{"id":"m2","usage":{"input_tokens":300},"content":[{"type":"tool_use","id":"e1","name":"Edit","input":{}}]}}
{"type":"user","timestamp":"2026-10-11T10:00:03Z","message":{"content":[{"type":"tool_result","tool_use_id":"e1","content":"ok"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:00:04Z","message":{"id":"m3","usage":{"input_tokens":600},"content":[{"type":"tool_use","id":"e2","name":"Bash","input":{"command":"sed -i s/a/b/ f"}}]}}
{"type":"user","timestamp":"2026-10-11T10:00:05Z","message":{"content":[{"type":"tool_result","tool_use_id":"e2","content":""}]}}
J
run "$TOOL" --dir "$TMP/p2" --since 2026-10-11 --turns
contains "records grouped by message id" "turns median 3 (max 3)" "$OUT"
contains "runs keyed by agent type" "wow_slice 1 runs" "$OUT"
contains "a read before work is orient" "  orient        1  33.3%" "$OUT"
contains "the turn after an error is recover" "  recover       1  33.3%" "$OUT"
contains "edit turns weighted by context" "  edit          1  33.3%        1       0.0     60.0%" "$OUT"
run "$TOOL" --dir "$TMP/p2" --since 2026-10-11 --agent wow_tooling
exit_is "--agent filters runs out" 1 "$RC"
run "$TOOL" --dir "$TMP/proj" --since 2099-01-01
exit_is "nothing in range exits 1" 1 "$RC"
run "$TOOL" --dir "$TMP/nope"
exit_is "missing dir exits 2" 2 "$RC"
run "$TOOL" --dir "$TMP/proj" --since 10/11
exit_is "bad --since exits 2" 2 "$RC"
# Item 548: a heredoc's `while` and a `--timeout` option are not polls; observe waits are counted by kind.
D3="$TMP/p3/sess/subagents"
mkdir -p "$D3"
printf '{"agentType":"wow_slice"}\n' >"$D3/agent-w.meta.json"
python3 -I - "$D3/agent-w.jsonl" <<'PY'
import json, sys
cmds = ["python3 - <<'E'\nwhile x:\n    pass\nE\necho ok", "o wait --grep NEVERMATCH --timeout 200",
        "O wait --for 300", "$O s wait --online Andra --timeout 60", "sleep 5; observe s logs"]
with open(sys.argv[1], "w") as f:
    for i, c in enumerate(cmds):
        f.write(json.dumps({"type": "assistant", "timestamp": f"2026-10-11T10:0{i}:00Z", "message": {"id": f"m{i}",
                "usage": {"input_tokens": 10}, "content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash",
                "input": {"command": c}}]}}) + "\n")
        f.write(json.dumps({"type": "user", "timestamp": f"2026-10-11T10:0{i}:10Z", "message": {"content": [
                {"type": "tool_result", "tool_use_id": f"t{i}", "content": "x"}]}}) + "\n")
PY
run "$TOOL" --dir "$TMP/p3" --since 2026-10-11 --turns
contains "a heredoc's while is not a poll" "Bash poll/wait         4" "$OUT"
contains "a never-matching grep is a timer" "wait --grep (never-matching timer)       1" "$OUT"
contains "wait --for counted" "wait --for                               1" "$OUT"
contains "wait --online counted" "wait --online                            1" "$OUT"
contains "a bare sleep counted" "sleep                                    1" "$OUT"
finish
