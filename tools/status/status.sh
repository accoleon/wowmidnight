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
#   tools/status/status.sh                      every probe
#   tools/status/status.sh --quick              drop the slow ones (`work.sh check` replays the
#                                               bundle, `work.sh hygiene` walks branches)
#   tools/status/status.sh --probe NAME[,NAME]  run only the named probes (names are the labels
#                                               `--dry-run` lists); an unknown name is exit 2 and
#                                               prints the valid names
#   tools/status/status.sh --dry-run            print the labelled command list, run nothing
#
# --probe is authoritative: when it is given, --quick does not remove anything the caller named.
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

# The bounded model-facing output contract (roadmap item 384): a probe that would be cut names
# its full-output file instead of dropping the rest behind `… (N more lines)`. --json stays
# unbounded on stdout (status has none).
# shellcheck source=tools/lib/bounded-out.sh
source "$ROOT/tools/lib/bounded-out.sh"

DRY=0
QUICK=0
PROBE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --dry-run) DRY=1 ;;
        --quick) QUICK=1 ;;
        --probe)
            [ $# -ge 2 ] || { printf 'error: --probe needs a name (try --probe compose,branch)\n' >&2; exit 2; }
            PROBE="$2"; shift ;;
        -h|--help) sed -n '2,/^set -uo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) printf 'error: unknown option %s (try --probe, --quick, --dry-run, --help)\n' "$1" >&2; exit 2 ;;
    esac
    shift
done

# The full, declared probe set. Selection (`--probe`) validates against every name here, so a
# probe is selectable whether or not `--quick` would have dropped it; the filter runs after the
# offline hook below, which may replace the set with one `extra` probe.
ALL_LABELS=()
ALL_CMDS=()
add() { ALL_LABELS+=("$1"); ALL_CMDS+=("$2"); }

add compose      "docker compose ps"
add branch       "framework/work.sh status"
add bundle       "framework/work.sh check"
add slice-hygiene "framework/work.sh hygiene"
add live-version "docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version"
add slices       "./stack.sh list"
add live-drift   "./stack.sh live"
add builder      "./dev-loop.sh --status"

# The offline hook: one extra probe, and optionally ONLY that probe (no docker, no runtime trees).
ONLY_EXTRA=0
if [ -n "${STATUS_EXTRA_PROBE:-}" ]; then
    add extra "$STATUS_EXTRA_PROBE"
    if [ "${STATUS_ONLY_EXTRA:-0}" = 1 ]; then ONLY_EXTRA=1; fi
fi

select_probes() {
    local i name w found
    local -a want=()
    if [ -n "$PROBE" ]; then
        IFS=',' read -r -a want <<< "$PROBE"
        for name in "${want[@]}"; do
            [ -n "$name" ] || continue
            found=0
            for i in "${!ALL_LABELS[@]}"; do
                [ "${ALL_LABELS[$i]}" = "$name" ] && { found=1; break; }
            done
            if [ "$found" = 0 ]; then
                printf 'error: unknown probe %s (valid: %s)\n' "$name" "${ALL_LABELS[*]}" >&2
                exit 2
            fi
        done
    fi
    LABELS=(); CMDS=()
    for i in "${!ALL_LABELS[@]}"; do
        name="${ALL_LABELS[$i]}"
        if [ "$ONLY_EXTRA" = 1 ]; then
            [ "$name" = extra ] || continue
        elif [ -n "$PROBE" ]; then
            found=0
            for w in "${want[@]}"; do [ "$w" = "$name" ] && { found=1; break; }; done
            [ "$found" = 1 ] || continue
        elif [ "$QUICK" = 1 ] && { [ "$name" = bundle ] || [ "$name" = slice-hygiene ]; }; then
            continue
        fi
        LABELS+=("$name")
        CMDS+=("${ALL_CMDS[$i]}")
    done
}
select_probes

TIMEOUT="${STATUS_TIMEOUT:-60}"
# The old STATUS_LINE_CAP cut with no way back; it now overrides the bounded render's line bound.
[ -n "${STATUS_LINE_CAP:-}" ] && export BOUNDED_OUT_LIMIT="$STATUS_LINE_CAP"

if [ "$DRY" = 1 ]; then
    printf 'status (dry run), repo=%s\n' "$ROOT"
    for i in "${!LABELS[@]}"; do
        printf '  %-13s %s\n' "${LABELS[$i]}" "${CMDS[$i]}"
    done
    exit 0
fi

# Every probe is run once, its bounded block written to a report file, so the verdict can be
# printed FIRST while the counts it summarises are only known after the loop (no second run).
REPORT="$(mktemp "${TMPDIR:-/tmp}/status.XXXXXX")"
trap 'rm -f "$REPORT"' EXIT
ok=0; failed=0; timed=0
{
    for i in "${!LABELS[@]}"; do
        label="${LABELS[$i]}"
        cmd="${CMDS[$i]}"
        out="$(timeout "$TIMEOUT" bash -c "$cmd" 2>&1)"; rc=$?
        printf '\n=== %s ===  $ %s\n' "$label" "$cmd"
        printf '%s\n' "$out" | bounded_out_render "status-$label" "$rc"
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
} > "$REPORT"

# The summary line is the verdict: the same numbers, echoed compactly as the FIRST line. A snapshot
# is still a successful command (exit 0); `fail` here means at least one probe failed or timed out.
if [ "$failed" -gt 0 ] || [ "$timed" -gt 0 ]; then
    verdict=fail; vrc=1
else
    verdict=ok; vrc=0
fi
printf '%s status exit=%s\n' "$verdict" "$vrc"
printf 'status, repo=%s\n' "$ROOT"
cat "$REPORT"
printf '\nfull set: docs/operations.md   ·   log tail: logs/worldserver/Server.log\n'
printf 'probes: %s ok, %s failed, %s timed out\n' "$ok" "$failed" "$timed"
exit 0
