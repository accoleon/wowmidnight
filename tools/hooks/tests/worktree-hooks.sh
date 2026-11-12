#!/usr/bin/env bash
# Selftest for tools/hooks/worktree-create.sh and worktree-remove.sh against a scratch repository that
# carries the real isolate CLI (the landing lock is marked held, so no runtime lock is touched).
set -u
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SRC=$(cd "$HERE/../../.." && pwd)
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
R="$T/repo"; mkdir -p "$R/tools/isolate" "$R/tools/hooks"
cp "$SRC/tools/isolate/isolate" "$SRC/tools/isolate/isolate.ts" "$R/tools/isolate/"
cp "$SRC/tools/hooks/worktree-create.sh" "$SRC/tools/hooks/worktree-remove.sh" "$R/tools/hooks/"
git -C "$R" init -q -b main && git -C "$R" -c user.email=t@t -c user.name=t add -A \
    && git -C "$R" -c user.email=t@t -c user.name=t commit -qm init
export WOW_LANDING_LOCK_HELD=1 CLAUDE_PROJECT_DIR="$R"
fail=0
ok() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "FAIL $1: got '$2' want '$3'"; fail=1; fi; }
create() { printf '{"name":"%s"}' "$1" | "$R/tools/hooks/worktree-create.sh" 2>"$T/err"; }
remove() { printf '{"worktree_path":"%s"}' "$1" | "$R/tools/hooks/worktree-remove.sh" 2>"$T/err"; }

out=$(create bold-oak-a3f2); rc=$?
ok "create exits 0" "$rc" 0
ok "create prints the path last" "$(printf '%s\n' "$out" | tail -1)" "$R/.claude/worktrees/bold-oak-a3f2"
ok "create branches tooling/<name>" "$(git -C "$R/.claude/worktrees/bold-oak-a3f2" branch --show-current)" "tooling/bold-oak-a3f2"
# from inside a worktree, the main checkout is still where the new one goes
out=$(CLAUDE_PROJECT_DIR="$R/.claude/worktrees/bold-oak-a3f2" create agent-x1); rc=$?
ok "create from a worktree exits 0" "$rc" 0
ok "create from a worktree lands under main" "$(printf '%s\n' "$out" | tail -1)" "$R/.claude/worktrees/agent-x1"
create "Bad Name" >/dev/null; rc=$?
ok "a name isolate refuses exits non-zero" "$([ "$rc" -ne 0 ] && echo nz)" nz

remove "$R/.claude/worktrees/agent-x1"; rc=$?
ok "remove of an integrated worktree exits 0" "$rc" 0
ok "remove deletes the branch" "$(git -C "$R" branch --list tooling/agent-x1)" ""

W="$R/.claude/worktrees/bold-oak-a3f2"
echo x > "$W/f"; git -C "$W" add f; git -C "$W" -c user.email=t@t -c user.name=t commit -qm work
echo y > "$W/dirty"
remove "$W"; rc=$?
ok "dirty worktree: remove refuses" "$([ "$rc" -ne 0 ] && echo nz)" nz
ok "dirty worktree stays" "$([ -d "$W" ] && echo yes)" yes
rm "$W/dirty"
remove "$W"; rc=$?
ok "unmerged commits: held, exit 0" "$rc" 0
ok "held branch keeps the commit" "$(git -C "$R" log -1 --format=%s hold/bold-oak-a3f2 2>/dev/null)" work
ok "held worktree is gone" "$([ -d "$W" ] && echo yes || echo no)" no

if [ "$fail" = 0 ]; then echo "worktree-hooks selftest: ALL OK"; else echo "worktree-hooks selftest: FAILED"; exit 1; fi
