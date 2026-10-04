#!/usr/bin/env bash
#
# Build the stefalwow (TrinityCore + FollowshipBots fork) worldserver/bnetserver
# image: stefalwow-worldserver:local
#
# One command, idempotent. The fork source (third-party-cores/stefalwow) is
# rsynced into a temporary staging tree without `sql/` (4.2 GB of TDB SQL, not
# needed to build binaries) and `.git/` (1.2 GB), then used as the docker build
# context so only ~70 MB is sent to the daemon.
#
# Usage:
#   tools/build-stefalwow.sh [extra docker build args...]
#
#   tools/build-stefalwow.sh --no-cache        # full rebuild
#   tools/build-stefalwow.sh --progress=plain  # CI-friendly logs
#
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${REPO_ROOT}/third-party-cores/stefalwow"
DOCKERFILE="${REPO_ROOT}/docker/Dockerfile.stefalwow"
IMAGE_TAG="stefalwow-worldserver:local"

if [[ ! -d "${SRC_DIR}" ]]; then
    echo "error: fork source not found at ${SRC_DIR}" >&2
    exit 1
fi
if [[ ! -f "${DOCKERFILE}" ]]; then
    echo "error: Dockerfile not found at ${DOCKERFILE}" >&2
    exit 1
fi

echo "==> stefalwow source: ${SRC_DIR} ($(git -C "${SRC_DIR}" rev-parse --short=12 HEAD 2>/dev/null || echo 'no-git'))"

STAGE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/stefalwow-build.XXXXXX")"
trap 'rm -rf "${STAGE_DIR}"' EXIT

mkdir -p "${STAGE_DIR}/src"
# --delete on a fresh dir is a no-op; -a preserves the tree verbatim.
rsync -a --delete \
    --exclude='.git' \
    --exclude='sql' \
    "${SRC_DIR}/" "${STAGE_DIR}/src/"

echo "==> staged build context: $(du -sh "${STAGE_DIR}/src" | cut -f1)"
echo "==> building ${IMAGE_TAG}"

start_ts=$(date +%s)
DOCKER_BUILDKIT=1 docker build \
    -f "${DOCKERFILE}" \
    -t "${IMAGE_TAG}" \
    "$@" \
    "${STAGE_DIR}/src"
end_ts=$(date +%s)

echo "==> built ${IMAGE_TAG} in $((end_ts - start_ts))s"
docker images --format '{{.Repository}}:{{.Tag}}  {{.ID}}  {{.Size}}' "${IMAGE_TAG}"
