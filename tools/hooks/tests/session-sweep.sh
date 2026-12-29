#!/usr/bin/env bash
#
# session-sweep.sh (test) - the session-start sweep reports a stale sweep that was killed, failed or skipped, and keeps
# the last held stacks when it judged nothing. A scratch root with a fake stack.sh; the prune and hygiene steps are fakes.
#
# Usage: tools/hooks/tests/session-sweep.sh
#
set -euo pipefail
REAL="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
fail() { printf 'FAIL  %s\n' "$1"; exit 1; }
ok()   { printf 'PASS  %s\n' "$1"; }

R="$TMP/repo"
mkdir -p "$R/tools/hooks" "$R/tools/lib" "$R/tools/framework" "$R/tools/log-retention" "$R/framework"
cp "$REAL/tools/hooks/session-sweep.sh" "$REAL/tools/hooks/hygiene-signal.ts" "$R/tools/hooks/"
cp "$REAL/tools/lib/landing_lock.py" "$R/tools/lib/"
printf '#!/usr/bin/env bash\nexit 0\n' > "$R/tools/framework/framework"
cp "$R/tools/framework/framework" "$R/framework/work.sh"
printf '#!/usr/bin/env bash\necho '"'"'{"compressed":0,"deleted_age":0,"deleted_cap":0,"rotated_total_bytes":0}'"'"'\n' > "$R/tools/log-retention/log-retention"
chmod +x "$R/tools/framework/framework" "$R/framework/work.sh" "$R/tools/log-retention/log-retention"
export WOW_STATE_DIR="$TMP/state" WOW_LANDING_LOCK="$TMP/landing.lock" WOW_SWEEP_STALE_LIMIT=1 WOW_SWEEP_RETRY_SECONDS=0
mkdir -p "$WOW_STATE_DIR"
HELD="keeping 'h1' held (awaiting review, 3h old): item 1: x"
sweep() { # sweep <stack.sh body>: run the hook over a fake stack.sh
    printf '#!/usr/bin/env bash\n%s\n' "$1" > "$R/stack.sh"; chmod +x "$R/stack.sh"
    "$R/tools/hooks/session-sweep.sh"
    report="$(cat "$WOW_STATE_DIR/session-report")"; info="$(cat "$WOW_STATE_DIR/session-info")"
}

sweep "echo \"    $HELD\"; echo '    stale sweep (2h): reaped 1, kept 0, held 1'"
[[ "$report" == *"$HELD"* && "$report" != *stack-reaper* && "$info" == *"reaped 1"* ]] || fail "a complete sweep: $report / $info"
ok "a complete sweep reports the held stack and the reap"

sweep "echo '    stale sweep skipped: a landing is in progress (x)'"
[[ "$info" == *"stale sweep skipped"* && "$report" == *"$HELD"* && "$report" != *stack-reaper* ]] || fail "a skipped sweep: $report / $info"
ok "a sweep skipped for a landing is named, and the held stack stays reported"

sweep "if [ -e '$TMP/once' ]; then echo '    stale sweep (2h): reaped 2, kept 0, held 0'; else touch '$TMP/once'; echo '    stale sweep skipped: a landing is in progress (x)'; fi"
[[ "$info" == *"reaped 2"* && "$info" != *skipped* && -z "$report" ]] || fail "a sweep after a landing: $report / $info"
ok "the sweep runs once the landing ends"

sweep "echo \"    reaping 's1'\"; exec sleep 20"
[[ "$report" == *"stack-reaper: killed at its 1 s limit"*"reaping 's1'"* ]] || fail "a killed sweep: $report / $info"
ok "a killed sweep is reported with its last line"

sweep "echo 'error: broken'; exit 1"
[[ "$report" == *"stack-reaper: failed"*"exit 1"*"error: broken"* ]] || fail "a failed sweep: $report / $info"
ok "a failed sweep is reported"
