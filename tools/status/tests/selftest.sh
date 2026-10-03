#!/usr/bin/env bash
#
# selftest.sh - the status snapshot's command contract, offline (`--dry-run` runs nothing).
#
#   --dry-run          -> every labelled probe, including the slow `work.sh check`
#   --dry-run --quick  -> the same minus `bundle`
#   --help             -> usage, exit 0
#   a bad option       -> exit 2
#
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../status.sh"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

FAILED=0
contains() { case "$3" in *"$2"*) printf 'PASS  %s\n' "$1" ;;
    *) printf 'FAIL  %s\n      missing: %s\n      in     : %s\n' "$1" "$2" "$3" >&2; FAILED=1 ;; esac; }
absent() { case "$3" in *"$2"*) printf 'FAIL  %s\n      unexpected: %s\n' "$1" "$2" >&2; FAILED=1 ;;
    *) printf 'PASS  %s\n' "$1" ;; esac; }
exit_is() { if [ "$2" = "$3" ]; then printf 'PASS  %s\n' "$1"
    else printf 'FAIL  %s\n      expected exit %s, got %s\n' "$1" "$2" "$3" >&2; FAILED=1; fi; }
run() { OUT="$("$@" 2>&1)" && RC=0 || RC=$?; }

run "$TOOL" --dry-run
exit_is "dry run exits 0" 0 "$RC"
contains "dry run names compose ps" "docker compose ps" "$OUT"
contains "dry run names work.sh status" "framework/work.sh status" "$OUT"
contains "dry run names work.sh check" "framework/work.sh check" "$OUT"
contains "dry run names the live version probe" "worldserver --version" "$OUT"
contains "dry run names stack.sh list" "./stack.sh list" "$OUT"
contains "dry run names stack.sh live" "./stack.sh live" "$OUT"
contains "dry run names dev-loop --status" "./dev-loop.sh --status" "$OUT"

run "$TOOL" --dry-run --quick
exit_is "quick dry run exits 0" 0 "$RC"
absent "quick drops the slow bundle check" "framework/work.sh check" "$OUT"
contains "quick keeps the live version probe" "worldserver --version" "$OUT"

run "$TOOL" --help
exit_is "--help exits 0" 0 "$RC"
contains "--help prints the usage" "one call, the repo's live status" "$OUT"

run "$TOOL" --nope
exit_is "a bad option exits 2" 2 "$RC"

if [ "$FAILED" = "0" ]; then echo "selftest OK"; else echo "selftest FAILED" >&2; fi
exit "$FAILED"
