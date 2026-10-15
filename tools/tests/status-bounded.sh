#!/usr/bin/env bash
#
# status-bounded.sh - the bounded output contract on the status snapshot's probes (roadmap item
# 384). Offline: the hidden STATUS_ONLY_EXTRA hook runs one long probe so the render is exercised
# with no docker, no runtime trees and no network.
#
# Pins: the verdict line is FIRST (`ok|fail status exit=N`), a probe's cut keeps the elision
# marker and names a readable full-output file, and the honest `probes: …` summary stays.
#
# Usage: tools/tests/status-bounded.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
TOOL="$ROOT/tools/status/status"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Keep the full-output files in the fixture, not the developer's scratchpad.
export CLAUDE_SCRATCHPAD="$TMP/scratch"

# --- a long successful probe: verdict first, elision, readable full file ------------------------
OUT="$(STATUS_ONLY_EXTRA=1 STATUS_EXTRA_PROBE='seq 1 300' "$TOOL" 2>&1)"; RC=$?
exit_is "status exits 0 (a snapshot is an answer)" 0 "$RC"
first="$(printf '%s\n' "$OUT" | head -1)"
check "the verdict line is first" "ok status exit=0" "$first"
contains "the probe keeps its label header" "=== extra ===" "$OUT"
contains "the probe's own verdict names it" "ok status-extra exit=0" "$OUT"
contains "the cut keeps the tail" "300" "$OUT"
contains "the cut marks the elision" "lines elided" "$OUT"
absent "the old no-recovery marker is gone" "more lines)" "$OUT"
contains "the summary line is kept" "probes: 1 ok, 0 failed, 0 timed out" "$OUT"

path="$(printf '%s\n' "$OUT" | sed -n 's/^full output: \([^ ]*\) .*/\1/p' | head -1)"
if [ -n "$path" ] && [ -r "$path" ]; then
    check "the named full-output file exists" 0 0
else
    check "the named full-output file exists" 0 1
fi
check "the named file is the complete probe output" "300" "$(wc -l < "$path" 2>/dev/null | tr -d ' ')"
contains "the named file keeps the first line" "1" "$(head -1 "$path" 2>/dev/null)"

# --- a failing probe: the verdict is fail, exit 1 ----------------------------------------------
OUT="$(STATUS_ONLY_EXTRA=1 STATUS_EXTRA_PROBE='exit 3' "$TOOL" 2>&1)"; RC=$?
exit_is "a failing probe still exits 0" 0 "$RC"
first="$(printf '%s\n' "$OUT" | head -1)"
check "a failing probe flips the verdict" "fail status exit=1" "$first"
contains "the failing probe's verdict names it" "fail status-extra exit=3" "$OUT"
contains "item 536 F3: the failure names its first error line" "[exit 3] boom: it broke" "$(STATUS_ONLY_EXTRA=1 STATUS_EXTRA_PROBE='echo boom: it broke >&2; exit 3' "$TOOL" 2>&1)"
contains "the failing probe is counted" "probes: 0 ok, 1 failed, 0 timed out" "$OUT"

# --- a timed-out probe: the verdict is fail -----------------------------------------------------
OUT="$(STATUS_TIMEOUT=1 STATUS_ONLY_EXTRA=1 STATUS_EXTRA_PROBE='sleep 5' "$TOOL" 2>&1)"; RC=$?
exit_is "a timed-out probe still exits 0" 0 "$RC"
first="$(printf '%s\n' "$OUT" | head -1)"
check "a timed-out probe flips the verdict" "fail status exit=1" "$first"
contains "the timeout stays reported" "[timed out after 1s]" "$OUT"
contains "the timeout is counted" "probes: 0 ok, 0 failed, 1 timed out" "$OUT"

finish status-bounded
