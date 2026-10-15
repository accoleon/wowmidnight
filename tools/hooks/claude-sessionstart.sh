#!/usr/bin/env bash
#
# claude-sessionstart.sh - Claude Code SessionStart hook. Shows the human the previous sweep's report
# and info lines (as `systemMessage`: the person sees it, it does not enter the model's context) and starts the next
# sweep detached, so the start never waits on it. Also refreshes the status-line cache.
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}

msg=$(cat "$STATE/session-report" "$STATE/session-info" 2>/dev/null)
if [ -n "$msg" ]; then
  printf '%s' "$msg" | python3 -c 'import json,sys; print(json.dumps({"systemMessage": sys.stdin.read().strip()}))'
fi

setsid "$ROOT/tools/hooks/session-sweep.sh" </dev/null >/dev/null 2>&1 &
setsid "$ROOT/tools/hooks/statusline-refresh.sh" --if-idle </dev/null >/dev/null 2>&1 &
exit 0
