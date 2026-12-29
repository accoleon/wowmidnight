#!/usr/bin/env bash
#
# selftest.sh - the status snapshot's command contract, offline (`--dry-run` runs nothing).
#
#   --dry-run          -> every labelled probe, including the slow `work.sh check`
#   --dry-run --quick  -> the same minus `upstream`
#   --probe NAME[,NAME]-> only the named probes; an unknown name is exit 2 and lists the valid ones
#                         (item 386)
#   --help             -> usage, exit 0
#   a bad option       -> exit 2
#
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOOL="$HERE/../status"
[ -f "$TOOL" ] || { echo "missing $TOOL" >&2; exit 2; }

# shellcheck source-path=SCRIPTDIR source=../../tests/harness.sh
source "$HERE/../../tests/harness.sh"

run "$TOOL" --dry-run
exit_is "dry run exits 0" 0 "$RC"
contains "dry run names compose ps" "docker compose ps" "$OUT"
contains "dry run names work.sh status" "framework/work.sh status" "$OUT"
contains "dry run names work.sh check" "framework/work.sh check" "$OUT"
contains "dry run names the live version probe" "worldserver --version" "$OUT"
contains "dry run names stack.sh list" "./stack.sh list" "$OUT"
contains "dry run names stack.sh live" "./stack.sh live" "$OUT"
contains "dry run names the compiler" "tools/build/compiler status" "$OUT"

run "$TOOL" --dry-run --quick
exit_is "quick dry run exits 0" 0 "$RC"
absent "quick drops the slow upstream check" "framework/work.sh check" "$OUT"
contains "quick keeps the live version probe" "worldserver --version" "$OUT"

# --probe NAME[,NAME] runs only the named probes (roadmap 386).
run "$TOOL" --dry-run --probe compose
exit_is "--probe compose exits 0" 0 "$RC"
contains "--probe compose lists compose" "docker compose ps" "$OUT"
absent "--probe compose drops the branch probe" "framework/work.sh status" "$OUT"
absent "--probe compose drops the version probe" "worldserver --version" "$OUT"

run "$TOOL" --dry-run --probe compose,live-version
exit_is "--probe with a comma list exits 0" 0 "$RC"
contains "--probe list keeps compose" "docker compose ps" "$OUT"
contains "--probe list keeps live-version" "worldserver --version" "$OUT"
absent "--probe list drops the rest" "framework/work.sh status" "$OUT"

# A probe named explicitly is selectable even though --quick would drop it.
run "$TOOL" --dry-run --probe upstream
exit_is "--probe can name the slow upstream check" 0 "$RC"
contains "--probe upstream keeps the upstream check" "framework/work.sh check" "$OUT"

run "$TOOL" --probe nope
exit_is "an unknown probe exits 2" 2 "$RC"
contains "an unknown probe lists the valid names" "valid: compose" "$OUT"
contains "an unknown probe names the offender" "unknown probe nope" "$OUT"
run "$TOOL" --probe
exit_is "--probe with no value exits 2" 2 "$RC"

run "$TOOL" --help
exit_is "--help exits 0" 0 "$RC"
contains "--help prints the usage" "one call, the repo's live status" "$OUT"
contains "--help documents --probe" "--probe NAME" "$OUT"

run "$TOOL" --nope
exit_is "a bad option exits 2" 2 "$RC"

finish
