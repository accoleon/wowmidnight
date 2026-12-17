#!/usr/bin/env bash
#
# no-home-paths.sh - no tracked file names a literal /home/<user> path, so a clone under any account
# works. Derive the path instead: the repo root, $RUNTIME_ROOT, $HOME, systemd %h.
#
# Exempt: docs/evidence/** (historical records), local_sql_fixes/** (live surface: a changed file
# re-applies), .claude/settings.json (permission rules take absolute paths), and the generic names a
# container or a test fixture uses (circleci, trinity, u, x, a.b, user). A guard self-check runs the
# same scan on a scratch repository holding one offending file.
set -uo pipefail
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)" || exit 1

ALLOWED='circleci|trinity|u|x|a\.b|user'
# `<` is not a name character, so the placeholder `/home/<user>` is not a match.

# scan <repo-dir> - print offending lines of the tracked files; the allowlist is applied per match.
scan() {
    git -C "$1" grep -nIoE '/home/[A-Za-z_][A-Za-z0-9_.-]*' -- . \
        ':!docs/evidence' ':!local_sql_fixes' ':!.claude/settings.json' \
        | grep -vE ":/home/(${ALLOWED})\$" || true
}

fail=0
out="$(scan .)"
if [ -n "$out" ]; then
    echo "FAIL  literal /home/<user> paths in tracked files (derive them: repo root, \$RUNTIME_ROOT, \$HOME, %h):"
    printf '%s\n' "$out" | head -40
    fail=1
else
    echo "ok    no literal /home/<user> path in tracked files"
fi

# Self-check: the scan must see an offender and ignore the exempt ones.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
fake_user=alice
offender="/home/$fake_user"   # built at run time so this file holds no literal home path
(
    unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE
    cd "$tmp" && git init -q . \
        && mkdir -p docs/evidence local_sql_fixes \
        && echo "x=$offender/wow" >bad.txt \
        && echo "x=$offender/wow" >docs/evidence/old.md \
        && echo "x=$offender/wow" >local_sql_fixes/a.sql \
        && echo 'x=/home/circleci/project /home/<user>/y' >ok.txt \
        && git add -A >/dev/null
)
got="$(scan "$tmp")"
if [ "$got" = "bad.txt:1:$offender" ]; then
    echo "ok    the scan flags a home path and ignores the exempt files"
else
    printf 'FAIL  scan self-check, got: %s\n' "$got"; fail=1
fi
exit "$fail"
