#!/usr/bin/env bash
#
# statusline-refresh.sh - compute the status-line facts and cache them (the status line itself only
# reads the cache: it redraws often and `docker exec` costs ~0.5 s). Facts: the live worldserver's rev
# when it is not the `bots` tip (image == live == branch tip), the item the merge queue is landing, the active slice
# stacks, the open roadmap items, and what the last session sweep left to act on (`session-report`, each cause
# named with its action by sweep-attn.sh; the informational lines go to `session-info` and never raise it).
#
# Live restart facts: `r<RestartCount>` when it is not 0 and `up@<StartedAt epoch>` (the
# status line renders it as a coloured uptime at print time). `promote` recreates the container, so
# Created == the promote and RestartCount starts at 0; a start later than Created is a known event only
# when it was acknowledged (`--ack`, which `stack.sh template` runs after it restarts the live worldserver).
# A crash restart (RestartCount > 0) or an unacknowledged start adds `!restart`.
#
#   statusline-refresh.sh            refresh the cache now, waiting up to 10 s for a refresh already
#                                    running (the call after a live state change: stack.sh, promote,
#                                    extract --stop-live, the PostToolUse hook - item 539)
#   statusline-refresh.sh --if-idle  refresh unless one is already running (the detached callers:
#                                    the status line's 60 s TTL and SessionStart)
#   statusline-refresh.sh --ack      record the live worldserver's current start as requested, then refresh
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT" || exit 0
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
mkdir -p "$STATE"
LIVE_CONTAINER=wowmidnight-worldserver
ack_file="$STATE/live-restart-ack"
if [ "${1:-}" = --ack ]; then
  docker inspect -f '{{.State.StartedAt}}' "$LIVE_CONTAINER" >"$ack_file" 2>/dev/null || rm -f "$ack_file"
fi
exec 9>"$STATE/statusline.lock"
# A forced refresh must not lose to one that read docker before the state changed: wait it out.
if [ "${1:-}" = --if-idle ]; then flock -n 9 || exit 0; else flock -w 10 9 || exit 0; fi

live=$(timeout 5 docker exec "$LIVE_CONTAINER" /usr/local/bin/worldserver --version 2>/dev/null |
  sed -nE 's/.*rev\. ([0-9a-f]{7,}).*/\1/p' | head -1)
tip=$(git -C trinitycore rev-parse --short=12 refs/heads/bots 2>/dev/null || true)
if [ -z "$live" ]; then
  drift="live:down"
elif [ -n "$tip" ] && [ "${tip:0:${#live}}" = "$live" ]; then
  drift="live"
else
  drift="DRIFT live ${live:0:8} != bots ${tip:0:8}"
fi
if [ -n "$live" ]; then
  IFS='|' read -r rcount created started < <(timeout 5 docker inspect \
    -f '{{.RestartCount}}|{{.Created}}|{{.State.StartedAt}}' "$LIVE_CONTAINER" 2>/dev/null)
  c_s=$(date -d "${created:-}" +%s 2>/dev/null || echo 0)
  s_s=$(date -d "${started:-}" +%s 2>/dev/null || echo 0)
  if [ "$s_s" -gt 0 ]; then
    [ "${rcount:-0}" = 0 ] || drift="$drift r$rcount"
    drift="$drift up@$s_s"
    # 60 s: the Created->Start gap of a promote's --force-recreate (RESTART_SLACK_SEC in framework/lib/live-health.mjs)
    known=0
    if [ $(( s_s - c_s )) -le 60 ] || [ "$started" = "$(cat "$ack_file" 2>/dev/null)" ]; then known=1; fi
    if [ "${rcount:-0}" != 0 ] || [ "$known" = 0 ]; then drift="$drift !restart"; fi
  fi
fi

# the items the merge queue is landing: landing #12,#34
landing=$(tools/roadmap/roadmap queue status --json 2>/dev/null |
  jq -r '[.[] | select(.state == "landing") | "#\(.num)"] | unique | join(",")' 2>/dev/null)
[ -n "$landing" ] && drift="$drift | landing $landing"

# a slice stack has a .env; the stage files' directory and a removed stack's leftover build/ do not
stacks=$(find stacks/active/ -mindepth 2 -maxdepth 2 -name .env 2>/dev/null | wc -l)
open=$(tools/roadmap/roadmap stats 2>/dev/null | sed -nE 's/^by region *:.*open=([0-9]+).*/\1/p')
# the sweep's open causes, each with its action; resolved held stacks drop out (item 523)
attn=$(tools/hooks/sweep-attn.sh 2>/dev/null || true)

disp=""
# auto-verifiable deliveries awaiting their plan's run (item 611): verify:555,560
vfy=$(tools/roadmap/roadmap ids --status verifying 2>/dev/null | cut -f1 | paste -sd, -)
[ -n "$vfy" ] && disp="$disp | verify:$vfy"
# failed auto verifications awaiting a person's verify / verify --fail: vfail:638
vfl=$(tools/roadmap/roadmap ids --status auto-verify-failed 2>/dev/null | cut -f1 | paste -sd, -)
[ -n "$vfl" ] && disp="$disp | vfail:$vfl"

# the plan/API pace cache the status line's `api $S/$M · agents R/C · servers R/C` segment reads ($STATE/usage-pace.json)
timeout 5 tools/usage/usage pace --json >/dev/null 2>&1 || true
# limit resets and promotions: detached (it reads the network when a source is due) and without this script's lock
setsid timeout 900 tools/usage/usage offers refresh </dev/null >/dev/null 2>&1 9>&- &

tmp=$(mktemp "$STATE/statusline.XXXXXX")
printf '%s | slices:%s | open:%s%s%s\n' "$drift" "$stacks" "${open:-?}" "$attn" "$disp" >"$tmp"
mv -f "$tmp" "$STATE/statusline"
