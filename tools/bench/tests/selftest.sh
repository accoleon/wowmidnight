#!/usr/bin/env bash
# selftest.sh - tools/bench/bench offline: a synthetic transcript dir in a mktemp dir, no model calls.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../bench"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

SID="11111111-1111-1111-1111-111111111111"
TX="$TMP/tx"
mkdir -p "$TX/$SID/subagents"

# One main session: 3 assistant usage lines, 2 tool_use/tool_result pairs (one repeated call, one
# is_error), one subagent file, one malformed line.
python3 - "$TX" "$SID" <<'PY'
import json, os, sys
tx, sid = sys.argv[1], sys.argv[2]

def assistant(mid, ts, inp, cc, cr, out, blocks):
    return {"type": "assistant", "timestamp": ts, "sessionId": sid,
            "message": {"id": mid, "model": "claude-sonnet-5-5", "role": "assistant", "content": blocks,
                        "usage": {"input_tokens": inp, "cache_creation_input_tokens": cc,
                                  "cache_read_input_tokens": cr, "output_tokens": out}}}

def tool_result(ts, tuid, content, is_error=False):
    return {"type": "user", "timestamp": ts, "sessionId": sid,
            "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": tuid, "content": content, "is_error": is_error}]}}

lines = [
    assistant("m1", "2026-01-01T00:00:00Z", 10, 100, 1000, 5,
              [{"type": "tool_use", "id": "tu1", "name": "Bash", "input": {"command": "./stack.sh new"}},
               {"type": "tool_use", "id": "tu4", "name": "Bash",
                "input": {"command": "cd /tmp && git status"}}]),
    tool_result("2026-01-01T00:00:10Z", "tu1", "aaaaa"),
    tool_result("2026-01-01T00:00:11Z", "tu4", "ggggggg"),
    assistant("m2", "2026-01-01T00:00:30Z", 20, 200, 2000, 7,
              [{"type": "tool_use", "id": "tu2", "name": "Read", "input": {"file": "x"}}]),
    tool_result("2026-01-01T00:00:40Z", "tu2", [{"type": "text", "text": "bbbb"}]),
    assistant("m3", "2026-01-01T00:00:50Z", 30, 300, 3000, 9,
              [{"type": "tool_use", "id": "tu3", "name": "Read", "input": {"file": "x"}}]),
    tool_result("2026-01-01T00:01:00Z", "tu3", "cc", is_error=True),
]
with open(os.path.join(tx, sid + ".jsonl"), "w") as fh:
    for line in lines:
        fh.write(json.dumps(line) + "\n")
    fh.write("{this is not json\n")   # the malformed line: counted, never fatal

sub = assistant("s1", "2026-01-01T00:00:00Z", 1, 2, 3, 4,
                [{"type": "tool_use", "id": "tu5", "name": "Bash",
                  "input": {"command": "FOO=1 tools/observe/observe x"}}])
sub["sessionId"] = sid
with open(os.path.join(tx, sid, "subagents", "agent-deadbeef.jsonl"), "w") as fh:
    fh.write(json.dumps(sub) + "\n")
    fh.write(json.dumps(tool_result("2026-01-01T00:00:01Z", "tu5", "oo")) + "\n")
with open(os.path.join(tx, sid, "subagents", "agent-deadbeef.meta.json"), "w") as fh:
    json.dump({"agentType": "wow_tooling", "description": "fixture", "model": "sonnet"}, fh)
PY

run "$TOOL" session 11111111 --dir "$TX" --json
exit_is "session --json exits 0 (malformed line tolerated)" 0 "$RC"
printf '%s\n' "$OUT" >"$TMP/s.json"

get() { # dotted path into $TMP/s.json
    python3 -c 'import json,sys
d=json.load(open(sys.argv[1]))
for k in sys.argv[2].split("."):
    d=d[int(k)] if k.isdigit() else d[k]
print(d)' "$TMP/s.json" "$1"
}

check "wall_s"                  "60.0"  "$(get session.wall_s)"
check "assistant_calls"         "3"     "$(get session.assistant_calls)"
check "tool_calls"              "4"     "$(get session.tool_calls)"
check "tool_errors"             "1"     "$(get session.tool_errors)"
check "retries (repeated call)" "1"     "$(get session.retries)"
check "start_context_tokens"    "1110"  "$(get session.start_context_tokens)"
check "result_bytes"            "18"    "$(get session.result_bytes)"
check "input_uncached"          "660"   "$(get session.input_uncached)"
check "cache_read"              "6000"  "$(get session.cache_read)"
check "cache_hit_pct"           "90.09" "$(get session.cache_hit_pct)"
check "output_tokens"           "21"    "$(get session.output_tokens)"
check "model"                   "claude-sonnet-5-5" "$(get session.models.0)"
check "top tool 0 (Bash)"       "Bash"  "$(get session.top_tools.0.name)"
check "top tool 0 bytes"        "12"    "$(get session.top_tools.0.bytes)"
check "top tool 1 (Read)"       "Read"  "$(get session.top_tools.1.name)"
check "malformed line counted"  "1"     "$(get session.malformed_lines)"
check "subagent row present"    "1"     "$(get subagents.0.assistant_calls)"
check "subagent agent_type"     "wow_tooling" "$(get subagents.0.agent_type)"
check "subagent cache_hit_pct"  "50.0"  "$(get subagents.0.cache_hit_pct)"

run "$TOOL" sessions --dir "$TX" --json
exit_is "sessions --json exits 0" 0 "$RC"
contains "one main session listed" '"sessions"' "$OUT"

# commands: per-Bash-program top-N over main sessions and subagents (program extracted from
# input.command, bytes resolved through tool_use.id).
run "$TOOL" commands --dir "$TX" --json
exit_is "commands --json exits 0" 0 "$RC"
printf '%s\n' "$OUT" >"$TMP/c.json"

cget() { # dotted path into $TMP/c.json
    python3 -c 'import json,sys
d=json.load(open(sys.argv[1]))
for k in sys.argv[2].split("."):
    d=d[int(k)] if k.isdigit() else d[k]
print(d)' "$TMP/c.json" "$1"
}

check "commands top shape (git status)"  "git status"          "$(cget commands.0.program)"
check "commands top count"              "1"                   "$(cget commands.0.count)"
check "commands top result_bytes"       "7"                   "$(cget commands.0.result_bytes)"
check "commands top max_result_bytes"   "7"                   "$(cget commands.0.max_result_bytes)"
check "commands 2nd shape (./stack.sh new)" "./stack.sh new"   "$(cget commands.1.program)"
check "commands 2nd result_bytes"       "5"                   "$(cget commands.1.result_bytes)"
check "commands 3rd shape (observe x)"   "tools/observe/observe x" "$(cget commands.2.program)"
check "commands 3rd result_bytes"       "2"                   "$(cget commands.2.result_bytes)"

run "$TOOL" commands --dir "$TX" --words 1 --json
exit_is "commands --words 1 exits 0" 0 "$RC"
printf '%s\n' "$OUT" >"$TMP/c.json"
check "commands --words 1 top program (git)" "git"            "$(cget commands.0.program)"

# shape normalisation stops at a flag or a path; words=1 is the program alone.
shape() {
    python3 -c 'import importlib.machinery as m,sys
b=m.SourceFileLoader("bench",sys.argv[1]).load_module()
print(b.bash_program(sys.argv[2],int(sys.argv[3])))' "$TOOL" "$1" "$2"
}
check "shape: cd + env stripped"   "git status" "$(shape 'cd /x && FOO=1 git status -s' 2)"
check "shape: flag stops"          "git"        "$(shape 'git -C t show' 2)"
check "shape: path stops"          "cat"        "$(shape 'cat a/b' 2)"
check "shape: words=3"             "tools/roadmap/roadmap run list" "$(shape 'tools/roadmap/roadmap run list --json' 3)"
check "shape: words=1"             "./stack.sh" "$(shape './stack.sh new x' 1)"

run "$TOOL" commands --dir "$TX" --top 2
exit_is "commands --top 2 exits 0" 0 "$RC"
check "commands --top 2 prints header + 2 rows" "3" "$(printf '%s\n' "$OUT" | wc -l | tr -d ' ')"

# No-match id is a usage error, not a crash.
run "$TOOL" session does-not-exist --dir "$TX"
exit_is "unknown id -> 2" 2 "$RC"

# Delegate reads the roadmap offline; it must never crash.
run "$TOOL" delegate
exit_is "delegate exits 0" 0 "$RC"

finish "bench selftest"
