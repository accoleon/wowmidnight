#!/usr/bin/env bash
#
# worktree-remove.sh - WorktreeRemove hook: reap an isolate worktree without losing work. `isolate remove`
# when its branch is in main; `isolate hold` (commits kept as hold/<name>) when it has commits main lacks.
# Uncommitted files refuse both, and the worktree stays. Reads `worktree_path` from the hook JSON on stdin.
set -u
in=$(cat)
path=$(printf '%s' "$in" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("worktree_path") or "")' 2>/dev/null)
if [ -z "$path" ]; then
    echo "worktree-remove: no worktree_path in the hook input" >&2
    exit 1
fi
name=$(basename "$path")
common=$(git -C "$path" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) \
    || common=$(git -C "${CLAUDE_PROJECT_DIR:-$PWD}" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || {
    echo "worktree-remove: cannot find the repository of $path" >&2
    exit 1
}
main=$(dirname "$common")
iso="$main/tools/isolate/isolate"
cd "$main" || exit 1
out=$("$iso" remove "$name" 2>&1) && { printf '%s\n' "$out" >&2; exit 0; }
if printf '%s' "$out" | grep -q "not integrated into"; then
    "$iso" hold "$name" >&2 && exit 0
fi
printf '%s\n' "$out" >&2
exit 1
