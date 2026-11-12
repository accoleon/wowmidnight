#!/usr/bin/env bash
#
# subagent-acceptance.sh - SubagentStop hook: a wow_slice / wow_tooling run's report carries one
# `acceptance: pass|fail|not-run` line; record it on the item (`roadmap run acceptance N X`), so the
# queue-add guard can read the item's last result. Item N comes from the agent's .meta.json description,
# else its first prompt; a report with no line records `not-run`. Always exit 0.
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
in=$(cat)
read -r agent tr aid < <(printf '%s' "$in" | python3 -c '
import json, sys
d = json.load(sys.stdin)
print(d.get("agent_type") or "-", d.get("agent_transcript_path") or "-", d.get("agent_id") or "-")
' 2>/dev/null)
case "$agent" in wow_slice|wow_tooling) ;; *) exit 0 ;; esac
[ -f "$tr" ] || exit 0
read -r item acc < <(python3 - "$tr" <<'PY' 2>/dev/null
import json, os, re, sys
tr = sys.argv[1]
item = ""
try:
    desc = json.load(open(tr[:-len(".jsonl")] + ".meta.json")).get("description") or ""
    m = re.search(r"(?:item |#)(\d+)", desc, re.I)
    item = m.group(1) if m else ""
except (OSError, ValueError):
    pass

def text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict))
    return ""

first_user, last_text = None, ""
for line in open(tr, errors="replace"):
    try:
        o = json.loads(line)
    except ValueError:
        continue
    m = o.get("message") or {}
    if o.get("type") == "user" and first_user is None:
        first_user = text(m.get("content"))
    elif o.get("type") == "assistant":
        t = text(m.get("content"))
        if t.strip():
            last_text = t
if not item and first_user:
    m = re.search(r"item (\d+)", first_user)
    item = m.group(1) if m else ""
acc = re.findall(r"^\s*acceptance:\s*(pass|fail|not-run)\b", last_text, re.M)
print(item or "-", acc[-1] if acc else "not-run")
PY
)
[ -n "$item" ] && [ "$item" != "-" ] || exit 0
timeout 20 "$ROOT/tools/roadmap/roadmap" run acceptance "$item" "$acc" --source "agent:$aid" >/dev/null 2>&1 || true
exit 0
