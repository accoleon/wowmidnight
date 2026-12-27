# shellcheck shell=bash
#
# cmake-common.sh - the ONE definition of how TrinityCore is configured here.
#
# Sourced (bash), never executed. Two callers, so a flag cannot drift between
# them:
#
#   * docker/Dockerfile.trinitycore - the release/packaging build: the file is
#     COPYed into the builder and trinity_cmake_configure() runs there.
#   * dev-loop.sh - the incremental development build: it sources this file on
#     the host and passes trinity_cmake_args() to `docker exec` unchanged, so the
#     builder container configures with the same argv the image would.
#
# The distinction that matters for cost is *not* the flags but the build
# directory: the dev loop keeps /build (a named volume) and only recompiles what
# changed, while the image build configures a fresh tree and re-invokes every
# translation unit - what makes that affordable is the content-keyed ccache
# (TRINITY_CCACHE_* below, ccache mount / volume in both paths).
#
# Inputs are environment variables, all optional:
#   TRINITY_BUILD_TYPE      Release (default) | RelWithDebInfo | Debug
#   TRINITY_BUILD_TESTING   0 (default) | 1
#   TRINITY_USE_CCACHE      1 (default) | 0
#   TRINITY_PCH_FLAGS       output of trinity_pch_flags for the compiler in use
#   TRINITY_BUILD_RPATH     non-empty => also add -DCMAKE_BUILD_RPATH (the dev
#                           loop deploys build-tree binaries, which need it; the
#                           image only ships installed ones)
#   TRINITY_INSTALL_PREFIX  bin/check_install (default)
#   TRINITY_LINKER          empty (default) | mold | lld -> -fuse-ld=<name> for executables and
#                           shared libraries. The environment must provide the linker; asserting it
#                           is wrong fails the link, which is why the callers probe for the binary.
#   TRINITY_EXTRA_CMAKE_ARGS  extra argv, word-split (nothing sets it today)

# ccache configuration. The image build exports the sloppiness as ENV and checks
# it against this value; the dev loop puts both on its builder container. They
# must be identical or the two ccaches behave differently on PCH compiles.
# shellcheck disable=SC2034  # read by the scripts that source this file
TRINITY_CCACHE_SLOPPINESS="pch_defines,time_macros"
TRINITY_CCACHE_MAXSIZE="100G"
# Installed binaries resolve libtrinity-core.so and libopenssl_ed25519.so out of
# the install prefix; $ORIGIN is literal here and expanded by the loader.
# shellcheck disable=SC2016  # $ORIGIN is for the loader, not the shell
TRINITY_INSTALL_RPATH='$ORIGIN/../lib'

# trinity_pch_flags "<compiler --version output>" - PCH reproducibility flags.
# Clang bakes every input file's mtime/inode into the PCH, so two checkouts of
# the same headers produce different PCH bytes and a shared ccache can never hit
# the ~74% of objects that include it (measured 2026-09-29: identical inputs, PCH
# md5 117,389,888 vs 117,389,912 bytes; lifetime hit rate 6.96%).
# -fno-pch-timestamp makes the PCH reproducible. It is a -cc1 option, so it needs
# -Xclang. GCC has no equivalent and needs no flag.
trinity_pch_flags() {
    case "${1:-}" in
        *clang*|*Clang*) printf -- '-Xclang -fno-pch-timestamp' ;;
        *) printf '' ;;
    esac
}

# trinity_cmake_args - the full configure argv, one argument per line.
trinity_cmake_args() {
    local build_type="${TRINITY_BUILD_TYPE:-Release}"
    local testing="${TRINITY_BUILD_TESTING:-0}"
    local use_ccache="${TRINITY_USE_CCACHE:-1}"
    local prefix="${TRINITY_INSTALL_PREFIX:-bin/check_install}"

    printf '%s\n' \
        -DWITH_WARNINGS=1 \
        -DWITH_WARNINGS_AS_ERRORS=1 \
        -DWITH_COREDEBUG=0 \
        -DUSE_COREPCH=1 \
        -DUSE_SCRIPTPCH=1 \
        -DTOOLS=1 \
        -DSCRIPTS=static \
        -DSERVERS=1 \
        -DNOJEM=0 \
        "-DBUILD_TESTING=$testing" \
        "-DCMAKE_BUILD_TYPE=$build_type" \
        "-DCMAKE_CXX_FLAGS=${TRINITY_PCH_FLAGS:-}" \
        "-DCMAKE_INSTALL_PREFIX=$prefix" \
        "-DCMAKE_INSTALL_RPATH=$TRINITY_INSTALL_RPATH"

    if [ "$use_ccache" = "1" ]; then
        printf '%s\n' \
            -DCMAKE_C_COMPILER_LAUNCHER=ccache \
            -DCMAKE_CXX_COMPILER_LAUNCHER=ccache
    fi

    if [ -n "${TRINITY_BUILD_RPATH:-}" ]; then
        printf '%s\n' "-DCMAKE_BUILD_RPATH=$TRINITY_INSTALL_RPATH"
    fi

    # The linker (TRINITY_LINKER=mold). It is an environment property, not a flag this file may
    # assume: the builder base image ships binutils' bfd only, so `docker/Dockerfile.builder` adds
    # mold and the two callers say so - dev-loop.sh probes for `ld.mold` then `ld.lld` in the
    # container (an older builder image keeps linking with bfd instead of failing on an unknown
    # linker name), and the image path sets the variable right after its FROM. Linking is the largest
    # single step of a one-TU dev cycle after the boot gate (2.44 s of 16.6 s under bfd, measured
    # 2026-10-01; mold links worldserver in 0.087 s vs lld's 0.180 s, measured 2026-10-03).
    if [ -n "${TRINITY_LINKER:-}" ]; then
        printf '%s\n' \
            "-DCMAKE_EXE_LINKER_FLAGS=-fuse-ld=$TRINITY_LINKER" \
            "-DCMAKE_SHARED_LINKER_FLAGS=-fuse-ld=$TRINITY_LINKER"
    fi

    if [ -n "${TRINITY_EXTRA_CMAKE_ARGS:-}" ]; then
        # shellcheck disable=SC2086  # deliberate word splitting
        printf '%s\n' ${TRINITY_EXTRA_CMAKE_ARGS}
    fi
}

# trinity_cmake_configure <src> <build> [extra ...] - configure in place.
trinity_cmake_configure() {
    local src="$1" build="$2"
    shift 2
    local -a args=()
    mapfile -t args < <(trinity_cmake_args)
    cmake -S "$src" -B "$build" "${args[@]}" "$@"
}

# trinity_cmake_args_sha256 - fingerprint of the effective configure argv, i.e.
# the "config identity" recorded in an image's BUILD-IDENTITY. Two builds with
# the same value compiled with the same flags.
trinity_cmake_args_sha256() {
    trinity_cmake_args | sha256sum | awk '{ print $1 }'
}
