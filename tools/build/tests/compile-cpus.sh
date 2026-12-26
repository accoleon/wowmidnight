#!/usr/bin/env bash
#
# compile-cpus.sh - tools/build/compile-cpus.sh over made-up processors: the group of cores with the smallest cache of
# its own, whole cores only; one group: all but the last 8 hyperthreads; 8 or fewer: no pin.
#
set -euo pipefail

BIN="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/compile-cpus.sh"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

cpus() { # cpus <dir> <first> <last> <size> <shared list>
    local i
    for (( i = $2; i <= $3; i++ )); do
        mkdir -p "$TMP/$1/cpu$i/cache/index3"
        printf '%s\n' "$4" >"$TMP/$1/cpu$i/cache/index3/size"
        printf '%s\n' "$5" >"$TMP/$1/cpu$i/cache/index3/shared_cpu_list"
    done
}
eq() { # eq <what> <want> <got>
    [ "$2" = "$3" ] || { printf 'FAIL %s: want "%s", got "%s"\n' "$1" "$2" "$3"; exit 1; }
    printf 'PASS %s\n' "$1"
}

cpus uneven 0 7 98304K 0-7,16-23;  cpus uneven 16 23 98304K 0-7,16-23
cpus uneven 8 15 32768K 8-15,24-31; cpus uneven 24 31 32768K 8-15,24-31
cpus even 0 7 32768K 0-7,16-23;    cpus even 16 23 32768K 0-7,16-23
cpus even 8 15 32768K 8-15,24-31;  cpus even 24 31 32768K 8-15,24-31
cpus one 0 23 32768K 0-23
cpus small 0 7 16384K 0-7

eq "two caches: the smaller one's cores" "8-15,24-31" "$(COMPILE_CPUS_SYSFS="$TMP/uneven" "$BIN")"
eq "... and how many they are" "16" "$(COMPILE_CPUS_SYSFS="$TMP/uneven" "$BIN" --count)"
eq "two equal caches: one of them" "0-7,16-23" "$(COMPILE_CPUS_SYSFS="$TMP/even" "$BIN")"
eq "one cache: all but the last 8" "0-15" "$(COMPILE_CPUS_SYSFS="$TMP/one" "$BIN")"
eq "8 CPUs: no pin" "" "$(COMPILE_CPUS_SYSFS="$TMP/small" "$BIN")"
eq "... and none counted" "0" "$(COMPILE_CPUS_SYSFS="$TMP/small" "$BIN" --count)"
eq "a list of one's own is counted" "7" "$("$BIN" --count 0-3,8,10-11)"
