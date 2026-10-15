#!/usr/bin/env bash
# statusline.sh - the status line's rate-based 5h/wk colouring (item 495): a synthetic session JSON
# on stdin, a fresh cache file so the detached refresh never runs, no docker. Covers the projected
# bands for both windows, the early-window guard (level colour, no marker), the missing-resets_at
# fallback and NO_COLOR.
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
H5=18000   # five_hour window, seconds
WK=604800  # seven_day window, seconds

# A fresh cache (mtime now) keeps statusline.sh from launching statusline-refresh.sh detached.
sl() { # json -> $OUT, $RC
    printf 'wow: cached' >"$CACHE"
    OUT="$(printf '%s' "$1" | "$TOOL" 2>&1)"; RC=$?
}
json() { # h5 h5_resets wk wk_resets
    printf '{"rate_limits":{"five_hour":{"used_percentage":%s,"resets_at":%s},"seven_day":{"used_percentage":%s,"resets_at":%s}}}' \
        "$1" "$2" "$3" "$4"
}
json_no_reset() { # h5 wk
    printf '{"rate_limits":{"five_hour":{"used_percentage":%s},"seven_day":{"used_percentage":%s}}}' "$1" "$2"
}

# ---- green: both windows project under the sustainable rate (5h 20%, 2.5 h elapsed; wk 11%, 4 d)
sl "$(json 20 "$((NOW + H5 - 9000))" 11 "$((NOW + WK - 345600))")"
exit_is "green case exits 0" 0 "$RC"
contains "5h project 40% is green" "${ESC}[32m20%" "$OUT"
contains "wk project 26% is green" "${ESC}[32m11%" "$OUT"
absent "green has no projection marker" "→~" "$OUT"

# The expected values still sit mid-integer (item 536 F4), now as margin rather than the only guard.
# ---- yellow: projected 90 < p < 100 (48/0.4967 = 96.6; 46/0.4970 = 92.5)
sl "$(json 48 "$((NOW + 9060))" 46 "$((NOW + 304200))")"
contains "5h project 96% is yellow" "${ESC}[33m48%" "$OUT"
contains "5h yellow shows the projection" "→~96%" "$OUT"
contains "wk project 92% is yellow" "${ESC}[33m46%" "$OUT"
contains "wk yellow shows the projection" "→~92%" "$OUT"

# ---- red: projected >= 100 (75/0.495 = 151.5; 70/0.4970 = 140.8); the level threshold would not be red yet
sl "$(json 75 "$((NOW + 9090))" 70 "$((NOW + 304200))")"
contains "5h project 151% is red" "${ESC}[31m75%" "$OUT"
contains "5h red shows the projection" "→~151%" "$OUT"
contains "wk project 140% is red" "${ESC}[31m70%" "$OUT"
contains "wk red shows the projection" "→~140%" "$OUT"

# ---- early-window guard: too little elapsed, colour by level and never project
# 5h: 10 min elapsed (600/18000 = 0.033 < 0.10) -> 60% level-yellow
# wk: 12 h elapsed (43200/604800 = 0.071 < 1/7)  -> 55% level-yellow
sl "$(json 60 "$((NOW + H5 - 600))" 55 "$((NOW + WK - 43200))")"
contains "5h guard colours 60% by level (yellow)" "${ESC}[33m60%" "$OUT"
contains "wk guard colours 55% by level (yellow)" "${ESC}[33m55%" "$OUT"
absent "guard appends no projection marker" "→~" "$OUT"

# ---- missing resets_at: fall back to level colouring
sl "$(json_no_reset 60 20)"
contains "5h no resets_at: 60% level-yellow" "${ESC}[33m60%" "$OUT"
contains "wk no resets_at: 20% level-green" "${ESC}[32m20%" "$OUT"
absent "no resets_at appends no projection marker" "→~" "$OUT"

# ---- NO_COLOR: no escape codes at all
export NO_COLOR=1
sl "$(json 59 "$((NOW + 2730))" 36 "$((NOW + WK - 504000))")"
unset NO_COLOR
contains "NO_COLOR still prints the percentages" "59%" "$OUT"
contains "NO_COLOR still prints the reset time" "↻45m" "$OUT"
absent "NO_COLOR emits no escapes" "${ESC}[" "$OUT"

finish statusline
