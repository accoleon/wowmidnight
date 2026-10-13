#!/usr/bin/env bash
# shellcheck disable=SC2015  # `test && pass || fail`: the pass/fail reporters always return 0
#
# bounded-out.sh - selftest for tools/lib/bounded-out.sh, the bounded model-facing output contract
# (roadmap item 384). Offline: no docker, no network, no model.
#
# Vectors (mirrored by tools/tests/bounded-out.test.ts for the TS twin):
#   short output unchanged, long success, long failure with the error in the middle, --full, the
#   wrapped exit code preserved, stderr merged, the full-output path only when truncated, and that
#   path readable with the complete text.
#
# Usage: tools/tests/bounded-out.sh
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB="$HERE/../lib/bounded-out.sh"
[ -f "$LIB" ] || { echo "missing $LIB" >&2; exit 2; }
# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"
# shellcheck source=/dev/null
source "$LIB"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# Keep the full-output files in the fixture, not the developer's scratchpad.
export CLAUDE_SCRATCHPAD="$TMP/scratch"

run_bounded() { # args... -> $OUT (both streams), $RC (the wrapped command's exit code)
    OUT="$(bounded_run "$@" 2>&1)"; RC=$?
}
path_of() { printf '%s\n' "$1" | sed -n 's/^full output: \([^ ]*\) .*/\1/p'; }

# --- fixtures ---------------------------------------------------------------
{ for i in $(seq 1 100); do printf 'line %s\n' "$i"; done; } > "$TMP/long.txt"
{ for i in $(seq 1 20); do printf 'pre %s\n' "$i"; done
  printf 'ERROR: boom happened here\n'
  for i in $(seq 1 60); do printf 'post %s\n' "$i"; done; } > "$TMP/fail.txt"

# --- 1. short output unchanged ---------------------------------------------
run_bounded short-ok -- printf 'alpha\nbeta\n'
exit_is "short: exit code preserved" 0 "$RC"
contains "short: verdict" "ok short-ok exit=0" "$OUT"
contains "short: first line" "alpha" "$OUT"
contains "short: last line" "beta" "$OUT"
absent "short: no elision marker" "lines elided" "$OUT"
absent "short: no full-output path" "full output:" "$OUT"

# --- 2. long success: elision + readable full file --------------------------
run_bounded long-success -- cat "$TMP/long.txt"
exit_is "long success: exit code preserved" 0 "$RC"
contains "long success: verdict" "ok long-success exit=0" "$OUT"
contains "long success: elision marker" "lines elided" "$OUT"
contains "long success: tail kept" "line 100" "$OUT"
absent "long success: head cut" $'\nline 1\n' "$OUT"
contains "long success: full-output path" "full output:" "$OUT"
ok_path="$(path_of "$OUT")"
[ -n "$ok_path" ] && [ -r "$ok_path" ] && check "long success: full file readable" 0 0 || check "long success: full file readable" 0 1
check "long success: full file complete" "100" "$(wc -l < "$ok_path" 2>/dev/null | tr -d ' ')"
contains "long success: full file has first line" "line 1" "$(cat "$ok_path" 2>/dev/null)"

# --- 3. long failure, error in the middle -----------------------------------
# shellcheck disable=SC2016  # $1 is the inner sh -c's argument
run_bounded long-failure -- sh -c 'cat "$1"; exit 7' _ "$TMP/fail.txt"
exit_is "long failure: wrapped exit code" 7 "$RC"
contains "long failure: verdict" "fail long-failure exit=7" "$OUT"
contains "long failure: first error kept" "ERROR: boom happened here" "$OUT"
contains "long failure: tail kept" "post 60" "$OUT"
absent "long failure: the first line is cut" $'\npre 1\n' "$OUT"
contains "long failure: elision marker" "lines elided" "$OUT"
contains "long failure: full-output path" "full output:" "$OUT"
fail_path="$(path_of "$OUT")"
[ -n "$fail_path" ] && [ -r "$fail_path" ] && check "long failure: full file readable" 0 0 || check "long failure: full file readable" 0 1
contains "long failure: full file keeps the error" "ERROR: boom happened here" "$(cat "$fail_path" 2>/dev/null)"
check "long failure: full file complete" "81" "$(wc -l < "$fail_path" 2>/dev/null | tr -d ' ')"

# --- 4. --full disables bounding -------------------------------------------
run_bounded full-run --full -- cat "$TMP/long.txt"
exit_is "--full: exit code preserved" 0 "$RC"
contains "--full: verdict" "ok full-run exit=0" "$OUT"
contains "--full: first line present" "line 1" "$OUT"
contains "--full: last line present" "line 100" "$OUT"
absent "--full: no elision marker" "lines elided" "$OUT"
absent "--full: no full-output path" "full output:" "$OUT"

# --- 5. --limit overrides the line bound ------------------------------------
run_bounded limited --limit 6 -- cat "$TMP/long.txt"
contains "limit: elision marker" "lines elided" "$OUT"
lines_shown="$(printf '%s\n' "$OUT" | grep -vc 'elided\|full output:')"
check "limit: at most 6 evidence/verdict lines" 1 "$([ "$lines_shown" -le 7 ] && echo 1 || echo 0)"

# --- 6. stderr merged into the bounded view ---------------------------------
run_bounded merged -- sh -c 'echo to-stdout; echo to-stderr >&2; exit 0'
contains "merged: stdout present" "to-stdout" "$OUT"
contains "merged: stderr present" "to-stderr" "$OUT"

# --- 7. no directory is writable -> no path, still bounded ------------------
: > "$TMP/blocked"   # a file, so mkdir -p of a child under it fails both candidates
# shellcheck disable=SC2016  # $1 is the inner sh -c's argument
OUT="$(CLAUDE_SCRATCHPAD="$TMP/blocked" XDG_RUNTIME_DIR="$TMP/blocked" bounded_run no-dir -- sh -c 'cat "$1"; exit 1' _ "$TMP/fail.txt" 2>&1)"; RC=$?
contains "no-dir: still bounded" "lines elided" "$OUT"
absent "no-dir: no unwritable path" "full output:" "$OUT"

finish "bounded-out"
