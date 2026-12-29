#!/usr/bin/env bash
#
# list-align.sh - `stack.sh list` marks a held stack in its last column and prints the hold's reason below the table.
#
# Same harness as rm-guard.sh: a fake `docker` (exit 0, no output), a scratch stack root with the
# working-tree stack.sh copied in and the real `tools/` symlinked, real git repos for the branch column.
#
# Usage: tools/stack/tests/list-align.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/docker"
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/trinitycore"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; printf '%s\n' "$out"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

mkprobe() { # mkprobe <name> <branch> [hold reason]
    local d="$TMP/repo/stacks/active/$1"
    mkdir -p "$d/tree"
    git -C "$d/tree" init -q -b "$2"
    git -C "$d/tree" -c user.email=t@t -c user.name=t commit -q --allow-empty -m init
    printf 'X=1\n' > "$d/.env"
    printf 'created at 2020-01-01T00:00:00+00:00.\n' > "$d/README.md"
    [ $# -lt 3 ] || printf '%s\n%s\n' "2020-01-01T00:00:00+00:00" "$3" > "$d/.hold"
}
mkprobe plain     slice/plain
mkprobe heldone   slice/heldone "item 434: a reason with   several   spaces in it"

out="$("$TMP/repo/stack.sh" list 2>&1)"

line="$(printf '%s\n' "$out" | grep '^heldone ')"
[ "${line##* }" = "held" ] || fail "held row's HOLD field is '${line##* }', want 'held'"
line="$(printf '%s\n' "$out" | grep '^plain ')"
[ "${line##* }" = "-" ] || fail "un-held row's HOLD field is '${line##* }', want '-'"
ok "HOLD column reads held / - in the last column"

printf '%s\n' "$out" | grep -q 'held (awaiting review): heldone - item 434: a reason' \
    || fail "the hold reason is not reported below the table"
ok "the hold reason is reported below the table, not in it"

printf 'list-align: %d passed\n' "$pass"
