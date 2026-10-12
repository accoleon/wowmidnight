#!/usr/bin/env bash
#
# check.sh — run this repository's guard suite (one entry point; see tools/tests/run-all.sh).
#
#   ./check.sh            every guard/selftest
#   ./check.sh --fast     the docker-free tier (~6.5 s parallel, 2026-10-11) the pre-commit hook runs
#   ./check.sh -j N       suites at once (default min(nproc/2, 8)); --serial = -j 1
#   ./check.sh --list     print the suites
#
# The suites are the executable half of docs/traps.md: each one asserts a guard that a trap paid for.
# A suite that cannot run (missing bun) fails, it never passes silently.
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/tests/run-all.sh" "$@"
