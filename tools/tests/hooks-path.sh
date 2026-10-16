#!/usr/bin/env bash
#
# hooks-path.sh — core.hooksPath is the relative `.githooks` (item 536 F8).
#
# A relative hooksPath resolves against each worktree's own top level, so a worktree runs the hook it
# was branched with against the check.sh it was branched with. An absolute path (the main checkout's
# .githooks) made a worktree branched before item 536 F4 run the NEW hook (`check.sh --staged`) against
# its OLD check.sh: "no --staged option", and the agent committed --no-verify. The fix line is
# tools/tests/install-git-hooks.sh, which sets the relative value.
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || exit 1

hp="$(git config --get core.hooksPath || true)"
if [ "$hp" = ".githooks" ]; then
    printf 'ok    core.hooksPath = .githooks (per-worktree)\n'
else
    printf 'FAIL  core.hooksPath = %s, want .githooks (run tools/tests/install-git-hooks.sh)\n' "${hp:-<unset>}"
    exit 1
fi
