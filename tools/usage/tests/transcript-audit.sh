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
# Three calls: a poll loop (60 s), a refused grep, an errored python; two assistant turns.
cat >"$D/agent-x.jsonl" <<'J'
{"type":"assistant","timestamp":"2026-10-11T10:00:00Z","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":1000},"content":[{"type":"tool_use","id":"a","name":"Bash","input":{"command":"cd /x && until grep -q DONE f; do sleep 5; done"}}]}}
{"type":"user","timestamp":"2026-10-11T10:01:00Z","message":{"content":[{"type":"tool_result","tool_use_id":"a","content":"DONE"}]}}
{"type":"assistant","timestamp":"2026-10-11T10:01:01Z","message":{"usage":{"input_tokens":10,"cache_read_input_tokens":3000},"content":[{"type":"tool_use","id":"b","name":"Bash","input":{"command":"grep -rn foo ."}},{"type":"tool_use","id":"c","name":"Bash","input":{"command":"python3 x.py"}}]}}
{"type":"user","timestamp":"2026-10-11T10:01:02Z","message":{"content":[{"type":"tool_result","tool_use_id":"b","is_error":true,"content":"PreToolUse:Bash hook error: noise-guard: recursive grep"},{"type":"tool_result","tool_use_id":"c","is_error":true,"content":"Exit code 1"}]}}
not json
J
touch "$D/agent-x.jsonl"

run "$TOOL" --dir "$TMP/proj" --days 1
exit_is "audit exits 0" 0 "$RC"
contains "summary counts the run and calls" "runs 1  run-min 1  tool calls 3" "$OUT"
contains "turns and context" "turns median 2 (max 2)  ctx 1010->3010" "$OUT"
contains "errors split" "1 hook refusals, 1 other" "$OUT"
contains "poll loop bucketed" "Bash poll/wait         1        60" "$OUT"
contains "cd prefix stripped from the family" "until " "$OUT"
contains "refusal keyed by guard" "1  noise-guard" "$OUT"
run "$TOOL" --dir "$TMP/proj" --json
exit_is "json exits 0" 0 "$RC"
contains "json summary" '"hook_refusals": 1' "$OUT"
run "$TOOL" --dir "$TMP/proj" --since 2099-01-01
exit_is "nothing in range exits 1" 1 "$RC"
run "$TOOL" --dir "$TMP/nope"
exit_is "missing dir exits 2" 2 "$RC"
run "$TOOL" --dir "$TMP/proj" --since 10/11
exit_is "bad --since exits 2" 2 "$RC"
finish
