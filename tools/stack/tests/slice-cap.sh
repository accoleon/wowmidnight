#!/usr/bin/env bash
#
# slice-cap.sh - the slice concurrency cap: `stack.sh new` and `up` refuse a slice past STACK_SLICE_CAP
# (default 3) un-held slices that are up or being started, naming them with their items; a held or
# stopped stack does not count; `running` and `list` report "N running / M held".
#
# Same harness as rm-guard.sh: a scratch stack root with the working-tree stack.sh copied in and the
# real `tools/` symlinked. The fake `docker` answers `ps` from $TMP/ps (the running container names)
# and every other call with exit 0.
#
# Usage: tools/stack/tests/slice-cap.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"

TMP="$(mktemp -d)"
bg=""
trap '[ -z "$bg" ] || kill "$bg" 2>/dev/null; rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<FAKE
#!/usr/bin/env bash
[ "\${1:-}" = ps ] && { cat "$TMP/ps" 2>/dev/null; exit 0; }
exit 0
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/trinitycore"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"
ACTIVE="$TMP/repo/stacks/active"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; printf '%s\n' "${out:-}"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

mkprobe() { # mkprobe <name> <up|down> [held]
    local d="$ACTIVE/$1"
    mkdir -p "$d/tree"
    printf 'X=1\n' > "$d/.env"
    printf 'created at 2020-01-01T00:00:00+00:00.\n' > "$d/README.md"
    [ "$2" = up ] && printf 'wow-%s-db\nwow-%s-worldserver\nwow-%s-builder\n' "$1" "$1" "$1" >> "$TMP/ps"
    [ "${3:-}" = held ] && printf '%s\n%s\n' "2020-01-01T00:00:00+00:00" "item 700: hand-back" > "$d/.hold"
    return 0
}
: > "$TMP/ps"
mkprobe slice-i801 up
mkprobe slice-i802 up
mkprobe alpha up;  printf '803\n' > "$ACTIVE/alpha/.item"
mkprobe heldup up held
mkprobe stopped down
printf 'wow-orphan-builder\n' >> "$TMP/ps"   # a builder alone is not a running slice

out="$("$TMP/repo/stack.sh" running)"
printf '%s\n' "$out" | head -1 | grep -qx '3 running / 1 held (cap 3)' || fail "running header"
printf '%s\n' "$out" | grep -q 'alpha (item 803)' || fail "the .item file names alpha's item"
printf '%s\n' "$out" | grep -q 'slice-i801 (item 801)' || fail "the name's i<N> names slice-i801's item"
printf '%s\n' "$out" | grep -qE 'heldup|stopped' && fail "a held or stopped stack was counted"
ok "running counts the un-held up slices only, with their items"

out="$("$TMP/repo/stack.sh" running --json)"
[ "$out" = '{"cap":3,"held":1,"running":[{"name":"alpha","item":"803"},{"name":"slice-i801","item":"801"},{"name":"slice-i802","item":"802"}]}' ] \
    || fail "running --json shape"
ok "running --json is the hook's shape"

set +e; out="$("$TMP/repo/stack.sh" new fourth --no-sweep 2>&1)"; rc=$?; set -e
[ "$rc" != 0 ] || fail "a 4th new exited 0"
printf '%s\n' "$out" | grep -q "slice cap: 3 of 3 slices are running, so 'fourth' is refused" || fail "the refusal says why"
printf '%s\n' "$out" | grep -q 'slice-i802 (item 802)' || fail "the refusal names the running slices"
if [ -e "$ACTIVE/fourth" ] || [ -e "$ACTIVE/.starting-fourth" ]; then fail "the refused new left something behind"; fi
ok "a 4th new is refused, naming the running slices, and creates nothing"

set +e; out="$("$TMP/repo/stack.sh" up stopped 2>&1)"; rc=$?; set -e
if [ "$rc" = 0 ] || ! printf '%s\n' "$out" | grep -q "slice cap: 3 of 3"; then fail "up of a stopped stack at the cap was not refused"; fi
ok "up of a 4th (stopped) stack is refused"

sed -i '/^wow-alpha-/d' "$TMP/ps"   # alpha stops: room for one
set +e; out="$(STACK_SLICE_CAP=3 "$TMP/repo/stack.sh" new fourth --no-sweep 2>&1)"; rc=$?; set -e
printf '%s\n' "$out" | grep -q 'slice cap' && fail "new below the cap was refused"
printf '%s\n' "$out" | grep -q 'no DB template' || fail "new below the cap did not go on past the gate"
ok "below the cap, new passes the gate (and stops later, at the missing DB template)"

# A launch in flight counts: a live `new` holds .starting-<name> with its pid until its containers are up.
bash -c 'sleep 30; :' stack.sh & bg=$!
printf '%s\n' "$bg" > "$ACTIVE/.starting-inflight"
set +e; out="$("$TMP/repo/stack.sh" new fifth --no-sweep 2>&1)"; rc=$?; set -e
printf '%s\n' "$out" | grep -q 'inflight (item ?)' || fail "a launch in flight was not counted"
kill "$bg"; wait "$bg" 2>/dev/null || true; bg=""
set +e; out="$("$TMP/repo/stack.sh" new fifth --no-sweep 2>&1)"; rc=$?; set -e
printf '%s\n' "$out" | grep -q 'slice cap' && fail "a dead launch's marker still counted"
ok "a live launch's marker counts; a dead one's does not"

out="$("$TMP/repo/stack.sh" list 2>&1)"
printf '%s\n' "$out" | grep -q '^slices: 2 running / 1 held (cap 3)$' || fail "list does not show the count"
ok "list shows N running / M held"

printf 'slice-cap: %d passed\n' "$pass"
