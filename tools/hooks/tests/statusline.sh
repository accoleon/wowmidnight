#!/usr/bin/env bash
# statusline.sh - the status line's rate-based weekly colouring (item 495) and its API credit segment: a
# synthetic session JSON on stdin, a fresh cache file so the detached refresh never runs, no docker. Covers the
# projected bands, the early-window guard (level colour, no marker), the missing-resets_at fallback, NO_COLOR,
# the dropped 5-hour window, and the `api $S/$M · room R/C` segment read from the `usage pace` cache and the ledger.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../statusline.sh"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export WOW_STATE_DIR="$TMP/state"
mkdir -p "$WOW_STATE_DIR"
CACHE="$WOW_STATE_DIR/statusline"
NOW="$(date +%s)"
# The tool reads WOW_NOW instead of its own clock (item 525): every projection and reset time below
# is computed against exactly NOW, however slow the run or wherever a minute boundary falls.
export WOW_NOW="$NOW"
ESC=$'\033'
export WOW_COMPILER_CMD=false   # no compile service
WK=604800  # seven_day window, seconds

# A fresh cache (mtime now) keeps statusline.sh from launching statusline-refresh.sh detached.
sl() { # json -> $OUT, $RC
    printf 'wow: cached' >"$CACHE"
    OUT="$(printf '%s' "$1" | "$TOOL" 2>&1)"; RC=$?
}
json() { # wk wk_resets
    printf '{"rate_limits":{"seven_day":{"used_percentage":%s,"resets_at":%s}}}' "$1" "$2"
}
json_no_reset() { # wk
    printf '{"rate_limits":{"seven_day":{"used_percentage":%s}}}' "$1"
}

# ---- green: the week projects under the sustainable rate (11%, 4 d elapsed)
sl "$(json 11 "$((NOW + WK - 345600))")"
exit_is "green case exits 0" 0 "$RC"
contains "wk project 26% is green" "${ESC}[32m11%" "$OUT"
contains "wk green shows expected 57%" "/57%" "$OUT"

# The expected values still sit mid-integer (item 536 F4), now as margin rather than the only guard.
# ---- yellow: projected 90 < p < 100 (46/0.4970 = 92.5)
sl "$(json 46 "$((NOW + 304200))")"
contains "wk project 92% is yellow" "${ESC}[33m46%" "$OUT"
contains "wk yellow shows expected 49%" "46%${ESC}[0m${ESC}[2m/49%" "$OUT"

# ---- red: projected >= 100 (70/0.4970 = 140.8); the level threshold would not be red yet
sl "$(json 70 "$((NOW + 304200))")"
contains "wk project 140% is red" "${ESC}[31m70%" "$OUT"
contains "wk red shows expected 49%" "70%${ESC}[0m${ESC}[2m/49%" "$OUT"

# ---- early-window guard: 12 h elapsed (43200/604800 = 0.071 < 1/7) -> 55% level-yellow
sl "$(json 55 "$((NOW + WK - 43200))")"
contains "wk guard colours 55% by level (yellow)" "${ESC}[33m55%" "$OUT"
contains "wk guard shows expected 7%" "/7%" "$OUT"

# ---- missing resets_at: fall back to level colouring
sl "$(json_no_reset 20)"
contains "wk no resets_at: 20% level-green" "${ESC}[32m20%" "$OUT"
absent "no resets_at shows no expected" "%${ESC}[0m${ESC}[2m/" "$OUT"

# ---- the plan has no 5-hour window: a five_hour block, if sent, is not shown; the history still records wk
rm -f "$WOW_STATE_DIR/usage-history.jsonl"
sl '{"rate_limits":{"five_hour":{"used_percentage":77,"resets_at":'"$((NOW + 600))"'},"seven_day":{"used_percentage":12,"resets_at":'"$((NOW + 86400))"'}}}'
absent "no 5h segment" "5h" "$OUT"
absent "the five_hour percentage is not shown" "77%" "$OUT"
sl "$(json 13 "$((NOW + 86400))")"
check "history records a seven_day-only reading with a null h5" "null 13" \
  "$(tail -1 "$WOW_STATE_DIR/usage-history.jsonl" | jq -r '"\(.h5) \(.wk)"')"

# ---- NO_COLOR: no escape codes at all
export NO_COLOR=1
sl "$(json 36 "$((NOW + 2730))")"
unset NO_COLOR
contains "NO_COLOR still prints the percentage" "36%" "$OUT"
contains "NO_COLOR still prints the reset time" "↻45m" "$OUT"
absent "NO_COLOR emits no escapes" "${ESC}[" "$OUT"

# ---- the API credit segment: the cached pace names the cycle start, credit, room, caps and ledger; the spend is the
# ledger's sum since the cycle start (an earlier row and a malformed line are skipped)
LEDGER="$TMP/api-ledger.jsonl"
printf '%s\n' '{"ts":"2026-11-20T10:00:00Z","tool":"research","cost_usd":1.5}' '{"ts":"2026-11-01T00:00:00Z","cost_usd":9}' \
  'not json' '{"ts":"2026-12-01T00:00:00Z","tool":"bot-watch","cost_usd":0.255}' >"$LEDGER"
pace_cache() { # room cap api_room api_cap [server_room server_cap] -> the usage pace cache (the writer's share: 0)
    printf '{"cycle_start":"2026-11-10T08:00:00Z","monthly_usd":200.0,"slice_room":%s,"slice_cap":%s,"api_slice_room":%s,"api_slice_cap":%s,"host_server_room":0,"host_server_total_room":%s,"host_server_cap":%s,"ledger":"%s"}' \
      "$1" "$2" "$3" "$4" "${5:-null}" "${6:-null}" "$LEDGER" \
      >"$WOW_STATE_DIR/usage-pace.json"
}
pace_cache 2 4 1 3
export NO_COLOR=1
sl "$(json 20 "$((NOW + 300000))")"
contains "api spend this cycle and the credit, with the free slices of each cap" "| api \$1.76/\$200 · agents 2/4 api 1/3 |" "$OUT"
pace_cache 8 16 null null 3 8
sl "$(json 20 "$((NOW + 300000))")"
contains "the free agents and the free servers" "· agents 8/16 · servers 3/8 |" "$OUT"
pace_cache null null null null
sl "$(json 20 "$((NOW + 300000))")"
contains "no cap: no room shown" "| api \$1.76/\$200 |" "$OUT"
rm -f "$LEDGER"; pace_cache 0 4 null null
sl "$(json 20 "$((NOW + 300000))")"
contains "no ledger yet: \$0.00" "api \$0.00/\$200 · agents 0/4 |" "$OUT"
unset NO_COLOR
sl "$(json 20 "$((NOW + 300000))")"
contains "no room is red" "${ESC}[31m0${ESC}[0m" "$OUT"
offer_cache() { # reset_due seconds_left
    printf '{"reset_due":%s,"reset_expires":"%s","promo_multiplier":2,"promo_ends":"%s"}' "$1" \
      "$(date -u -d "@$((NOW + $2))" +%FT%TZ)" "$(date -u -d "@$((NOW + 90000))" +%FT%TZ)" >"$WOW_STATE_DIR/usage-pace.json"
}
export NO_COLOR=1
offer_cache false 93600; sl "$(json 20 "$((NOW + 300000))")"
contains "a held reset and a promotion with the time left" "| free reset 1d2h · 2x 1d1h |" "$OUT"
offer_cache true 3660; sl "$(json 20 "$((NOW + 300000))")"
contains "a due reset" "| USE FREE RESET 1h1m · 2x" "$OUT"
offer_cache true -5; sl "$(json 20 "$((NOW + 300000))")"
absent "an expired reset is gone" "RESET" "$OUT"
contains "the promotion stays beside an expired reset" "| 2x 1d1h |" "$OUT"
printf '{"reset_due":false,"reset_expires":null,"promo_multiplier":2,"promo_ends":"%s"}' \
  "$(date -u -d "@$((NOW + 90000))" +%FT%TZ)" >"$WOW_STATE_DIR/usage-pace.json"
sl "$(json 20 "$((NOW + 300000))")"
contains "a promotion without a held reset" "| 2x 1d1h |" "$OUT"
unset NO_COLOR
rm -f "$WOW_STATE_DIR/usage-pace.json"
sl "$(json 20 "$((NOW + 300000))")"
absent "no pace cache: no api segment" "api " "$OUT"


# ---- stale cache (item 539): past 120 s the cached facts carry "(Nm ago)"; a fresh one never does.
# WOW_REFRESH_CMD records the detached refresh instead of running docker.
printf '#!/bin/sh\ntouch "%s/refreshed"\n' "$TMP" >"$TMP/refresh-stub"; chmod +x "$TMP/refresh-stub"
export WOW_REFRESH_CMD="$TMP/refresh-stub"
stale() { # age_seconds -> $OUT
    printf 'live up@1 | slices:0 | open:1' >"$CACHE"
    touch -d "@$((NOW - $1))" "$CACHE"; rm -f "$TMP/refreshed"
    OUT="$(printf '{}' | NO_COLOR=1 "$TOOL" 2>&1)"
}
stale 30
absent "30 s cache is not marked" "ago)" "$OUT"
stale 90
absent "90 s cache (TTL + one redraw) is not marked" "ago)" "$OUT"
stale 300
contains "5 min cache is marked" "open:1 (5m ago)" "$OUT"
for _ in 1 2 3 4 5 6 7 8 9 10; do [ -f "$TMP/refreshed" ] && break; sleep 0.1; done
contains "a stale cache launches the refresh" "yes" "$([ -f "$TMP/refreshed" ] && echo yes)"
stale 7300
contains "2 h cache is marked in hours" "(2h ago)" "$OUT"
printf 'live up@1' >"$CACHE"; touch -d "@$((NOW - 300))" "$CACHE"
OUT="$(printf '{}' | "$TOOL" 2>&1)"
contains "colour mode dims the marker" "${ESC}[2m(5m ago)${ESC}[0m" "$OUT"

# ---- the PostToolUse hook refreshes after live-changing commands only
HOOK="$HERE/../statusline-posttool.sh"
posttool() { # command -> yes/no (did it refresh)
    rm -f "$TMP/refreshed"
    jq -nc --arg c "$1" '{tool_name:"Bash",tool_input:{command:$c}}' | "$HOOK"
    [ -f "$TMP/refreshed" ] && echo yes || echo no
}
contains "docker stop refreshes" "yes" "$(posttool 'docker stop wowmidnight-worldserver')"
contains "stack.sh refreshes" "yes" "$(posttool './stack.sh down foo')"
contains "promotion refreshes" "yes" "$(posttool 'tools/framework/framework promotion promote')"
contains "extract --stop-live refreshes" "yes" "$(posttool './extract-client-data.sh --stop-live')"
contains "git status does not" "no" "$(posttool 'git status --short')"
exit_is "hook exits 0 on an empty stdin" 0 "$(: | "$HOOK"; echo $?)"
unset WOW_REFRESH_CMD

# ---- the live, landing and build segments
bar() { # cached line -> $OUT
    printf '%s' "$1" >"$CACHE"
    OUT="$(printf '{}' | "$TOOL" 2>&1)"
}
# shellcheck disable=SC2016  # the stand-in expands it
printf '#!/bin/sh\necho "{\\"jobs\\": 32, \\"running\\": $JOBS_NOW}"\n' >"$TMP/compiler-stub"; chmod +x "$TMP/compiler-stub"
export WOW_COMPILER_CMD="$TMP/compiler-stub" JOBS_NOW=12 NO_COLOR=1
bar "live up@$((NOW - 11520)) | landing #1903 | slices:2 | open:140"
check "live, landing, build" "live up 3h12m | landing #1903 | build 12/32 | slices:2 | open:140" "$OUT"
JOBS_NOW=0; bar "live up@$((NOW - 11520)) | slices:2 | open:140"
check "nothing lands or compiles" "live up 3h12m | slices:2 | open:140" "$OUT"
unset NO_COLOR
bar "live r3 up@$((NOW - 60)) !restart | slices:2 | open:140"
contains "the restart count is red" "${ESC}[1;31mr3${ESC}[0m" "$OUT"
contains "the restart warning is red" "${ESC}[1;31m!restart${ESC}[0m" "$OUT"
export WOW_COMPILER_CMD=false

# ---- the refresh: docker, git and the roadmap are stand-ins in a copy of the tree
FIX="$TMP/fix"; mkdir -p "$FIX/tools/hooks" "$FIX/tools/roadmap" "$FIX/tools/usage" "$FIX/stacks/active" "$FIX/bin"
cp "$HERE/../statusline-refresh.sh" "$FIX/tools/hooks/"
printf '#!/bin/sh\nexit 0\n' | tee "$FIX/tools/usage/usage" >"$FIX/tools/hooks/sweep-attn.sh"
cat >"$FIX/bin/docker" <<'E'
#!/bin/sh
case "$1" in
  exec) echo "TrinityCore rev. 533418109322 2026-01-01 (bots branch)" ;;
  inspect) echo "$RESTARTS|2026-01-01T00:00:00Z|2026-01-01T00:00:01Z" ;;
esac
E
# shellcheck disable=SC2016  # the stand-in expands it
printf '#!/bin/sh\necho "$TIP"\n' >"$FIX/bin/git"
cat >"$FIX/tools/roadmap/roadmap" <<'E'
#!/bin/sh
case "$1 $2" in
  "stats ") echo "by region : open=140 done=1" ;;
  "queue status") echo "$QUEUE" ;;
esac
E
chmod +x "$FIX"/bin/* "$FIX"/tools/*/*
refresh() { # restarts tip queue -> the cached line
    PATH="$FIX/bin:$PATH" WOW_STATE_DIR="$TMP/fixstate" RESTARTS="$1" TIP="$2" QUEUE="$3" "$FIX/tools/hooks/statusline-refresh.sh"
    cat "$TMP/fixstate/statusline"
}
S="$(date -d 2026-01-01T00:00:01Z +%s)"
check "refresh: a healthy live has no SHA and no r0" "live up@$S | slices:0 | open:140" "$(refresh 0 533418109322 '[]')"
check "refresh: restarts are counted" "live r3 up@$S !restart | slices:0 | open:140" "$(refresh 3 533418109322 '[]')"
check "refresh: another revision and a landing" "DRIFT live 53341810 != bots aaaaaaaa up@$S | landing #7 | slices:0 | open:140" \
  "$(refresh 0 aaaaaaaaaaaa '[{"num":7,"state":"landing"},{"num":8,"state":"landed"}]')"

# ---- API session ledger: a session under ~/.claude-api adds only the cost since its last ledger row; a plan
# session (any other config dir) writes none
export RUNTIME_ROOT="$TMP/rt"
export WOW_USAGE_CMD="$HERE/../../usage/usage"
LED="$RUNTIME_ROOT/usage/api-ledger.jsonl"
sess() { # cost -> the status line of session s1 at that cost
    sl "$(printf '{"session_id":"s1","model":{"id":"m"},"cost":{"total_cost_usd":%s}}' "$1")"
}
export CLAUDE_CONFIG_DIR="$TMP/home/.claude-personal"
sess 0.5
[ -e "$LED" ] && had_row=yes || had_row=no
contains "a plan session writes no ledger row" "no" "$had_row"
export CLAUDE_CONFIG_DIR="$TMP/home/.claude-api"
sess 0.5; sess 0.5; sess 1.25; sess 1.25
contains "api session rows: the deltas only" "0.5,0.75" "$(jq -sr 'map(.cost_usd) | join(",")' "$LED")"
contains "api session rows carry tool session" "session" "$(jq -sr 'map(.tool) | unique | join(",")' "$LED")"
unset CLAUDE_CONFIG_DIR RUNTIME_ROOT WOW_USAGE_CMD
finish statusline
