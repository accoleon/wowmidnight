#!/usr/bin/env bash
#
# sweep-attn.sh - the status line's sweep flag (item 523): read the last session sweep's report
# (`session-report`, written by session-sweep.sh), drop what is already resolved, and print one
# ` | ⚠ <cause> → <action>` segment per cause still open (nothing when the report is empty).
#
#   held stack   ` | ⚠ held: start505 → review, ./stack.sh rm start505` - dropped (and pruned from the
#                report) once stacks/active/<name>/.hold is gone (reaped or released)
#   hygiene      ` | ⚠ hygiene: 2 ready, 1 stale → framework/work.sh hygiene` - re-judged by the next
#                sweep (the scan takes minutes; the refresh must not run it)
#   anything else ` | ⚠ sweep → cat <report>` - a line this parser does not know is shown, not hidden
#
#   sweep-attn.sh                  print the segments (statusline-refresh.sh appends them)
#   WOW_STATE_DIR=<dir>            where session-report lives (default ~/.cache/wowmidnight)
#   WOW_STACKS_DIR=<dir>           the active stacks (default <repo>/stacks/active)
set -uo pipefail

ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
STACKS=${WOW_STACKS_DIR:-$ROOT/stacks/active}
report="$STATE/session-report"
[ -s "$report" ] || exit 0

held_lines=() held_names=() rest=() hyg="" other=0 section="" changed=0
while IFS= read -r l || [ -n "$l" ]; do
  case "$l" in
    "stack-held: "*) section=held ;;
    "keeping '"*"' held"*)
      name=${l#keeping \'}; name=${name%%\'*}
      if [ -f "$STACKS/$name/.hold" ]; then held_lines+=("$l"); held_names+=("$name"); else changed=1; fi ;;
    "slice-hygiene: "*)
      section=hyg; rest+=("$l")
      if [[ $l =~ \(([0-9]+)\ ready,\ ([0-9]+)\ stale ]]; then
        hyg="${BASH_REMATCH[1]} ready, ${BASH_REMATCH[2]} stale"
      else
        hyg="scan output changed or failed"
      fi ;;
    *)
      rest+=("$l")
      [ "$section" = hyg ] || other=1 ;;
  esac
done <"$report"

if [ "$changed" = 1 ]; then
  tmp=$(mktemp "$STATE/report.XXXXXX")
  {
    if [ ${#held_lines[@]} -gt 0 ]; then
      printf '%s\n' "stack-held: awaiting review (./stack.sh release <name> drops a hold):" "${held_lines[@]}"
    fi
    [ ${#rest[@]} -eq 0 ] || printf '%s\n' "${rest[@]}"
  } >"$tmp"
  mv -f "$tmp" "$report"
fi

out=""
if [ ${#held_names[@]} -eq 1 ]; then
  out+=" | ⚠ held: ${held_names[0]} → review, ./stack.sh rm ${held_names[0]}"
elif [ ${#held_names[@]} -gt 1 ]; then
  out+=" | ⚠ held: ${held_names[*]} → review, ./stack.sh rm <name>"
fi
[ -z "$hyg" ] || out+=" | ⚠ hygiene: $hyg → framework/work.sh hygiene"
[ "$other" = 0 ] || out+=" | ⚠ sweep → cat ${report/#$HOME/\~}"
printf '%s' "$out"
