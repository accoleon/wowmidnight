#!/usr/bin/env bash
#
# worktree-create.sh - WorktreeCreate hook: every worktree Claude Code makes (claude --worktree,
# EnterWorktree, a background session, an Agent call with isolation "worktree") is an isolate worktree:
# `.claude/worktrees/<name>` on branch `tooling/<name>` from local main, with the post-checkout reference
# trees, so `framework land <name> --item N` lands it. Reads `name` from the hook JSON on stdin; prints
# isolate's own output on stderr and the worktree's absolute path as the last stdout line; exits non-zero
# when isolate refuses (Claude Code then makes no worktree).
set -u
in=$(cat)
name=$(printf '%s' "$in" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("name") or "")' 2>/dev/null)
if [ -z "$name" ]; then
    echo "worktree-create: no name in the hook input" >&2
    exit 1
fi
here=${CLAUDE_PROJECT_DIR:-$PWD}
common=$(git -C "$here" rev-parse --path-format=absolute --git-common-dir 2>/dev/null) || {
    echo "worktree-create: $here is not in a git repository" >&2
    exit 1
}
main=$(dirname "$common")
(cd "$main" && "$main/tools/isolate/isolate" create "$name" --ref main) >&2 || exit 1
printf '%s\n' "$main/.claude/worktrees/$name"
