#!/usr/bin/env bash
#
# new-base.sh - the revision `stack.sh new` branches a slice from: the last promoted revision of `bots`
# (refs/promoted/bots) when no --from is given, the `bots` tip while no promoted revision is recorded, and an
# explicit --from unchanged. The merge queue moves `bots` ahead of the promoted revision during a landing, so
# a slice made then must not carry the unpromoted commits.
#
# `new` runs against a scratch root with a fake `docker`; it stops after the worktree + branch step (the DB
# clone needs a reflink filesystem), which is where the base shows: the slice branch's parent commit.
#
# Usage: tools/stack/tests/new-base.sh
#
set -euo pipefail
export COMPILER=true   # no compile service

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
printf '#!/usr/bin/env bash\nexit 0\n' > "$TMP/bin/docker"
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"
export DB_TEMPLATE="$TMP/db-template"
mkdir -p "$DB_TEMPLATE/mysql" "$TMP/repo/stacks/active" "$TMP/repo/trinitycore"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"
G=(git -C "$TMP/repo/trinitycore" -c user.email=t@t -c user.name=t)
"${G[@]}" init -q -b bots
# the build gate greps sql/updates/auth for a build_info row (an empty result aborts `new` under set -e)
mkdir -p "$TMP/repo/trinitycore/sql/updates/auth"
# shellcheck disable=SC2016  # the backticks are the SQL identifier quotes
printf 'INSERT INTO `build_info` VALUES\n(66263,12,0,0,NULL,NULL,NULL,NULL);\n' > "$TMP/repo/trinitycore/sql/updates/auth/b.sql"
"${G[@]}" add -A
"${G[@]}" commit -q -m promoted
PROMOTED="$("${G[@]}" rev-parse HEAD)"
"${G[@]}" commit -q --allow-empty -m "replayed, not yet promoted"
TIP="$("${G[@]}" rev-parse HEAD)"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }
new_slice() { # new_slice <name> [new args...] - prints the output; the base is read from the branch
    local n="$1"; shift
    "$TMP/repo/stack.sh" new "$n" --no-sweep --no-start --allow-build-mismatch "$@" 2>&1 || true
}
parent_of() { "${G[@]}" rev-parse "slice/$1" 2>/dev/null; }

out="$(new_slice nb1)"
[ "$(parent_of nb1)" = "$TIP" ] || fail "with no promoted revision the slice should start from the bots tip: $out"
printf '%s' "$out" | grep -q "no promoted revision is recorded yet" || fail "no info line about the missing promoted revision: $out"
ok "no promoted ref: the slice starts from the bots tip and says so"

"${G[@]}" update-ref refs/promoted/bots "$PROMOTED"
out="$(new_slice nb2)"
[ "$(parent_of nb2)" = "$PROMOTED" ] || fail "the slice did not start from the promoted revision (bots is ahead): $out"
printf '%s' "$out" | grep -q "branching from refs/promoted/bots" || fail "no info line naming the promoted revision: $out"
ok "a slice created while refs/promoted/bots is behind bots starts from the promoted revision"

out="$(new_slice nb3 --from bots)"
[ "$(parent_of nb3)" = "$TIP" ] || fail "an explicit --from was not honoured: $out"
ok "an explicit --from is honoured unchanged"

printf '\n%d assertions passed\n' "$pass"
