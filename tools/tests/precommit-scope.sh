#!/usr/bin/env bash
# precommit-scope.sh - the staged-path scoping of the pre-commit tier (item 536 F4): `check.sh --select`
# maps paths to suites via tools/tests/precommit-map.txt (unmapped -> whole tier), every suite the map names
# exists, and `roadmap add --commit` says so when the pre-commit hook refuses the commit. Offline.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source-path=SCRIPTDIR source=harness.sh
source "$HERE/harness.sh"
sel() { "$ROOT/check.sh" --select "$@"; }

check "roadmap-only -> roadmap check only" "select: 1
  @roadmap-check" "$(sel roadmap/items.sqlite)"
check "roadmap + history-doc -> roadmap check only" "select: 1
  @roadmap-check" "$(sel roadmap/items.sqlite docs/history/x.md)"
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

# --staged end to end in a scratch repo copy is covered by the real hook; here: the roadmap CLI refusal.
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
R="$TMP/repo"; mkdir -p "$R/.githooks"
git -C "$R" init -q . && git -C "$R" config user.email t@t && git -C "$R" config user.name t
git -C "$R" config core.hooksPath .githooks
printf '#!/bin/sh\necho "hook says: suite X failed"\nexit 1\n' >"$R/.githooks/pre-commit"; chmod +x "$R/.githooks/pre-commit"
printf 'x' >"$R/seed"; git -C "$R" add seed; git -C "$R" commit -q --no-verify -m seed
"$ROOT/tools/roadmap/roadmap" --root "$R" import - >/dev/null <<'EOF'
{"num": 10, "qualifier": "", "aliases": "", "lifecycle": "open", "priority": 2, "depends_on": [], "note": "", "what": "first", "delivered": "", "artifact": "", "pointer": "—", "date": null}
EOF
run "$ROOT/tools/roadmap/roadmap" --root "$R" add --num 11 --what "w" --commit
if [ "$RC" != 0 ]; then printf 'PASS  refused commit exits non-zero\n'; else printf 'FAIL  refused commit exited 0\n' >&2; FAILED=1; fi
contains "refusal is named" "COMMIT REFUSED" "$OUT"
contains "refusal carries the hook output" "hook says: suite X failed" "$OUT"
absent "no success-looking line" "committed:" "$OUT"
finish precommit-scope
