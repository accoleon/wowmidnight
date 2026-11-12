#!/usr/bin/env bash
# Selftest for tools/hooks/subagent-acceptance.sh: a fake tree whose roadmap CLI logs its argv.
set -u
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
mkdir -p "$T/tools/hooks" "$T/tools/roadmap" "$T/s/subagents"
cp "$HERE/../subagent-acceptance.sh" "$T/tools/hooks/"
printf '#!/bin/sh\necho "$@" >> "%s/calls"\n' "$T" > "$T/tools/roadmap/roadmap"; chmod +x "$T/tools/roadmap/roadmap"
fail=0
run() { # <name> <agent_type> <description> <final text> <want call line or "">
  local tr="$T/s/subagents/agent-a1.jsonl"; rm -f "$T/calls"
  printf '{"description":"%s"}' "$3" > "${tr%.jsonl}.meta.json"
  python3 -c 'import json,sys; print(json.dumps({"type":"user","message":{"content":"do it"}})); print(json.dumps({"type":"assistant","message":{"content":[{"type":"text","text":sys.argv[1]}]}}))' "$4" > "$tr"
  printf '{"agent_type":"%s","agent_transcript_path":"%s","agent_id":"a1"}' "$2" "$tr" | "$T/tools/hooks/subagent-acceptance.sh"
  local got; got=$(cat "$T/calls" 2>/dev/null)
  if [ "$got" = "$5" ]; then echo "ok   $1"; else echo "FAIL $1: got '$got' want '$5'"; fail=1; fi
}
run "pass recorded" wow_slice "item 42: fix" $'## Summary\nx\nacceptance: pass' "run acceptance 42 pass --source agent:a1"
run "fail recorded" wow_tooling "#7 tool" $'acceptance: fail' "run acceptance 7 fail --source agent:a1"
run "missing line is not-run" wow_slice "item 42: fix" "done" "run acceptance 42 not-run --source agent:a1"
run "other agent ignored" Explore "item 42" "acceptance: pass" ""
run "no item ignored" wow_slice "fix it" "acceptance: pass" ""
if [ "$fail" = 0 ]; then echo "subagent-acceptance selftest: ALL OK"; else echo "subagent-acceptance selftest: FAILED"; exit 1; fi
