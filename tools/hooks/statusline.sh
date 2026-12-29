#!/usr/bin/env bash
#
# statusline.sh - Claude Code status line (zero model tokens: the harness draws it, the model never
# reads it). Prints the cached facts from statusline-refresh.sh and re-runs that refresh detached
# when the cache is older than 60 s, so a redraw never waits on docker.
STATE=${WOW_STATE_DIR:-$HOME/.cache/wowmidnight}
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
# Rate-projection constants (item 495). The status line colours the weekly percentage by the
# projected end-of-window rate, not the current level. RATE_SUSTAINABLE is the projected %
# at/above which the burn is not sustainable; RATE_GUARD_WK suppresses projection early in the
# week, where too little time has elapsed to extrapolate (1 day = 1/7). The plan has no 5-hour
# window, so only the weekly one is shown.
RATE_SUSTAINABLE=90
RATE_GUARD_WK=0.142857
in=$(cat) # the session JSON on stdin: context window, model, cost
# One clock read per redraw; WOW_NOW pins it (tools/hooks/tests/statusline.sh, item 525).
now=${WOW_NOW:-$(date +%s)}
cache="$STATE/statusline"
# Cache age (item 539). Past STALE_SEC the cached facts get a dim "(4m ago)": the redraw that finds a
# stale cache prints it before the detached refresh lands, and a refresh that keeps failing must not
# look current. 120 s = the 60 s TTL + the 30 s refreshInterval + slack, so a healthy bar never shows it.
STALE_SEC=120
age=0; [ -f "$cache" ] && age=$(( now - $(stat -c %Y "$cache") ))
if [ ! -f "$cache" ] || [ "$age" -gt 60 ]; then
  # WOW_REFRESH_CMD stands in for the refresh in tools/hooks/tests/statusline.sh (no docker there)
  setsid "${WOW_REFRESH_CMD:-$ROOT/tools/hooks/statusline-refresh.sh}" --if-idle </dev/null >/dev/null 2>&1 &
fi
# Colours: labels dim, percentages green/yellow/red by load, reset times cyan. NO_COLOR=1 turns them off.
if [ -n "${NO_COLOR:-}" ]; then nc=1; else nc=0; fi
# shellcheck disable=SC2016  # jq source, not shell: its $vars are jq's
JQDEF='
  def esc: "\u001b[";
  def c($n): if $nc == 1 then "" else esc + ($n|tostring) + "m" end;
  def rs: c(0);
  def lab($t): c(2) + $t + rs;
  def pct($p): (if $p >= 80 then 31 elif $p >= 50 then 33 else 32 end) as $k | c($k) + ($p|tostring) + "%" + rs;
  # ratepct: "used%/expected%", where expected is the elapsed share of the window (the even-pace use by
  # now), coloured by the projected end-of-window rate. $resets_at is unix seconds (null -> level colour,
  # no expected); $window/$guard are the window length and the early-window no-projection threshold.
  def ratepct($p; $resets_at; $window; $guard):
    if $resets_at == null then pct($p)
    else (1 - (($resets_at - $now) / $window)) as $e
      | (if $e < 0 then 0 elif $e > 1 then 1 else $e end) as $e
      | c(2) + "/" + ($e * 100 | floor | tostring) + "%" + rs as $exp
      | if $e < $guard then pct($p) + $exp
        else ($p / $e) as $proj
          | (if ($p >= 100 or $proj >= 100) then 31
             elif $proj > $sustain then 33 else 32 end) as $k
          | c($k) + ($p|tostring) + "%" + rs + $exp
        end
    end;
  def sep: c(2) + " | " + rs;
'
# context: used tokens / window and percent, from the session JSON (empty if the fields are absent)
ctx=$(printf '%s' "$in" | jq -r --argjson nc "$nc" --argjson now "$now" \
  --argjson sustain "$RATE_SUSTAINABLE" "$JQDEF"'
  .context_window as $c | select($c != null) |
  (($c.current_usage // {}) | (.input_tokens // 0) + (.cache_creation_input_tokens // 0) + (.cache_read_input_tokens // 0)) as $u |
  ($c.context_window_size // 0) as $w |
  (if $w > 0 and $u > 0 then ($u * 100 / $w | floor) else ($c.used_percentage // empty | floor) end) as $p |
  (if $u > 0 then (($u / 1000 | floor | tostring) + "k") else "?" end) as $uk |
  lab("ctx ") + pct($p) + lab(" (" + $uk + (if $w > 0 then "/" + (($w / 1000 | floor | tostring) + "k") else "" end) + ")")' 2>/dev/null)
# subscription limit: weekly use + time to reset (absent for API-key sessions)
lim=$(printf '%s' "$in" | jq -r --argjson nc "$nc" --argjson now "$now" \
  --argjson sustain "$RATE_SUSTAINABLE" --argjson gwk "$RATE_GUARD_WK" "$JQDEF"'
  def left: (. - $now) as $d | if $d <= 0 then "now" elif $d >= 86400 then "\($d/86400|floor)d\(($d%86400)/3600|floor)h" elif $d >= 3600 then "\($d/3600|floor)h\(($d%3600)/60|floor)m" else "\($d/60|floor)m" end;
  def seg($k; $n; $window; $guard): .rate_limits[$k] // empty
    | (if .resets_at then (.resets_at|tonumber) else null end) as $ra
    | lab($n + " ") + ratepct(.used_percentage|floor; $ra; $window; $guard)
      + (if $ra then " " + c(36) + "↻" + ($ra|left) + rs else "" end);
  [seg("seven_day"; "wk"; 604800; $gwk)] | join(c(2) + " · " + rs)' 2>/dev/null)
# API credit, the free agents of the cap (the plan's, then the API credit's for dispatched runs) and the free slice servers of the host's: the cycle start, credit, room and caps from the cache `usage pace` writes (the
# PreToolUse pace guard and statusline-refresh.sh run it), the spend summed from the ledger since that start
pace="$STATE/usage-pace.json"
api=""
if [ -f "$pace" ]; then
  IFS=$'\t' read -r p_start p_monthly p_room p_ledger p_aroom p_cap p_acap p_sroom p_scap < <(jq -r \
    '[.cycle_start // "", (.monthly_usd // 0 | floor), (.slice_room // "-"), .ledger // "", (.api_slice_room // "-"), (.slice_cap // "-"), (.api_slice_cap // "-"), (.host_server_total_room // "-"), (.host_server_cap // "-")] | @tsv' "$pace" 2>/dev/null)
  spent=0
  if [ -n "${p_ledger:-}" ] && [ -f "$p_ledger" ]; then
    spent=$(jq -nR --arg start "${p_start:-}" \
      '[inputs | fromjson? | select(type == "object" and (.ts // "") >= $start) | (.cost_usd // 0)] | add // 0' \
      "$p_ledger" 2>/dev/null || echo 0)
  fi
  api=$(jq -nr --argjson nc "$nc" --argjson now "$now" --argjson sustain "$RATE_SUSTAINABLE" --argjson spent "${spent:-0}" --arg monthly "${p_monthly:-0}" --arg room "${p_room:--}" --arg aroom "${p_aroom:--}" \
    --arg cap "${p_cap:--}" --arg acap "${p_acap:--}" --arg sroom "${p_sroom:--}" --arg scap "${p_scap:--}" "$JQDEF"'
    def of($cap): if $cap == "-" then "" else lab("/" + $cap) end;
    def money: (. * 100 | round) as $c | "\($c / 100 | floor)." + ($c % 100 | tostring | if length < 2 then "0" + . else . end);
    def room($n; $cap): c(if ($n | tonumber) <= 0 then 31 else 32 end) + $n + rs + of($cap);
    lab("api ") + "$" + ($spent | money) + lab("/$" + $monthly)
      + (if $room == "-" then "" else c(2) + " · " + rs + lab("agents ") + room($room; $cap) end)
      + (if $aroom == "-" then "" else lab(" api ") + room($aroom; $acap) end)
      + (if $sroom == "-" then "" else c(2) + " · " + rs + lab("servers ") + room($sroom; $scap) end)' 2>/dev/null)
fi
# a held limit reset (red when it is due) and a running usage promotion, from the same cache
offer=""
if [ -f "$pace" ]; then
  offer=$(jq -r --argjson nc "$nc" --argjson now "$now" --argjson sustain "$RATE_SUSTAINABLE" "$JQDEF"'
    def until: (fromdateiso8601 - $now) as $d | select($d > 0)
      | if $d >= 86400 then "\($d/86400|floor)d\(($d%86400)/3600|floor)h" else "\($d/3600|floor)h\(($d%3600)/60|floor)m" end;
    [ ((.reset_expires // empty | until) as $u | c(if .reset_due then 31 else 33 end)
        + (if .reset_due then "USE FREE RESET " else "free reset " end) + $u + rs),
      ((.promo_multiplier // empty) as $m | (.promo_ends | until) as $u | c(32) + "\($m)x " + rs + c(36) + $u + rs)
    ] | join(c(2) + " · " + rs)' "$pace" 2>/dev/null)
fi
mkdir -p "$STATE"; printf '%s' "$in" >"$STATE/statusline-input.json" 2>/dev/null # last session JSON, for field debugging
# quota history (roadmap 423): one line per reading, so `usage` can price any past interval (the main-work
# fallback); trimmed by size to roughly the last week
hist="$STATE/usage-history.jsonl"
# (h5 is null on a plan without the 5-hour window)
printf '%s' "$in" | jq -c --argjson now "$now" 'select(.rate_limits.seven_day) |
  {ts: $now, h5: (.rate_limits.five_hour.used_percentage // null), wk: .rate_limits.seven_day.used_percentage,
   h5_resets_at: (.rate_limits.five_hour.resets_at // null | if . == null then null else tonumber end),
   wk_resets_at: (.rate_limits.seven_day.resets_at|tonumber),
   usd: .cost.total_cost_usd, session_id, model: (.model.id // "")}' >>"$hist" 2>/dev/null
if [ "$(stat -c %s "$hist" 2>/dev/null || echo 0)" -gt 4000000 ]; then
  tail -n 20000 "$hist" >"$hist.tmp" 2>/dev/null && mv -f "$hist.tmp" "$hist"
fi
# API ledger: a session billed to the API key (its config dir is ~/.claude-api, which the `claude-api` wrapper sets
# and a plan session never has; ANTHROPIC_API_KEY can be exported in a shell without billing the session) adds its
# cost since its last ledger row, so interactive API sessions count against the credit like the headless tools do
case "${CLAUDE_CONFIG_DIR:-}" in
  */.claude-api|*/.claude-api/)
    IFS=$'\t' read -r l_session l_cost l_model < <(printf '%s' "$in" | jq -r \
      '[.session_id // "", (.cost.total_cost_usd // 0), (.model.id // "")] | @tsv' 2>/dev/null)
    if [ -n "${l_session:-}" ] && [ "${l_cost:-0}" != 0 ]; then
      timeout 5 "${WOW_USAGE_CMD:-$ROOT/tools/usage/usage}" ledger session --session "$l_session" --cost "$l_cost" \
        --model "${l_model:-}" </dev/null >/dev/null 2>&1 || true
    fi ;;
esac
line="wow: status pending…"; [ -f "$cache" ] && line=$(cat "$cache")
# live uptime (item 491): the cache holds `up@<StartedAt epoch>`; render it now, red < 5 min, orange
# 5-15 min, green after (a crash loop never leaves red)
if [[ $line =~ up@([0-9]+) ]]; then
  up=$(( now - BASH_REMATCH[1] )); (( up < 0 )) && up=0
  if (( up >= 86400 )); then ut="$((up / 86400))d$((up % 86400 / 3600))h"
  elif (( up >= 3600 )); then ut="$((up / 3600))h$((up % 3600 / 60))m"
  else ut="$((up / 60))m"; fi
  if [ "$nc" = 0 ]; then
    if (( up < 300 )); then k='31'; elif (( up < 900 )); then k='38;5;208'; else k='32'; fi
    ut=$'\033['"${k}m${ut}"$'\033[0m'
  fi
  line=${line/up@${BASH_REMATCH[1]}/up $ut}
fi
# the compile service's jobs while files compile: read at print time, a build is shorter than the cache's life
build=$(timeout 1 "${WOW_COMPILER_CMD:-$ROOT/tools/build/compiler}" status --json 2>/dev/null |
  jq -r 'select((.running // 0) > 0) | "build \(.running)/\(.jobs)"' 2>/dev/null)
if [ -n "$build" ]; then
  if [[ $line == *" | slices:"* ]]; then line="${line/ | slices:/ | $build | slices:}"; else line="$line | $build"; fi
fi
# colour the cached drift/slices/open facts at print time (the cache stays plain text)
if [ "$nc" = 0 ]; then
  d=$'\033[2m'; r=$'\033[0m'
  line=$(printf '%s' "$line" | sed -E \
    -e "s/^(live) /\x1b[32m\1${r} /" \
    -e "s/^(DRIFT) (live) ([0-9a-f]+) (!=) (bots) ([0-9a-f]+)/\x1b[1;31m\1${r} ${d}\2${r} \x1b[31m\3${r} ${d}\4 \5${r} \x1b[36m\6${r}/" \
    -e "s/ (r[1-9][0-9]*) / \x1b[1;31m\1${r} /" \
    -e "s/ (!restart)/ \x1b[1;31m\1${r}/" \
    -e "s/^(live:down)/\x1b[1;31m\1${r}/" \
    -e "s/\| (landing) ([#0-9,]+)/${d}|${r} ${d}\1${r} \x1b[33m\2${r}/" \
    -e "s/\| (build) ([0-9]+)(\/[0-9]+)/${d}|${r} ${d}\1${r} \x1b[36m\2${r}${d}\3${r}/" \
    -e "s/\| (slices):([0-9]+)/${d}|${r} ${d}\1:${r}\x1b[36m\2${r}/" \
    -e "s/\| (open):([0-9?]+)/${d}|${r} ${d}\1:${r}\x1b[35m\2${r}/" \
    -e "s/(⚠ [^|]*)/\x1b[1;33m\1${r}/g")
fi
if [ "$age" -gt "$STALE_SEC" ]; then
  if (( age >= 3600 )); then at="$((age / 3600))h"; else at="$((age / 60))m"; fi
  if [ "$nc" = 0 ]; then line="$line"$' \033[2m'"($at ago)"$'\033[0m'; else line="$line ($at ago)"; fi
fi
if [ "$nc" = 0 ]; then sep=$'\033[2m | \033[0m'; else sep=" | "; fi
out="$ctx"
[ -n "$lim" ] && out="${out:+$out$sep}$lim"
[ -n "$offer" ] && out="${out:+$out$sep}$offer"
[ -n "$api" ] && out="${out:+$out$sep}$api"
if [ -n "$out" ]; then printf '%s%s%s\n' "$out" "$sep" "$line"; else printf '%s\n' "$line"; fi
