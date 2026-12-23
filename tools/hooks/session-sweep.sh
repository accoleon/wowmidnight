#!/usr/bin/env bash
#
# session-sweep.sh - the session-start sweep, harness-neutral: reap stale slice stacks and scan the
# slice branches, run log-retention over the rotated worldserver logs, then write what a human must act
# on to the report file and what was merely done to the info file (only the report raises the
# status line's `⚠ <cause> → <action>` segments, via sweep-attn.sh; the session start shows both). Run DETACHED by
# `claude-sessionstart.sh` (a sweep can take minutes; a session start must not wait for it); the
# NEXT session start shows the report. The omp hooks `stack-reaper.ts` / `slice-hygiene.ts` are the
# same two steps for that harness, and their headers are the rationale (slice runs have no runtime
# cap since item 728; `stack.sh rm --stale` keeps any stack whose creating run is alive or with bots online and skips a held one, reported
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

# A kept stack (creating run alive, bots online, recent start, dirty worktree) is visible, not silent.
keeping=$(printf '%s' "$reaped" | grep -F "keeping '" | grep -vF 'held (awaiting review' | sed 's/^ *//' || true)
if [ -n "$keeping" ]; then
  info+=("stack-keeping: ${keeping//$'\n'/ | }")
fi

# Prune the slice branches: delete the landed ones, archive the squashed, merged and idle ones. A landing may
# still reset `bots`, so this runs only when the landing lock is free (the queue prunes after each landing).
pruned=$(timeout -s KILL 170 python3 tools/lib/landing_lock.py exec --what "session-sweep prune" --no-wait -- \
  tools/framework/framework prune prune 2>&1 | grep -E '^ *(deleted|archived|FAILED)' || true)
[ -z "$pruned" ] || info+=("slice-prune: ${pruned//$'\n'/ | }")
hygiene=$(timeout -s KILL 120 ./framework/work.sh hygiene 2>&1 || true)
signal=$(printf '%s' "$hygiene" | bun tools/hooks/hygiene-signal.ts 2>/dev/null || true)
if [ -n "$signal" ]; then
  headline=$(printf '%s\n' "$hygiene" | grep -m1 '^slices *:' || true)
  report+=("slice-hygiene: $headline" "$signal" "(framework/work.sh hygiene is the whole line)")
fi

# Log retention (user, 2026-10-10; item 596): gzip rotated worldserver logs over 1 day, delete those over
# 5 days, cap the rotated total at 10 GiB. The tool owns the rule (an active `<name>.log` is never
# touched); an hourly systemd timer runs it too (`log-retention install`).
if [ -x tools/log-retention/log-retention ]; then
  lr=$(timeout -s KILL 300 tools/log-retention/log-retention run --json 2>/dev/null)
  rc=$?
  if [ "$rc" -ne 0 ]; then
    report+=("log-retention: failed (exit $rc)")
  else
    msg=$(printf '%s' "$lr" | python3 -c 'import json,sys
r=json.load(sys.stdin)
if r["compressed"] or r["deleted_age"] or r["deleted_cap"]:
    print("log-retention: compressed %d, deleted-age %d, deleted-cap %d, rotated total %d bytes" % (r["compressed"], r["deleted_age"], r["deleted_cap"], r["rotated_total_bytes"]))' 2>/dev/null || true)
    [ -z "$msg" ] || info+=("$msg")
  fi
else
  report+=("log-retention: failed (exit 127)")
fi

tmp=$(mktemp "$STATE/report.XXXXXX")
[ ${#report[@]} -eq 0 ] || printf '%s\n' "${report[@]}" >"$tmp"
mv -f "$tmp" "$STATE/session-report"
tmp=$(mktemp "$STATE/info.XXXXXX")
[ ${#info[@]} -eq 0 ] || printf '%s\n' "${info[@]}" >"$tmp"
mv -f "$tmp" "$STATE/session-info"
