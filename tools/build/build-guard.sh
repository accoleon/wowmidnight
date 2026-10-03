#!/usr/bin/env bash
# tools/build/build-guard.sh - the ONE build-guard decision behind a persistent object directory.
#
# Sourced (never executed) by dev-loop.sh (the host dev loop) and tools/build/release-build.sh (the
# in-image release build) - which is also why it lives under tools/build/: docker/Dockerfile.trinitycore
# copies tools/build/ into the builder, tools/stack/ it does not. Each caller keeps its own plumbing
# (dev-loop's `bexec` and its cached PCH flags, release-build's ccache checks, dev-loop's container
# marker writes) and asks this file the same question:
#
#   * the configure identity changed (the compiler, cmake, the configure argv, the shared configure
#     file) -> WIPE the object directory and reconfigure: objects produced under another identity
#     must never be reused;
#   * the source set changed (a new revision, or a file added/renamed/deleted in the trees cmake's
#     globbing collects) -> reconfigure: the new target list is invisible to make until cmake runs;
#   * nothing relevant changed -> no configure; make's own .d files plus ccache decide, and usually
#     do nothing.
#
# A stamp is a key=value file, one fact per line - the format release-build.sh already writes as the
# image's /etc/wowmidnight-build-identity. The keys the decision reads:
#
#   wipe class (the configure identity): compiler, cmake, cmake-args-sha256, cmake-common-sha256
#   source class (what is built):        revision, source-files-sha256
#
# A caller may hand guard_decide more than one stamp file; the first one that carries a key wins. A
# stamp that predates a key reads it as empty, so the value compares unequal and asks for the
# rebuild that writes it - which is the safe direction.
GUARD_WIPE_KEYS="compiler cmake cmake-args-sha256 cmake-common-sha256"
GUARD_SOURCE_KEYS="revision source-files-sha256"

# guard_membership <src> - the name-set fingerprint of the globbed trees. LC_ALL=C so the sort is
# locale-independent (and, with it, the hash), and every path is relative to <src>, so the host loop
# and the in-container build hash the same bytes for the same tree.
guard_membership() {
    ( cd "$1" && find src cmake CMakeLists.txt -type f -printf '%p\n' 2>/dev/null \
        | LC_ALL=C sort | sha256sum | cut -d' ' -f1 )
}

# guard_stamp_get <file> <key> - the ONE stamp reader. A missing file, or a missing key, reads empty.
guard_stamp_get() {
    [ -f "$1" ] && { sed -n "s/^$2=//p" "$1" | head -1; } || true
}

# guard_decide <fresh:yes|no> <force:yes|no> <stamp-file>... -- <key>=<value>...
#
# Echoes `<action> <reason>`, where <action> is reconfigure|wipe|skip. The rules, in order:
#
#   1. fresh=yes (no configure cache built yet)      -> reconfigure first-build
#   2. a wipe-class key differs from the stamp       -> wipe toolchain-or-config-changed
#   3. force=yes (the caller asked for a configure)  -> reconfigure forced
#   4. a source-class key differs from the stamp     -> reconfigure source-changed
#   5. otherwise                                     -> skip up-to-date
#
# `wipe` means both: wipe the object directory, then configure.
guard_decide() {
    local fresh="$1" force="$2"; shift 2
    local -a stamps=()
    while [ $# -gt 0 ] && [ "$1" != "--" ]; do stamps+=("$1"); shift; done
    [ "${1:-}" = "--" ] && shift

    if [ "$fresh" = yes ]; then printf 'reconfigure first-build\n'; return 0; fi

    local kv key val s prev
    for kv in "$@"; do
        key="${kv%%=*}"; val="${kv#*=}"
        case " $GUARD_WIPE_KEYS " in
            *" $key "*)
                prev=""
                for s in "${stamps[@]}"; do
                    prev="$(guard_stamp_get "$s" "$key")"
                    [ -n "$prev" ] && break
                done
                [ "$val" = "$prev" ] || { printf 'wipe toolchain-or-config-changed\n'; return 0; }
                ;;
        esac
    done

    if [ "$force" = yes ]; then printf 'reconfigure forced\n'; return 0; fi

    for kv in "$@"; do
        key="${kv%%=*}"; val="${kv#*=}"
        case " $GUARD_SOURCE_KEYS " in
            *" $key "*)
                prev=""
                for s in "${stamps[@]}"; do
                    prev="$(guard_stamp_get "$s" "$key")"
                    [ -n "$prev" ] && break
                done
                [ "$val" = "$prev" ] || { printf 'reconfigure source-changed\n'; return 0; }
                ;;
        esac
    done

    printf 'skip up-to-date\n'
}
