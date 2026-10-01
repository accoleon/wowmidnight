# shellcheck shell=bash
#
# build-marker.sh - the protocol one build uses to tell the others it is running.
#
# Sourced (bash), never executed. Two callers, so the format and the liveness test cannot drift:
#
#   * dev-loop.sh   - announces a `cmake --build` cycle;
#   * build-trinitycore.sh - announces the image build, whose compile runs at -j$(nproc) inside
#     BuildKit where `builder_jobs` cannot otherwise see it.
#
# Why it exists: `builder_jobs` divides the host's compile budget (28 of 32 threads, floor 8) by the
# builds in flight, and "in flight" has to mean *this* build too - a budget computed before the
# build announced itself is computed by a build that cannot see an equally old sibling, and two
# same-second builds both took -j28 (56 threads on a 32-thread host). So the marker is written
# BEFORE the budget is asked for, and the build that asks counts the marker it just wrote (there is
# no `+ 1`).
#
# Marker: <dir>/.dev-loop-building.<pid>, content "<epoch> <pid> <starttime>", where <starttime> is
# field 22 of /proc/<pid>/stat. The pid alone is not an identity - a recycled pid makes a dead
# build's marker look alive and pins every later build at the floor - so the recorded start time is
# compared too. The name carries the pid so two builds sharing one build directory cannot delete
# each other's marker. A marker whose process is gone is stale and removed by the next reader.
#
# The caller removes its own marker; the EXIT trap is the safety net for a build killed by a signal
# that bash can still catch (`marker_is_live` covers the ones it cannot, SIGKILL).

# marker_proc_start [pid] - the process's start time (field 22 of /proc/<pid>/stat), or nothing.
# `cut -d')' -f2-` first: the comm field can contain spaces and parentheses and would otherwise
# shift every field after it.
marker_proc_start() {
    cut -d')' -f2- "/proc/${1:-$$}/stat" 2>/dev/null | awk '{ print $20 }'
}

# marker_is_live <file> - true when the process that wrote the marker is still that process.
marker_is_live() {
    local file="$1" _ pid start cur
    [ -f "$file" ] || return 1
    read -r _ pid start < "$file" || return 1
    [ -n "$pid" ] || return 1
    cur="$(marker_proc_start "$pid")"
    [ -n "$cur" ] && [ "$cur" = "$start" ]
}

# build_marker_start <dir> - write this shell's marker and echo its path.
build_marker_start() {
    local dir="$1" file
    mkdir -p "$dir" || return 1
    file="$dir/.dev-loop-building.$$"
    printf '%s %s %s\n' "$(date +%s)" "$$" "$(marker_proc_start)" > "$file"
    printf '%s' "$file"
}

# build_marker_stop <path> - remove a marker (no-op for an empty path).
build_marker_stop() {
    [ -n "${1:-}" ] && rm -f "$1" 2>/dev/null
    return 0
}
