#!/usr/bin/env bash
#
# check.sh — run this repository's guard suite (one entry point; see tools/tests/run-all.sh).
#
#   ./check.sh            every guard/selftest
#   ./check.sh --fast     the ~1.8 s tier (no docker, no runtime trees) the pre-commit hook runs
#   ./check.sh --list     print the suites
#
# The suites are the executable half of docs/traps.md: each one asserts a guard that a trap paid for.
# A suite that cannot run (missing bun) fails, it never passes silently.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/tests/run-all.sh" "$@"
