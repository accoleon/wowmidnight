#!/usr/bin/env bash
# Extract client data (dbc/db2, maps, vmaps, cameras, gt) from the WoW 12.x client.
# The client is a writable btrfs reflink (CoW) copy at ./client because CascLib
# opens .build.info with O_RDWR and fails on a read-only bind mount.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# log/info/die and the shared calls: tools/stack/lib.sh (one definition, shared with stack.sh).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
CLIENT="$ROOT/client"
DATA="$ROOT/data"
# Locally built image (see ./build-trinitycore.sh). Set IMAGE to a Docker Hub tag
# (e.g. trinitycore/trinitycore:master) to use a pulled image instead.
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
THREADS="$(nproc)"

# Argument guard: this script takes no arguments, and without this an unrecognized flag (including
# `--help`) silently launches the whole 4-stage extraction (~30+ min) against the shared data/ tree.
case "${1:-}" in
    -h|--help) usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
    "") ;;
    *) die "unknown argument: $1 (this script takes none; try --help)" ;;
esac

image_exists "$IMAGE" \
  || die "Docker image '$IMAGE' not found. Build it first with ./build-trinitycore.sh"

echo "### [$(date -Is)] Stage 1/4: mapextractor (dbc + maps + cameras + gt) ###"
docker run --rm --name wow-mapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint mapextractor \
  "$IMAGE" \
  -i /wowclient -o /trinity/data -e 15

echo "### [$(date -Is)] Stage 2/4: vmap4extractor ###"
rm -rf "$DATA/Buildings"
docker run --rm --name wow-vmapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4extractor \
  "$IMAGE" \
  -d /wowclient -p wow

echo "### [$(date -Is)] Stage 3/4: vmap4assembler ###"
rm -rf "$DATA/vmaps"
docker run --rm --name wow-vmapassembler \
  --user "$(id -u):$(id -g)" \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4assembler \
  "$IMAGE" \
  /trinity/data/Buildings /trinity/data/vmaps

echo "### [$(date -Is)] Stage 4/4: mmaps_generator (long) ###"
rm -rf "$DATA/mmaps"
docker run --rm --name wow-mmapgen \
  --user "$(id -u):$(id -g)" \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint mmaps_generator \
  "$IMAGE" \
  --input /trinity/data --output /trinity/data --threads "$THREADS"

echo "### [$(date -Is)] Extraction complete ###"
