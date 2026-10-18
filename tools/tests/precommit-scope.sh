#!/usr/bin/env bash
# precommit-scope.sh - the staged-path scoping of the pre-commit tier (item 536 F4): `check.sh --select`
# maps paths to suites via tools/tests/precommit-map.txt (unmapped -> whole tier), every suite the map names
# exists. Offline. (item 721: the roadmap master left git, so roadmap/ has no map row and the CLI commits nothing.)
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"
sel() { "$ROOT/check.sh" --select "$@"; }

contains "the roadmap CLI path -> roadmap check" "@roadmap-check" "$(sel tools/roadmap/roadmap)"
check "unmapped path -> full tier" "full fast tier" "$(sel README.md)"
check "mapped + unmapped -> full tier" "full fast tier" "$(sel tools/hooks/statusline.sh .githooks/pre-commit)"
check "run-all.sh itself is unmapped -> full tier" "full fast tier" "$(sel tools/tests/run-all.sh)"
contains "hooks path -> its suites" "tools/hooks/tests/statusline.sh" "$(sel tools/hooks/statusline.sh)"
contains "hooks path -> the cross-cutting shellcheck" "tools/tests/shellcheck.sh" "$(sel tools/hooks/statusline.sh)"
absent "hooks path does not run the usage suites" "tools/usage/tests" "$(sel tools/hooks/statusline.sh)"

# Every suite the map names must exist in a tier (a typo would error at commit time, never skip).
while IFS= read -r n; do
    if ! grep -qF "$n" "$HERE/run-all.sh" || [ ! -f "$ROOT/$n" ]; then
        printf 'FAIL  map names unknown suite %s\n' "$n" >&2; FAILED=1
    fi
done < <(grep -v '^#' "$HERE/precommit-map.txt" | grep -o '[A-Za-z0-9_./-]*\.\(sh\|ts\|mjs\)' | sort -u)
printf 'PASS  every mapped suite exists\n'

finish precommit-scope
