# shellcheck shell=bash
#
# readiness.sh - the ONE "wait until a container's startup marker appears" gate.
#
# Sourced (never executed) by the three callers that used to carry their own copy:
#
#   * stack.sh         - wait_world_ready (a slice's start/up)
#   * dev-loop.sh      - restart_container (every deploy cycle)
#   * framework/work.sh- promote (the live re-stand)
#
# Two rules in here are load-bearing, and both were paid for by a measured failure:
#
#   * `grep -c`, never `grep -q`. `-q` returns at the first match, which SIGPIPEs `docker logs`,
#     and the `set -o pipefail` every caller sets then turns that pipeline into exit 141 - so a
#     container that has written more than one pipe buffer (64 KiB on this host,
#     fcntl(F_GETPIPE_SZ) = 65,536 B) reads as "not ready" *with the boot line in its own log*.
#     Reproduced end to end 2026-09-27 (wow-loadercrash-worldserver, 246,763 B of stdout, the line
#     at line 2038, `stack.sh up` waiting the full 240 s). A count reads the whole stream.
#
#   * `--since` the container's own StartedAt. A restarted container keeps its previous run's
#     stdout, so an unscoped read is satisfied by the *previous* boot's marker and the gate returns
#     instantly on a server that has not finished booting.
#
# The read is deliberately the whole window and NOT `docker logs --tail N`: `--tail` bounds the
# read, but a container that prints more than N lines after its marker within one poll interval
# (a crash loop, which is exactly what this gate must not mistake for ready) would then never be
# seen as ready at all.
#
# The poll interval is 0.25 s for the first 15 s and 1 s after that. The measured boot is 9-12 s
# (2026-09-30: slice worldserver 12.2 s from a cold container, 9 s on a restart), so the fine
# interval is spent where it pays - the old 2 s interval in stack.sh wasted up to 2 s per gate,
# 6 empty polls of an 12.2 s wait - while the coarse one bounds a never-ready container at one
# log read per second instead of four.
#
# `readiness_poll_interval` is that policy's one home: `wait_for_marker` below watches the log
# stream for it and `stack.sh`'s `wait_healthy` asks the same question of `docker inspect`, so the
# container-start path cannot watch one of the two gates at 2 s while the other polls at 0.25 s.
readiness_poll_interval() { # -> the seconds to sleep after <elapsed> seconds of waiting
    if [ "${1:-0}" -gt 15 ]; then printf '1'; else printf '0.25'; fi
}

# container_started_since <container> - the epoch a log read must start at to see only THIS boot.
# Zero when the container does not exist (a caller's timeout report is the place to say so).
container_started_since() {
    local started_at since
    started_at=$(docker inspect -f '{{.State.StartedAt}}' "$1" 2>/dev/null || true)
    since=$(date -u -d "$started_at" +%s 2>/dev/null || true); since=${since:-0}
    # Two seconds of slack: the daemon's StartedAt and the container's own clock are not the same
    # clock, and a marker written microseconds before StartedAt would otherwise be filtered out.
    # (Arithmetic, not `[ ] && ...`: every caller runs under `set -e`, where a bare false test as a
    # statement aborts the shell - the same shape that once left a slice unreapable.)
    since=$(( since > 2 ? since - 2 : 0 ))
    printf '%s' "$since"
}

# container_log_count <container> <since-epoch> <marker> - marker occurrences in that window.
container_log_count() {
    local n
    n=$(docker logs --since "$2" "$1" 2>&1 | grep -c -- "$3" || true)
    printf '%s' "${n:-0}"
}

# wait_for_marker <container> <marker> [timeout] [port] - 0 = ready this boot, 1 = timeout.
# Silent on purpose: each caller owns its own phrasing. Which condition matched is left in
# WAIT_MARKER_REASON ("boot line" / "port N") for the callers that report it.
# A nonempty, nonzero <port> also counts as ready when the container answers on it.
wait_for_marker() {
    local container="$1" marker="$2" timeout="${3:-240}" port="${4:-0}" started since elapsed
    started=$(date +%s)
    since=$(container_started_since "$container")
    WAIT_MARKER_REASON=""
    while :; do
        if [ "$(container_log_count "$container" "$since" "$marker")" -gt 0 ]; then
            WAIT_MARKER_REASON="boot line"
            return 0
        fi
        # A caller may pass a port to treat "it answers on its own port" as ready too (a stack that
        # binds one does not have to be seen through its log). Optional: slices bind none.
        if [ -n "$port" ] && [ "$port" != 0 ] \
           && docker exec "$container" bash -c "exec 3<>/dev/tcp/127.0.0.1/$port" 2>/dev/null; then
            # shellcheck disable=SC2034  # read by the caller (observe ready)
            WAIT_MARKER_REASON="port $port"
            return 0
        fi
        elapsed=$(( $(date +%s) - started ))
        if [ "$elapsed" -gt "$timeout" ]; then
            return 1
        fi
        # 0.25 s while a boot is plausibly in flight, 1 s after: see the header for the measurement.
        sleep "$(readiness_poll_interval "$elapsed")"
    done
}
