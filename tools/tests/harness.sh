#!/usr/bin/env bash
#
# harness.sh — the ONE assertion vocabulary for this repository's shell selftests.
#
# Every `tools/*/tests/selftest.sh` used to carry its own copy of `FAILED=0` + `check` /
# `contains` / `absent` / `exit_is` / `run` (measured 2026-10-03: 117 duplicated lines across nine
# suites, in four slightly different shapes). They are one shape here; a suite sources this file
# and keeps only its own fixtures and its bespoke runners.
#
# It defines FUNCTIONS and the `FAILED` counter, and nothing else: it never calls `set`, never
# `cd`s and never exits, because the suites' flag choices differ (`set -euo pipefail` vs
# `set -uo pipefail`) and their own preludes run first. A suite that needs a different runner
# (sql-migration's tool-args `run`, build's `resolve`) redefines `run` AFTER the `source` — later
# definition wins — and documents why.
#
#   source "$HERE/../../tests/harness.sh"      # from tools/<tool>/tests/
#   ...
#   check "label" expected actual
#   run "$TOOL" show Key ; exit_is "show exits 0" 0 "$RC" ; contains "prints the block" "..." "$OUT"
#   ...
#   finish                                      # prints the verdict, exits $FAILED
#
# The counter is global, so `finish` (or `exit "$FAILED"`) reports the suite's whole run.

FAILED=0

check() { # name expected actual
    if [ "$2" = "$3" ]; then
        printf 'PASS  %s\n' "$1"
    else
        printf 'FAIL  %s\n      expected: %s\n      actual  : %s\n' "$1" "$2" "$3" >&2
        FAILED=1
    fi
}

contains() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'PASS  %s\n' "$1" ;;
        *) printf 'FAIL  %s\n      missing: %s\n      in     : %s\n' "$1" "$2" "$3" >&2; FAILED=1 ;;
    esac
}

absent() { # name needle haystack
    case "$3" in
        *"$2"*) printf 'FAIL  %s\n      unexpected: %s\n' "$1" "$2" >&2; FAILED=1 ;;
        *) printf 'PASS  %s\n' "$1" ;;
    esac
}

exit_is() { # name expected-exit actual-exit
    if [ "$2" = "$3" ]; then
        printf 'PASS  %s\n' "$1"
    else
        printf 'FAIL  %s\n      expected exit %s, got %s\n' "$1" "$2" "$3" >&2
        FAILED=1
    fi
}

run() { # args... -> $OUT (both streams), $RC
# shellcheck disable=SC2034  # OUT and RC are the result variables callers read
    OUT="$("$@" 2>&1)" && RC=0 || RC=$?
}

finish() { # [label] — print the verdict and exit with the assertion count
    if [ "$FAILED" = 0 ]; then echo "${1:-selftest} OK"; else echo "${1:-selftest} FAILED" >&2; fi
    exit "$FAILED"
}
