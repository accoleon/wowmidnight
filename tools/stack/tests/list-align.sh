#!/usr/bin/env bash
#
# list-align.sh - `stack.sh list` keeps every column under its header (roadmap item 434): a held row,
# an un-held row and a row whose values overflow the old fixed widths (a long slice or branch name)
# must all start each field at the header's column.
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
mkprobe averyveryverylongslicename slice/an-extremely-long-branch-name-that-overflows-28

out="$("$TMP/repo/stack.sh" list 2>&1)"

# Column starts, read off the header; every row must have a field start (non-space after a space,
# or column 0) at each of them, and its field there must not be preceded by a non-space.
header="$(printf '%s\n' "$out" | grep -m1 '^SLICE ')" || fail "no header line"
starts=()
for (( i = 0; i < ${#header}; i++ )); do
    c="${header:i:1}"; p="${header:i-1:1}"
    { [ "$i" -eq 0 ] || [ "$p" = " " ]; } && [ "$c" != " " ] && starts+=("$i")
done
[ "${#starts[@]}" -eq 7 ] || fail "header has ${#starts[@]} columns, want 7"
hold_col="${starts[6]}"

rows=0
while IFS= read -r line; do
    rows=$(( rows + 1 ))
    for s in "${starts[@]}"; do
        c="${line:s:1}"; p="${line:s-1:1}"
        if [ "$s" -gt 0 ] && { [ "$p" != " " ] || [ "$c" = " " ] || [ -z "$c" ]; }; then
            fail "row '${line%% *}' has no field starting at header column $s"
        fi
    done
done < <(printf '%s\n' "$out" | grep -E '^(plain|heldone|averyveryverylongslicename) ')
[ "$rows" -eq 3 ] || fail "expected 3 stack rows, got $rows"
ok "all rows start each field at the header's column"

line="$(printf '%s\n' "$out" | grep '^heldone ')"
[ "${line:hold_col}" = "held" ] || fail "held row's HOLD field is '${line:hold_col}', want 'held'"
line="$(printf '%s\n' "$out" | grep '^plain ')"
[ "${line:hold_col}" = "-" ] || fail "un-held row's HOLD field is '${line:hold_col}', want '-'"
ok "HOLD column reads held / - under its header"

printf '%s\n' "$out" | grep -q 'held (awaiting review): heldone - item 434: a reason' \
    || fail "the hold reason is not reported below the table"
ok "the hold reason is reported below the table, not in it"

printf 'list-align: %d passed\n' "$pass"
