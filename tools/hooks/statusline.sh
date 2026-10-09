#!/usr/bin/env bash
#
# statusline.sh - Claude Code status line (zero model tokens: the harness draws it, the model never
# reads it). Prints the cached facts from statusline-refresh.sh and re-runs that refresh detached
# when the cache is older than 60 s, so a redraw never waits on docker.
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cat >/dev/null # the session JSON on stdin is not needed
cache="$STATE/statusline"
if [ ! -f "$cache" ] || [ $(( $(date +%s) - $(stat -c %Y "$cache") )) -gt 60 ]; then
  setsid "$ROOT/tools/hooks/statusline-refresh.sh" </dev/null >/dev/null 2>&1 &
fi
if [ -f "$cache" ]; then cat "$cache"; else echo "wow: status pending…"; fi
