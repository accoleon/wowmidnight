# syntax=docker/dockerfile:1
#
# The builder base image with a fast linker.
#
# `trinitycore/circle-ci:debian-13-builder` (upstream CircleCI's Debian 13 image) ships binutils only:
# `ld.bfd`, no `ld.lld`, `ld.gold` or `mold` (checked 2026-10-01). Linking is the largest single step
# of a one-translation-unit dev cycle after the boot gate (2.44 s of a 16.6 s cycle under bfd), so
# both build paths link with mold: `tools/build/cmake-common.sh` reads `TRINITY_LINKER` and adds
# `-fuse-ld=mold`, and this image provides the binary (dev-loop.sh probes for it, so an older builder
# image keeps linking with bfd instead of failing).
#
# mold over lld, measured 2026-10-03 on the live dev-loop objects (same link command, 3 runs each,
# page cache warm; `docs/history/mold-linker-2026-10-03.md`):
#   worldserver  wall 0.087 s vs 0.180 s   peak RSS 434 vs 383 MiB
#   bnetserver   wall 0.035 s vs 0.044 s   peak RSS 169 vs 121 MiB
# (mold's RSS is the `-Wl,--no-fork` arm: its default `--fork` makes `time` report the parent's
# constant ~72 MiB instead of the link's real peak.) The linked binaries run (`--version` reports the
# same revision); mold's output is ~4% larger (worldserver 51.0 -> 53.0 MB).
#
# Build it once, and again after a change to the base:
#   docker build -f docker/Dockerfile.builder -t trinitycore/circle-ci:debian-13-builder-mold .
#
# Consumed by docker/Dockerfile.trinitycore (`FROM`) and by dev-loop.sh (`BUILDER_IMAGE`).
FROM trinitycore/circle-ci:debian-13-builder

# The base image's default user is `circleci` (uid 1001); apt needs root, and the last USER puts the
# default back so everything downstream (Dockerfile.trinitycore's --chown, the dev-loop's mounts)
# keeps the identity it expects.
USER root
# The base image also carries /etc/apt/sources.list.d/mysql.list (repo.mysql.com), whose signing key
# expired 2025-10-22: a plain `apt-get update` there exits 100 with "not signed" and takes the whole
# update down with it (found building this image, 2026-10-01). The file is moved aside for the install
# and moved back, so the image's apt state is exactly the base's plus mold - a later stage that wants
# that repository sees it unchanged.
RUN mv /etc/apt/sources.list.d/mysql.list /tmp/mysql.list.off \
 && apt-get update \
 && apt-get install -y --no-install-recommends mold \
 && rm -rf /var/lib/apt/lists/* \
 && mv /tmp/mysql.list.off /etc/apt/sources.list.d/mysql.list
USER circleci
