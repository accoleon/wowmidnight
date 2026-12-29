# shellcheck shell=bash
#
# sections.sh - sourced by a suite whose sections do not depend on each other: they run side by side.
#
# run_sections <function>...   each in a subshell: section_begin <function>, the function, section_end. The suite defines
# both hooks: the first gives the section a fixture of its own, the status of the second is the section's verdict.
# The outputs are printed in the order given; the status is 1 when any section failed.
run_sections() {
    local out rc=0 i=0 fn pids=()
    out="$(mktemp -d)" || return 1
    for fn in "$@"; do
        ( section_begin "$fn"; "$fn"; section_end ) >"$out/$fn" 2>&1 &
        pids+=("$!")
    done
    for fn in "$@"; do
        wait "${pids[$i]}" || { rc=1; printf 'FAIL  section %s\n' "$fn" >>"$out/$fn"; }
        cat "$out/$fn"
        i=$((i + 1))
    done
    rm -rf "$out"
    return "$rc"
}
