#!/usr/bin/env bash
#
# statusline.sh - Claude Code status line (zero model tokens: the harness draws it, the model never
# reads it). Prints the cached facts from statusline-refresh.sh and re-runs that refresh detached
# when the cache is older than 60 s, so a redraw never waits on docker.
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
in=$(cat) # the session JSON on stdin: context window, model, cost
cache="$STATE/statusline"
if [ ! -f "$cache" ] || [ $(( $(date +%s) - $(stat -c %Y "$cache") )) -gt 60 ]; then
  setsid "$ROOT/tools/hooks/statusline-refresh.sh" </dev/null >/dev/null 2>&1 &
fi
# context: used tokens / window and percent, from the session JSON (empty if the fields are absent)
ctx=$(printf '%s' "$in" | jq -r '
  .context_window as $c | select($c != null) |
  (($c.current_usage // {}) | (.input_tokens // 0) + (.cache_creation_input_tokens // 0) + (.cache_read_input_tokens // 0)) as $u |
  ($c.context_window_size // 0) as $w |
  (if $w > 0 and $u > 0 then ($u * 100 / $w | floor) else ($c.used_percentage // empty | floor) end) as $p |
  (if $u > 0 then (($u / 1000 | floor | tostring) + "k") else "?" end) as $uk |
  "ctx " + ($p | tostring) + "% (" + $uk + (if $w > 0 then "/" + (($w / 1000 | floor | tostring) + "k") else "" end) + ")"' 2>/dev/null)
# subscription limits: 5-hour and weekly use + time to reset (absent for API-key sessions)
lim=$(printf '%s' "$in" | jq -r --argjson now "$(date +%s)" '
  def left: (. - $now) as $d | if $d <= 0 then "now" elif $d >= 86400 then "\($d/86400|floor)d\(($d%86400)/3600|floor)h" elif $d >= 3600 then "\($d/3600|floor)h\(($d%3600)/60|floor)m" else "\($d/60|floor)m" end;
  def seg($k; $n): .rate_limits[$k] // empty | "\($n) \(.used_percentage|floor)%" + (if .resets_at then " ↻" + (.resets_at|tonumber|left) else "" end);
  [seg("five_hour"; "5h"), seg("seven_day"; "wk")] | join(" · ")' 2>/dev/null)
mkdir -p "$STATE"; printf '%s' "$in" >"$STATE/statusline-input.json" 2>/dev/null # last session JSON, for field debugging
[ -n "$lim" ] && ctx="${ctx:+$ctx | }$lim"
line="wow: status pending…"; [ -f "$cache" ] && line=$(cat "$cache")
if [ -n "$ctx" ]; then echo "$ctx | $line"; else echo "$line"; fi
