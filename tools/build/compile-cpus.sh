#!/usr/bin/env bash
#
# compile-cpus.sh - prints the CPUs that compiles, clang-tidy and the offline tests may use, as a cpuset list.
#
# One whole group of cores with a last level cache of its own, the one with the smallest cache, so that the other
# groups stay free for the game servers: hyperthreads of one core share it, so a list that splits cores leaves no
# core free. A processor with one such group: all but the last 8 hyperthreads, or nothing (no pin) with 8 or fewer.
#
# Usage: compile-cpus.sh                 the list
#        compile-cpus.sh --count [LIST]  how many CPUs it, or LIST, names
#   COMPILE_CPUS_SYSFS   the directory read instead of /sys/devices/system/cpu (the tests use it)
#
set -euo pipefail

sysfs="${COMPILE_CPUS_SYSFS:-/sys/devices/system/cpu}"

count() { # a cpuset list -> how many CPUs it names
    local n=0 part
    local -a parts=()
    IFS=, read -ra parts <<<"$1"
    for part in ${parts[@]+"${parts[@]}"}; do n=$(( n + ${part#*-} - ${part%-*} + 1 )); done
    printf '%d\n' "$n"
}

groups="$(for cache in "$sysfs"/cpu[0-9]*/cache/index3; do
    [ -r "$cache/size" ] || continue
    size="$(cat "$cache/size")"
    printf '%s %s\n' "${size%K}" "$(cat "$cache/shared_cpu_list")"
done | sort -u | sort -s -n -k1,1)"
if [ "$(grep -c . <<<"$groups" || true)" -ge 2 ]; then
    cpus="$(head -1 <<<"$groups" | cut -d' ' -f2)"
else
    all="$(find "$sysfs" -maxdepth 1 -name 'cpu[0-9]*' | wc -l)"
    cpus=""
    [ "$all" -le 8 ] || cpus="0-$(( all - 9 ))"
fi
if [ "${1:-}" = --count ]; then count "${2:-$cpus}"; else printf '%s\n' "$cpus"; fi
