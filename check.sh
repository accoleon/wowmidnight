#!/usr/bin/env bash
#
# check.sh - run this repository's test suites (tools/tests/run-all.sh; --help lists the options).
exec "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/tools/tests/run-all.sh" "$@"
