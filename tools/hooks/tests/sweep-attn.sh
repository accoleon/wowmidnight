#!/usr/bin/env bash
# sweep-attn.sh - the status line's sweep flag names each cause with its action and drops a held
# stack once its .hold is gone (item 523). A temp state dir + fake stacks dir; no docker, no git.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../sweep-attn.sh"
# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
export WOW_STATE_DIR="$TMP/state" WOW_STACKS_DIR="$TMP/stacks"
mkdir -p "$WOW_STATE_DIR" "$WOW_STACKS_DIR/alpha" "$WOW_STACKS_DIR/beta"
REPORT="$WOW_STATE_DIR/session-report"
attn() { OUT="$("$TOOL" 2>&1)"; RC=$?; }
held_report() {
    printf '%s\n' "stack-held: awaiting review (./stack.sh release <name> drops a hold):" \
        "keeping 'alpha' held (awaiting review, 7h old): item 1: x - ./stack.sh release alpha, or ./stack.sh rm alpha to reap" \
        "keeping 'beta' held (awaiting review, 3h old): item 2: y - ./stack.sh release beta, or ./stack.sh rm beta to reap" >"$REPORT"
}

# ---- empty / missing report: nothing
attn
exit_is "no report exits 0" 0 "$RC"
check "no report prints nothing" "" "$OUT"
: >"$REPORT"; attn
check "empty report prints nothing" "" "$OUT"

# ---- one held stack: named with its action
touch "$WOW_STACKS_DIR/alpha/.hold"
held_report; attn
check "one held stack" " | ⚠ held: alpha → review, ./stack.sh rm alpha" "$OUT"
absent "beta (no .hold) is not shown" "beta" "$OUT"
absent "the report drops the released beta" "'beta'" "$(cat "$REPORT")"
contains "the report keeps alpha" "'alpha'" "$(cat "$REPORT")"

# ---- two held stacks
held_report; touch "$WOW_STACKS_DIR/beta/.hold"; attn
check "two held stacks" " | ⚠ held: alpha beta → review, ./stack.sh rm <name>" "$OUT"

# ---- every hold gone (reaped): flag clears, report empties
held_report; rm -rf "$WOW_STACKS_DIR/alpha" "$WOW_STACKS_DIR/beta"; attn
check "reaped stacks clear the flag" "" "$OUT"
check "reaped stacks empty the report" "" "$(cat "$REPORT")"

# ---- hygiene: the counts and the command
printf '%s\n' "slice-hygiene: slices   : 13 (2 ready, 1 stale, 0 in flight, 8 integrated, 2 held)" \
    "1 stale branch(es) carry nothing un-landed - \`prune\` clears those" \
    "(framework/work.sh hygiene is the whole line)" >"$REPORT"
attn
check "hygiene counts" " | ⚠ hygiene: 2 ready, 1 stale → framework/work.sh hygiene" "$OUT"
printf '%s\n' "slice-hygiene: slices : unknown (scan failed)" >"$REPORT"; attn
check "hygiene scan failure" " | ⚠ hygiene: scan output changed or failed → framework/work.sh hygiene" "$OUT"

# ---- an unknown line is shown, never hidden
printf '%s\n' "something-new: a cause this parser does not know" >"$REPORT"; attn
contains "unknown line points at the report" "⚠ sweep → cat " "$OUT"

finish "sweep-attn"
