#!/usr/bin/env bash
#
# subagent-autohold.sh - SubagentStop hook (roadmap item 432): a wow_slice agent that ends (or is killed
# idle) without handing its stack back leaves it HELD, so the stale sweep never reaps
# unreviewed work. A stack the agent's own background work still runs on is held but left up (autohold). Item N comes from the sibling <transcript>.meta.json description, else the first user
# message. Always exit 0.
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
in=$(cat)
field() { printf '%s' "$in" | python3 -c 'import json,sys; print(json.load(sys.stdin).get(sys.argv[1]) or "")' "$1" 2>/dev/null; }
[ "$(field agent_type)" = wow_slice ] || exit 0
tr=$(field agent_transcript_path)
[ -f "$tr" ] || exit 0
item=""
meta="${tr%.jsonl}.meta.json"
if [ -f "$meta" ]; then
  desc=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("description") or "")' "$meta" 2>/dev/null)
  item=$(printf '%s' "$desc" | grep -oiE '(item |#)[0-9]+' | head -1 | grep -oE '[0-9]+')
fi
if [ -z "$item" ]; then
  item=$(python3 - "$tr" <<'PY' 2>/dev/null
import json, re, sys
for line in open(sys.argv[1], errors="replace"):
    try:
        o = json.loads(line)
    except ValueError:
        continue
    m = o.get("message") or {}
    if o.get("type") == "user" or m.get("role") == "user":
        c = m.get("content")
        if isinstance(c, list):
            c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        r = re.search(r"item (\d+)", c or "")
        print(r.group(1) if r else "")
        break
PY
)
fi
timeout -s KILL 115 "$ROOT/tools/stack/autohold" --item "${item:-?}" --transcript "$tr" >&2 2>&1 || true
exit 0
