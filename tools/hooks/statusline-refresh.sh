#!/usr/bin/env bash
#
# statusline-refresh.sh - compute the status-line facts and cache them (the status line itself only
# reads the cache: it redraws often and `docker exec` costs ~0.5 s). Facts: the live worldserver's rev
# vs the `bots` tip (safety contract #1: image == live == branch tip), the active slice stacks, the
# open roadmap items, and whether the last session sweep left something to act on (`session-report`;
# the sweep's informational lines go to `session-info` and never raise the flag).
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT" || exit 0
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
mkdir -p "$STATE"
exec 9>"$STATE/statusline.lock"
flock -n 9 || exit 0

live=$(timeout 5 docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version 2>/dev/null |
  sed -nE 's/.*rev\. ([0-9a-f]{7,}).*/\1/p' | head -1)
tip=$(git -C trinitycore rev-parse --short=12 refs/heads/bots 2>/dev/null || true)
if [ -z "$live" ]; then
  drift="live:down"
elif [ -n "$tip" ] && [ "${tip:0:${#live}}" = "$live" ]; then
  drift="live=bots ${live:0:8}"
else
  drift="DRIFT live ${live:0:8} != bots ${tip:0:8}"
fi

stacks=$(find stacks/active/ -mindepth 1 -maxdepth 1 -type d 2>/dev/null | wc -l)
open=$(tools/roadmap/roadmap stats 2>/dev/null | sed -nE 's/^by region *:.*open=([0-9]+).*/\1/p')
attn=""
[ -s "$STATE/session-report" ] && attn=" | ⚠ sweep report"

tmp=$(mktemp "$STATE/statusline.XXXXXX")
printf '%s | slices:%s | open:%s%s\n' "$drift" "$stacks" "${open:-?}" "$attn" >"$tmp"
mv -f "$tmp" "$STATE/statusline"
