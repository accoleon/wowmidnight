#!/usr/bin/env bash
#
# networks.sh - a stack's project network follows the stack: `down` removes it (compose down, not stop), `up`
# gives a stack a /24 only while its network does not exist, `rm` removes it by name, `new` refuses a name that
# starts with '-' before any docker call, and `prune-networks` lists (dry run) or removes only the wow-* networks
# that have no stack directory and no running container.
#
# No daemon: a fake `docker` answers from files and records every call; the stack root is a scratch copy of
# stack.sh with the real `tools/` symlinked (as client-setup-on-up.sh).
#
# Usage: tools/stack/tests/networks.sh
#
set -euo pipefail
export COMPILER=true   # no compile service

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REAL="$(cd "$HERE/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "$FAKE_LOG"
case "${1:-} ${2:-}" in
    "network ls")
        case "$*" in *" -q"*) cut -f1 "$FAKE_NETS" ;; *) cut -f2 "$FAKE_NETS" ;; esac ;;
    "network inspect")
        shift 2
        case "$*" in
            *Labels*) n="${*: -1}"; awk -F'\t' -v n="$n" '$2 == n { print $3 }' "$FAKE_NETS" ;;
            *Subnet*) awk -F'\t' '{ print $2, $4 }' "$FAKE_NETS" ;;
            *) n="${*: -1}"; awk -F'\t' -v n="$n" '$2 == n { f = 1 } END { exit !f }' "$FAKE_NETS" || exit 1 ;;
        esac ;;
    "ps -q") n="${*: -1}"; n="${n#network=}"; grep -qx "$n" "$FAKE_BUSY" && echo abc123 || true ;;
    "inspect -f") case "$*" in *Health*) echo healthy ;; esac ;;
    "logs "*|"logs") echo "World initialized" ;;
esac
exit 0
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"
export FAKE_LOG="$TMP/docker.log" FAKE_NETS="$TMP/nets.tsv" FAKE_BUSY="$TMP/busy.txt" FAKE_REV=none

mkdir -p "$TMP/repo/stacks/active" "$TMP/repo/stacks/client-template"
printf 'fixed\n' > "$TMP/repo/stacks/client-template/machine-id"
cp "$REAL/stack.sh" "$TMP/repo/stack.sh"
ln -s "$REAL/tools" "$TMP/repo/tools"
S="$TMP/repo/stack.sh"
mkdir -p "$TMP/repo/trinitycore"; git -C "$TMP/repo/trinitycore" init -q -b bots

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }
mkstack() { mkdir -p "$TMP/repo/stacks/active/$1/tree" "$TMP/repo/stacks/active/$1/stage"; printf 'STACK_NAME=%s\n' "$1" > "$TMP/repo/stacks/active/$1/.env"; }
# net id, name, compose project label, subnet
: > "$FAKE_LOG"; : > "$FAKE_BUSY"; : > "$FAKE_NETS"

# 1. down is `compose down`, never `compose stop`
mkstack a1
"$S" down a1 >/dev/null 2>&1 || fail "down exited non-zero"
grep -qE 'compose -p wow-a1 .* down$' "$FAKE_LOG" || fail "down did not run compose down: $(cat "$FAKE_LOG")"
grep -qE ' stop$' "$FAKE_LOG" && fail "down still runs compose stop"
ok "down runs compose down"

# 2. up allocates a /24 from the pool when the network is absent, and pins it with the net override file
: > "$FAKE_LOG"
printf 'n0\twow-z_trinitycore\twow-z\t10.200.1.0/24\nn1\twow-old_trinitycore\twow-old\t10.200.0.0/24\n' > "$FAKE_NETS"
"$S" up a1 >"$TMP/up.out" 2>&1 || true
grep -qx 'STACK_SUBNET=10.200.2.0/24' "$TMP/repo/stacks/active/a1/.env" || fail "no free /24 recorded: $(cat "$TMP/up.out")"
grep -q 'compose.slice-net.yml' "$FAKE_LOG" || fail "up did not pass compose.slice-net.yml"
ok "up records the first free /24 (skipping the subnets of two networks) and passes the override"

# 3. a stack whose network exists keeps it: no STACK_SUBNET is added
mkstack a2
printf 'n2\twow-a2_trinitycore\twow-a2\t172.20.0.0/16\n' >> "$FAKE_NETS"
"$S" up a2 >/dev/null 2>&1 || true
grep -q '^STACK_SUBNET=' "$TMP/repo/stacks/active/a2/.env" && fail "an existing network was given a subnet"
ok "an existing network is left unconfigured"

# 4. new refuses a leading '-' with no docker call
: > "$FAKE_LOG"
for bad in --help -x; do
    if "$S" new "$bad" >/dev/null 2>&1; then fail "new $bad succeeded"; fi
done
[ ! -s "$FAKE_LOG" ] || fail "new with a '-' name called docker: $(cat "$FAKE_LOG")"
ok "new refuses a name starting with '-' before any docker call"

# 5. rm removes the network by name
: > "$FAKE_LOG"
"$S" rm a1 >"$TMP/rm.out" 2>&1 || fail "rm exited non-zero: $(cat "$TMP/rm.out")"
grep -qx 'network rm wow-a1_trinitycore' "$FAKE_LOG" || fail "rm did not remove the network: $(cat "$FAKE_LOG")"
ok "rm removes the stack's network by name"

# 6. prune-networks: dry run lists orphans only; --remove removes them; owned/busy/foreign ones are kept
: > "$FAKE_LOG"
printf 'n3\twow---help_trinitycore\twow---help\t10.200.2.0/24\nn4\twow-busy_trinitycore\twow-busy\t10.200.3.0/24\nn5\twowmidnight_trinitycore\twowmidnight\t172.30.0.0/16\n' >> "$FAKE_NETS"
printf 'wow-busy_trinitycore\n' > "$FAKE_BUSY"
OUT="$("$S" prune-networks 2>&1)"
echo "$OUT" | grep -q 'orphan wow---help_trinitycore' || fail "dry run missed the orphan: $OUT"
echo "$OUT" | grep -q 'orphan wow-a2_trinitycore' && fail "dry run listed an owned stack's network"
echo "$OUT" | grep -q 'orphan wow-busy' && fail "dry run listed a network with a running container: $OUT"
echo "$OUT" | grep -q 'wowmidnight' && fail "dry run touched the live network"
grep -q 'network rm' "$FAKE_LOG" && fail "dry run removed a network"
ok "prune-networks dry run lists only the orphan"
"$S" prune-networks --remove >/dev/null 2>&1 || fail "--remove exited non-zero"
[ "$(grep -c 'network rm' "$FAKE_LOG")" = 3 ] || fail "--remove removed the wrong set: $(grep 'network rm' "$FAKE_LOG")"
grep -qx 'network rm wow---help_trinitycore' "$FAKE_LOG" || fail "--remove missed wow---help_trinitycore"
grep -qx 'network rm wow-old_trinitycore' "$FAKE_LOG" || fail "--remove missed wow-old_trinitycore"
ok "prune-networks --remove removes only the three orphans"

# 7. concurrent allocations get different /24s (the lock serialises pick + write)
: > "$FAKE_NETS"
for i in 1 2 3 4 5 6; do mkstack c$i; done
for i in 1 2 3 4 5 6; do "$S" up c$i >/dev/null 2>&1 & done
wait
subs="$(cat "$TMP"/repo/stacks/active/c?/.env | sed -n 's/^STACK_SUBNET=//p' | sort)"
[ "$(printf '%s\n' "$subs" | grep -c .)" = 6 ] || fail "not every stack got a subnet: $subs"
[ "$(printf '%s\n' "$subs" | sort -u | wc -l)" = 6 ] || fail "concurrent allocations collided: $subs"
ok "six concurrent allocations get six different /24s"

# 8. up reallocates a colliding subnet while the stack's network is absent
: > "$FAKE_NETS"
mkstack d1; mkstack d2
printf 'STACK_SUBNET=10.200.0.0/24\n' >> "$TMP/repo/stacks/active/d1/.env"
printf 'STACK_SUBNET=10.200.0.0/24\n' >> "$TMP/repo/stacks/active/d2/.env"
"$S" up d2 >"$TMP/up.out" 2>&1 || true
d2="$(sed -n 's/^STACK_SUBNET=//p' "$TMP/repo/stacks/active/d2/.env")"
[ -n "$d2" ] && [ "$d2" != 10.200.0.0/24 ] || fail "colliding subnet not reallocated: $d2 $(cat "$TMP/up.out")"
[ "$(grep -c '^STACK_SUBNET=' "$TMP/repo/stacks/active/d2/.env")" = 1 ] || fail "duplicate STACK_SUBNET lines"
ok "up reallocates a subnet that another stack's .env holds"

# 9. a collision with another network, with the stack's own network present, fails clearly
mkstack d3
printf 'STACK_SUBNET=10.201.0.0/24\n' >> "$TMP/repo/stacks/active/d3/.env"
printf 'n9\twow-d3_trinitycore\twow-d3\t10.201.0.0/24\nn8\twow-other_trinitycore\twow-other\t10.201.0.0/24\n' > "$FAKE_NETS"
if "$S" up d3 >"$TMP/up.out" 2>&1; then fail "up with a colliding live network succeeded"; fi
grep -q 'collides' "$TMP/up.out" || fail "no clear collision message: $(cat "$TMP/up.out")"
grep -qx 'STACK_SUBNET=10.201.0.0/24' "$TMP/repo/stacks/active/d3/.env" || fail "d3 subnet was rewritten"
# the stack's own network alone is no collision
printf 'n9\twow-d3_trinitycore\twow-d3\t10.201.0.0/24\n' > "$FAKE_NETS"
"$S" up d3 >"$TMP/up.out" 2>&1 || true
grep -q 'collides' "$TMP/up.out" && fail "own network counted as a collision"
ok "up fails clearly on a collision with an existing network, and ignores the stack's own"

printf '\n%d checks passed\n' "$pass"
