#!/usr/bin/env bash
# precommit-scope.sh - which suites `check.sh --staged` runs for a path, and that the map names only suites that exist.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"
sel() { "$ROOT/check.sh" --select "$@"; }

check "a tool's own suite" "tools/progress/tests/selftest.sh" "$(sel tools/progress/progress | grep -v no-home-paths)"
absent "framework/ does not take tools/framework/ in" "tools/framework/" "$(sel framework/work)"
contains "a shell file is shellchecked" "tools/tests/shellcheck.sh" "$(sel tools/stack/lib.sh)"
contains "a map rule adds to the directory's suites" "@roadmap-check" "$(sel tools/roadmap/roadmap)"
check "data runs the path check alone" "tools/tests/no-home-paths.sh" "$(sel docs/evidence/x/a.json)"
check "a shared library runs everything" full "$(sel docs/a.md tools/lib/bounded-out.sh)"
check "a check of the clone runs on its fixtures" "python3 tools/tests/bot-state-teardown.py --fixtures" "$(sel tools/tests/bot-state-teardown.py | head -1)"

known="$("$ROOT/check.sh" --list | sed 's/^ *//')"
while IFS= read -r s; do
    grep -qxF -- "${s% --fixtures}" <<<"$known" || check "the map names a suite that exists" "$s" "none"
done < <(sed 's/#.*//' "$HERE/precommit-map.txt" | grep '|' | cut -d'|' -f2 | tr ';' '\n' | sed 's/^ *//; s/ *$//' | grep -v '^@')
finish precommit-scope
