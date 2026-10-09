#!/usr/bin/env bash
#
# selftest.sh - tools/stack/readiness.sh, exercised against a fake `docker` (no daemon, no
# containers, no network). The gate's two traps are the reason this file exists: both were
# measured failures in this repo, and both are invisible without a test that reproduces the
# shape of the stream (a marker from the previous boot; more than one pipe buffer of stdout).
#
#   1. a marker inside the window                  -> ready, and the count is right
#   2. a marker from the PREVIOUS boot             -> not ready (`--since` scoping)
#   3. >64 KiB of stdout, marker at the end        -> ready under `set -o pipefail`
#      (the `grep -q` + SIGPIPE trap: 141, and the old gates reported "not ready" here)
#   4. the 0.25 s poll sees a marker within 15 s   -> ready in well under 2 s
#   5. an absent marker                            -> 1 after the timeout, not a hang
#   6. StartedAt -> since subtracts the 2 s clock slack
#
# Usage: tools/stack/tests/selftest.sh
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=../readiness.sh
source "$HERE/../readiness.sh"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
# A `docker` that answers exactly the two calls the gate makes.
mkdir -p "$TMP/bin"
cat > "$TMP/bin/docker" <<'FAKE'
#!/usr/bin/env bash
set -euo pipefail
case "${1:-}" in
    inspect) printf '%s\n' "${FAKE_STARTED_AT:?}" ;;
    logs)    # logs --since <epoch> <container>
        since="${3:?}"; file="${FAKE_LOG:?}"
        awk -v s="$since" '$1 > s' "$file"
        ;;
    *) printf 'fake docker: unexpected %s\n' "$1" >&2; exit 2 ;;
esac
FAKE
chmod +x "$TMP/bin/docker"
PATH="$TMP/bin:$PATH"

pass=0
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { pass=$(( pass + 1 )); printf 'PASS  %d %s\n' "$pass" "$1"; }

NOW=$(date +%s)
: > "$TMP/log"
printf '%s World initialized in 0 minutes 9 seconds\n' "$(( NOW - 600 ))" >> "$TMP/log"
FAKE_STARTED_AT="$(date -u -d "@$(( NOW - 300 ))" +%Y-%m-%dT%H:%M:%SZ)"
export FAKE_STARTED_AT
export FAKE_LOG="$TMP/log"

# 6. the 2 s slack is subtracted from StartedAt
since="$(container_started_since c)"; [ "$since" = "$(( NOW - 302 ))" ] \
    || fail "container_started_since: expected $(( NOW - 302 )), got $since"
ok "StartedAt -> since leans 2s earlier"

# 2. the only marker is from the previous boot -> the window holds nothing
[ "$(container_log_count c "$since" 'World initialized')" = 0 ] \
    || fail "a previous boot's marker satisfied the gate"
ok "a marker older than --since is not counted"

# 1 + 3. This boot's marker, then more than one pipe buffer of stdout *after* it - the shape that
# makes `grep -q` return 141 under pipefail (measured 2026-09-27 on a real container: 246,763 B of
# stdout with the boot line at line 2038). The control below asserts that this fake stream really
# does defeat the naive form, so a PASS here means the count survived the trap and not that the
# stream was too small to trigger it.
{
    printf '%s World initialized in 0 minutes 11 seconds\n' "$NOW"
    for i in $(seq 1 6000); do printf '%s priming line %s, after the marker\n' "$NOW" "$i"; done
} >> "$TMP/log"
bytes="$(wc -c < "$TMP/log")"
[ "$bytes" -gt 65536 ] || fail "the test stream is only ${bytes} B; it must exceed the 64 KiB pipe buffer"
naive=0
{ docker logs --since "$since" c 2>&1 | grep -q 'World initialized'; } || naive=$?
[ "$naive" = 141 ] || fail "the control did not reproduce the SIGPIPE trap (status $naive) - this test proves nothing"
n="$(container_log_count c "$since" 'World initialized')"
[ "$n" = 1 ] || fail "expected exactly 1 marker past the window, got $n (grep -q + SIGPIPE gives 0)"
ok "the marker is counted behind ${bytes} B of stdout, where 'grep -q' returns 141 and reports 0"

# 4. the gate itself, with the marker already in place
started=$(date +%s)
FAKE_LOG="$TMP/log" wait_for_marker c 'World initialized' 5 || fail "wait_for_marker timed out with the marker present"
elapsed=$(( $(date +%s) - started ))
[ "$elapsed" -lt 2 ] || fail "wait_for_marker took ${elapsed}s for a marker already present"
ok "wait_for_marker returns on the first poll (${elapsed}s)"

# 5. an absent marker: 1, after the timeout, not a hang
started=$(date +%s)
if FAKE_LOG="$TMP/log" wait_for_marker c 'Added realm' 1; then fail "wait_for_marker passed with no marker"; fi
elapsed=$(( $(date +%s) - started ))
[ "$elapsed" -le 3 ] || fail "the 1 s timeout took ${elapsed}s"
ok "wait_for_marker reports the timeout instead of hanging (${elapsed}s)"

printf '\n%d assertions passed\n' "$pass"
