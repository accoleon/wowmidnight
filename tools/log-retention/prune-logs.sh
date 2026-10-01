#!/usr/bin/env bash
#
# prune-logs.sh - keep the runtime log directories bounded.
#
# Why this exists: `Appender.DBErrors=2,2,0,/logs/DBErrors.log,w,10485760`
# (configs/worldserver.conf) rotates that file every 10 MB and **never prunes**,
# and nothing else in this repository prunes either - no logrotate, no `find
# -mtime`, no retention in any script. Measured 2026-10-01: `logs/worldserver/`
# held **603** rotations over 12 days, 6.0 GB, at ~500 MB/day, and only **5** of
# them were distinct (431 + 84 + 63 + 14 + 11 byte-identical copies of the same
# five windows - the SQL-error output is deterministic, so a rotation is mostly a
# re-recording of the previous one).
#
# Two passes, both content-based so a log that really is different is never lost:
#
#   1. dedupe   identical rotations of the same base file collapse to the newest
#               one. This is where the 6.0 GB actually was.
#   2. keep N   at most --keep rotations per base file survive, newest first.
#               This is what stops the regrowth.
#
# The active log file (no trailing `.<stamp>`) is never touched: the running
# server holds it open, and docs/operations.md treats it as the live answer.
#
# Usage: prune-logs.sh [--keep N] [--dry-run] [DIR ...]
#          DIR defaults to logs/ (live) and every stacks/*/logs/ (slices).
#          --keep defaults to 20.
# Exit: 0 pruned; 1 usage / no such directory.
#
# Examples:
#   tools/log-retention/prune-logs.sh --dry-run          # what would go
#   tools/log-retention/prune-logs.sh                    # dedupe + keep 20
#   tools/log-retention/prune-logs.sh --keep 5 logs/worldserver
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KEEP=20
DRY=0
DIRS=()

while [ $# -gt 0 ]; do
    case "$1" in
        --keep)    KEEP="${2:?--keep needs a number}"; shift 2 ;;
        --dry-run) DRY=1; shift ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        -*)        printf 'prune-logs: unknown option %s\n' "$1" >&2; exit 1 ;;
        *)         DIRS+=("$1"); shift ;;
    esac
done

case "$KEEP" in ''|*[!0-9]*) printf 'prune-logs: --keep must be a non-negative integer\n' >&2; exit 1 ;; esac

# Default scope: the live log dir plus every slice's, so one invocation covers both
# writers. An active slice keeps its logs at stacks/active/<name>/logs (docs/dev-stacks.md); the
# older `stacks/*/logs` is kept in the glob only for a tree that still uses the pre-2026-09-30
# layout. `stack.sh rm` deletes a slice's whole directory, logs included, so this is a bound on
# what is still running, not an archive policy (a reaped stack keeps no log archive).
if [ "${#DIRS[@]}" -eq 0 ]; then
    [ -d "$ROOT/logs" ] && DIRS+=("$ROOT/logs")
    shopt -s nullglob
    for d in "$ROOT"/stacks/active/*/logs "$ROOT"/stacks/*/logs; do DIRS+=("$d"); done
    shopt -u nullglob
fi

[ "${#DIRS[@]}" -gt 0 ] || { printf 'prune-logs: no log directory found\n' >&2; exit 1; }

total_files=0
total_bytes=0

human() { # human <bytes>
    awk -v b="$1" 'BEGIN { split("B KiB MiB GiB TiB", u, " "); i = 1
        while (b >= 1024 && i < 5) { b /= 1024; i++ }
        printf (i == 1 ? "%d %s" : "%.1f %s"), b, u[i] }'
}

for dir in "${DIRS[@]}"; do
    if [ ! -d "$dir" ]; then
        printf 'prune-logs: no such directory: %s\n' "$dir" >&2
        exit 1
    fi

    # A rotation is `<base>.<stamp>`; the live file has no stamp and is never a candidate.
    # Grouping is by base, so Server.log, DBErrors.log and GM.log are each accounted
    # separately. `find` rather than a glob, so a directory of 600+ entries is one pass.
    mapfile -t rotations < <(
        find "$dir" -maxdepth 1 -type f -name '*.????-??-??_??-??-??' -printf '%f\n' 2>/dev/null | sort -r
    )
    [ "${#rotations[@]}" -gt 0 ] || continue

    declare -A seen_hash=()
    declare -A kept_count=()
    declare -a doomed=()

    # Retention order comes from the stamp **in the filename**, newest first - not from
    # mtime. The stamp is `YYYY-MM-DD_HH-MM-SS`, so a descending lexical sort is
    # chronological, and it stays correct through anything that rewrites mtimes
    # (`docker cp`, a restored archive). Ordering by mtime was measured wrong on
    # 2026-10-01: files written in the same second made `ls -t` keep the OLDEST 20 of 25.
    # The first sighting of a hash is the newest copy of that content; the first --keep
    # of a base are the ones retention preserves.
    for name in "${rotations[@]}"; do
        base="${name%.*}"

        hash="$(md5sum "$dir/$name" | cut -d' ' -f1)"
        if [ -n "${seen_hash[$hash]:-}" ]; then
            doomed+=("$name")   # pass 1: identical content already survives
            continue
        fi
        seen_hash[$hash]="$name"

        kept_count[$base]=$(( ${kept_count[$base]:-0} + 1 ))
        if [ "${kept_count[$base]}" -gt "$KEEP" ]; then
            doomed+=("$name")   # pass 2: over the retention limit
        fi
    done

    if [ "${#doomed[@]}" -eq 0 ]; then
        printf '%s: nothing to prune\n' "${dir#"$ROOT"/}"
        continue
    fi

    bytes=0
    for name in "${doomed[@]}"; do
        bytes=$(( bytes + $(stat -c %s "$dir/$name") ))
    done
    printf '%s: %d rotation(s), %s\n' "${dir#"$ROOT"/}" "${#doomed[@]}" "$(human "$bytes")"
    if [ "$DRY" = 0 ]; then
        for name in "${doomed[@]}"; do rm -f "$dir/$name"; done
    fi
    total_files=$(( total_files + ${#doomed[@]} ))
    total_bytes=$(( total_bytes + bytes ))
done

if [ "$DRY" = 1 ]; then
    printf 'dry run: would remove %d file(s), %s (nothing was deleted)\n' "$total_files" "$(human "$total_bytes")"
else
    printf 'pruned %d file(s), %s\n' "$total_files" "$(human "$total_bytes")"
fi
