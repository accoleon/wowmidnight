#!/usr/bin/env bash
#
# status.sh - one call, the repo's live status/drift snapshot.
#
# The command set `AGENTS.md` used to enumerate (compose ps, work.sh status/check, the live binary's
# `--version`, stack.sh list/live, dev-loop --status) run together and print one labelled block, so a
# session does not re-type them and cannot disagree about which it ran. Every command is read-only, and
# a command that fails (docker down, a container gone) is reported, never fatal - a snapshot is an
# answer, not a verdict.
#
#   tools/status/status.sh             every probe
#   tools/status/status.sh --quick     drop the slow one (`work.sh check` replays the bundle)
#   tools/status/status.sh --dry-run   print the labelled command list, run nothing
#
# A probe that hits its $STATUS_TIMEOUT cap prints `[timed out after Ns]` (exit 124 from GNU
# `timeout`, or 137 from its SIGKILL grace); every other failure prints `[exit N]`. The run always
# ends with `probes: N ok, M failed, K timed out`.
#
# The root is resolved from this script's own path, so every invocation works from any cwd; the
# resolved `repo=` line is printed. The hidden `STATUS_EXTRA_PROBE` (with `STATUS_ONLY_EXTRA=1`)
# appends/o replaces the probe list with one command - the offline hook `tools/tests/cli-contract.sh`
# uses to prove the timeout reporting without docker.
#
# The omp device is `wow_status` (`.omp/tools/wow_status.ts`). Build/deploy/DB/GM console, and the
# `tail -f logs/worldserver/Server.log` this cannot do, are `docs/operations.md`.
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT" || exit 2

DRY=0
QUICK=0
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --quick) QUICK=1 ;;
        -h|--help) sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) printf 'error: unknown option %s (try --quick, --dry-run, --help)\n' "$1" >&2; exit 2 ;;
    esac
    shift
done

LABELS=()
CMDS=()
add() { LABELS+=("$1"); CMDS+=("$2"); }

add compose      "docker compose ps"
add branch       "framework/work.sh status"
[ "$QUICK" = 0 ] && add bundle "framework/work.sh check"
[ "$QUICK" = 0 ] && add slice-hygiene "framework/work.sh hygiene"
add live-version "docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version"
add slices       "./stack.sh list"
add live-drift   "./stack.sh live"
add builder      "./dev-loop.sh --status"

# The offline hook: one extra probe, and optionally ONLY that probe (no docker, no runtime trees).
if [ -n "${STATUS_EXTRA_PROBE:-}" ]; then
    add extra "$STATUS_EXTRA_PROBE"
    if [ "${STATUS_ONLY_EXTRA:-0}" = 1 ]; then
        LABELS=(extra)
        CMDS=("$STATUS_EXTRA_PROBE")
    fi
fi

TIMEOUT="${STATUS_TIMEOUT:-60}"
LINE_CAP="${STATUS_LINE_CAP:-80}"

if [ "$DRY" = 1 ]; then
    printf 'status (dry run), repo=%s\n' "$ROOT"
    for i in "${!LABELS[@]}"; do
        printf '  %-13s %s\n' "${LABELS[$i]}" "${CMDS[$i]}"
    done
    exit 0
fi

printf 'status, repo=%s\n' "$ROOT"
ok=0; failed=0; timed=0
for i in "${!LABELS[@]}"; do
    label="${LABELS[$i]}"
    cmd="${CMDS[$i]}"
    out="$(timeout "$TIMEOUT" bash -c "$cmd" 2>&1)"; rc=$?
    printf '\n=== %s ===  $ %s\n' "$label" "$cmd"
    n="$(printf '%s\n' "$out" | wc -l)"
    if [ "$n" -gt "$LINE_CAP" ]; then
        printf '%s\n' "$out" | head -n "$LINE_CAP"
        printf '… (%s more lines)\n' "$(( n - LINE_CAP ))"
    else
        printf '%s\n' "$out"
    fi
    if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
        printf '[timed out after %ss]\n' "$TIMEOUT"
        timed=$(( timed + 1 ))
    elif [ "$rc" -ne 0 ]; then
        printf '[exit %s]\n' "$rc"
        failed=$(( failed + 1 ))
    else
        ok=$(( ok + 1 ))
    fi
done
printf '\nfull set: docs/operations.md   ·   log tail: logs/worldserver/Server.log\n'
printf 'probes: %s ok, %s failed, %s timed out\n' "$ok" "$failed" "$timed"
exit 0
