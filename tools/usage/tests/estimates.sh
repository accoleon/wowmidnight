#!/usr/bin/env bash
# estimates.sh - tools/usage/usage named estimates derived from item_runs (item 494): a tiny fixture
# master in a mktemp dir, a synthetic status line, no model calls. Covers p75, the exclusion of
# window-reset/NULL/time-unknown rows, run+orchestration summing per item, n<3 fallback, missing-db
# fallback.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../usage"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export WOW_STATE_DIR="$TMP/state"
mkdir -p "$WOW_STATE_DIR"
IN="$WOW_STATE_DIR/statusline-input.json"
NOW="$(date +%s)"

# fixture master: roadmap/items.sqlite with item_runs only (the estimate query's one table)
RM="$TMP/master"
mkdir -p "$RM/roadmap"
python3 - "$RM/roadmap/items.sqlite" <<'PY'
import sqlite3, sys
con = sqlite3.connect(sys.argv[1])
con.execute("""CREATE TABLE item_runs (
    id INTEGER PRIMARY KEY, num INTEGER, phase TEXT, route TEXT, agent TEXT,
    pro_5h_pct REAL, note TEXT, model TEXT, started_at TEXT, ended_at TEXT,
    duration_s INTEGER, tool_calls INTEGER, tokens INTEGER, usd_api REAL,
    pro_wk_pct REAL, source TEXT)""")
rows = [
    # slice: totals 3, 4, 8, 6 (p75 lower = 6, median 5, max 8, n 4)
    (1, "run", "sonnet", "wow_slice", 2.0, ""),
    (1, "orchestration", "main", "main", 1.0, ""),
    (2, "run", "sonnet", "wow_slice", 4.0, ""),
    (2, "run", "sonnet", "wow_slice", None, ""),              # NULL pct: excluded
    (2, "orchestration", "main", "main", 0.0, ""),
    (3, "run", "opus", "wow_slice", 6.0, ""),
    (3, "run", "sonnet", "wow_slice", 100.0, "time unknown"),  # excluded
    (3, "orchestration", "main", "main", 2.0, ""),
    (4, "run", "sonnet", "wow_slice", 20.0, "5h/wk window reset"),  # excluded
    (4, "run", "sonnet", "wow_slice", 5.0, ""),
    (4, "orchestration", "main", "main", 1.0, ""),
    (4, "run", "deepseek", "wow_slice", 50.0, ""),            # non-Claude route: not a slice run row
    # tooling: n 2 < 3 -> fallback to the constant
    (10, "run", "sonnet", "wow_tooling", 30.0, ""),
    (11, "run", "sonnet", "wow_tooling", 40.0, ""),
    # followup: main-only items, totals 2, 4, 6 (p75 lower = 4)
    (20, "run", "main", "main", 2.0, ""),
    (21, "run", "main", "main", 4.0, ""),
    (22, "run", "main", "main", 6.0, ""),
]
con.executemany(
    "INSERT INTO item_runs (num, phase, route, agent, pro_5h_pct, note) VALUES (?,?,?,?,?,?)", rows)
con.commit()
PY

export WOW_ROADMAP_ROOT="$RM"
jget() { python3 -c 'import json,sys; d=json.load(sys.stdin)
for k in sys.argv[1].split("."): d=d[k]
print(d)' "$1"; }

# ---- estimates --json: the per-item totals and their statistic
run "$TOOL" estimates --json
check "p75 of the slice totals" "6.0" "$(printf '%s' "$OUT" | jget slice.p75)"
check "slice median" "5.0" "$(printf '%s' "$OUT" | jget slice.median)"
check "slice max" "8.0" "$(printf '%s' "$OUT" | jget slice.max)"
check "slice n" "4" "$(printf '%s' "$OUT" | jget slice.n)"
check "slice source is data" "data" "$(printf '%s' "$OUT" | jget slice.source)"
check "n<3 tooling falls back" "fallback" "$(printf '%s' "$OUT" | jget tooling.source)"
check "n<3 tooling uses the constant" "5.0" "$(printf '%s' "$OUT" | jget tooling.value)"
check "n<3 tooling still shows n" "2" "$(printf '%s' "$OUT" | jget tooling.n)"
check "followup p75" "4.0" "$(printf '%s' "$OUT" | jget followup.p75)"
check "followup source is data" "data" "$(printf '%s' "$OUT" | jget followup.source)"

# ---- estimates text table names each name and its source
run "$TOOL" estimates; exit_is "estimates exits 0" 0 "$RC"
contains "table header" "source" "$OUT"
contains "table lists slice" "slice" "$OUT"
contains "table marks the fallback" "fallback" "$OUT"

# ---- route <name> shows the value and its basis
put_input() {
    printf '{"rate_limits":{"five_hour":{"used_percentage":%s,"resets_at":%s},"seven_day":{"used_percentage":%s,"resets_at":%s}}}' \
        "$1" "$((NOW + 9000))" "$2" "$((NOW + 86400 * 3))" >"$IN"
}
put_input 10 50
run "$TOOL" route slice; exit_is "route slice exits 0" 0 "$RC"
contains "route slice prints the derived estimate" "est slice 6% (p75 of n=4 items, sonnet/opus wow_slice, run+orchestration)" "$OUT"
run "$TOOL" route tooling
contains "route tooling prints the fallback" "est tooling 5% (fallback constant 5%, n=2 <3)" "$OUT"

# ---- missing master: fall back to the constants, never fail
export WOW_ROADMAP_ROOT="$TMP/no-master"
run "$TOOL" estimates --json; exit_is "missing master still exits 0" 0 "$RC"
check "missing master: slice fallback value" "5.0" "$(printf '%s' "$OUT" | jget slice.value)"
check "missing master: slice source" "fallback" "$(printf '%s' "$OUT" | jget slice.source)"
check "missing master: n is 0" "0" "$(printf '%s' "$OUT" | jget slice.n)"
run "$TOOL" route slice
contains "route slice falls back" "est slice 5% (fallback constant 5%, master unreadable)" "$OUT"

finish usage-estimates
