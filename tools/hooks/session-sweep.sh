#!/usr/bin/env bash
#
# session-sweep.sh - the session-start sweep, harness-neutral: reap stale slice stacks and scan the
# slice branches, prune rotated worldserver logs older than 5 days, then write what a human must act
# on to the report file and what was merely done to the info file (only the report raises the
# status line's `⚠ <cause> → <action>` segments, via sweep-attn.sh; the session start shows both). Run DETACHED by
# `claude-sessionstart.sh` (a sweep can take minutes; a session start must not wait for it); the
# NEXT session start shows the report. The omp hooks `stack-reaper.ts` / `slice-hygiene.ts` are the
# same two steps for that harness, and their headers are the rationale (2 h = far past the 50-min
# slice cap; `stack.sh rm --stale` keeps any stack with bots online and skips a held one, reported
# as pending review).
#
#   tools/hooks/session-sweep.sh          sweep and write the report
#   WOW_STATE_DIR=<dir>                   where the report + info live (default ~/.cache/wowmidnight)
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT" || exit 0
[ -x ./stack.sh ] || exit 0

STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
mkdir -p "$STATE"
# One sweep at a time: a second session start while one runs is a no-op.
exec 9>"$STATE/sweep.lock"
flock -n 9 || exit 0

report=()
info=()
reaped=$(timeout -s KILL 180 ./stack.sh rm --stale 2 2>&1 || true)
if [[ "$reaped" =~ reaped[[:space:]]+([1-9][0-9]*) ]]; then
  info+=("stack-reaper: ${reaped//$'\n'/ | }")
fi
# A held stack is the agent's hand-back awaiting review (roadmap item 430): the sweep left it alone,
# so surface it instead of letting it read as "nothing happened".
held=$(printf '%s' "$reaped" | grep -F 'held (awaiting review' | sed 's/^ *//' || true)
if [ -n "$held" ]; then
  report+=("stack-held: awaiting review (./stack.sh release <name> drops a hold):" "$held")
fi

hygiene=$(timeout -s KILL 120 ./framework/work.sh hygiene 2>&1 || true)
signal=$(printf '%s' "$hygiene" | bun tools/hooks/hygiene-signal.ts 2>/dev/null || true)
if [ -n "$signal" ]; then
  headline=$(printf '%s\n' "$hygiene" | grep -m1 '^slices *:' || true)
  report+=("slice-hygiene: $headline" "$signal" "(framework/work.sh hygiene is the whole line)")
fi

# Log retention (user, 2026-10-10): rotated worldserver logs older than 5 days go. Only the rotated
# copies (`<name>.log.<timestamp>`) - an active `<name>.log` is never touched, however old. SqlDetail
# alone rotates every ~12 min, ~2.5 GB per 5 days. `logs/` is a symlink into the runtime dir (item 318).
logdir=$(readlink -f "$ROOT/logs/worldserver" 2>/dev/null || true)
if [ -n "$logdir" ] && [ -d "$logdir" ]; then
  pruned=$(find "$logdir" -maxdepth 1 -type f -name '*.log.*' -mtime +5 -print -delete 2>/dev/null | wc -l)
  [ "$pruned" -eq 0 ] || info+=("log-retention: deleted $pruned rotated worldserver log(s) older than 5 days")
fi

tmp=$(mktemp "$STATE/report.XXXXXX")
[ ${#report[@]} -eq 0 ] || printf '%s\n' "${report[@]}" >"$tmp"
mv -f "$tmp" "$STATE/session-report"
tmp=$(mktemp "$STATE/info.XXXXXX")
[ ${#info[@]} -eq 0 ] || printf '%s\n' "${info[@]}" >"$tmp"
mv -f "$tmp" "$STATE/session-info"
