#!/usr/bin/env bash
# Extract client data (dbc/db2, maps, vmaps, cameras, gt) from the WoW 12.x client - idempotently.
# The client is a writable btrfs reflink (CoW) copy at ./client because CascLib
# opens .build.info with O_RDWR and fails on a read-only bind mount.
#
# Usage:
#   ./extract-client-data.sh [--image IMG] [--no-snapshot] [--no-dedupe] [--force] [--stop-live] [--dry-run]
#
#   --image IMG    extractor image (default: IMAGE env, else the vanilla image of the client build,
#                  trinitycore/trinitycore:upstream-<build>, built by tools/selfupdate/vanilla-image.sh
#                  when missing or not origin/master; the framework :local image is the OLD core
#                  after a core update, so it is never the default)
#   --snapshot     (default) reflink-copy data/ to data.pre-<old build> before writing (kept when it
#                  already exists, so a re-run never overwrites the rollback copy); --no-snapshot
#   --dedupe       (default) after extraction `jdupes -B -r data data.pre-<old>` (reflink-dedupe the
#                  files the new extraction left identical) and report the filesystem delta; --no-dedupe
#   --force        extract even when data/BUILD already equals the client build (also re-runs stages)
#   --stop-live    stop wowmidnight-worldserver if it mounts data/ (default: refuse while any
#                  container mounts it)
#   --dry-run      print the plan (one ok/skip/do line) and change nothing
#
# Stamp: data/BUILD, `key=value` lines (build=70391 is the one that matters; a bare number also
# reads). Written on success; it is what makes a re-run print `skip: data/ already extracted for
# build N`. By hand: `printf 'build=70391\n' > data/BUILD`. Per-stage stamps data/.stage.<build>.<n>
# let a re-run after a failure resume at the stage that did not finish.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# log/info/die and the shared calls: tools/stack/lib.sh (one definition, shared with stack.sh).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
CLIENT="$(tree_path "$ROOT" client)"
DATA="$(tree_path "$ROOT" data)"
THREADS="$(nproc)"
LIVE_WORLD="${SRC_WORLD_CONTAINER:-wowmidnight-worldserver}"

# Argument guard: without it an unrecognized flag (including `--help`) would silently launch the
# whole 4-stage extraction (~30+ min) against the shared data/ tree.
IMAGE="${IMAGE:-}" SNAPSHOT=1 DEDUPE=1 FORCE=0 STOP_LIVE=0 DRY=0
while [ $# -gt 0 ]; do
    case "$1" in
        -h|--help) usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        --image) IMAGE="${2:?--image needs a tag}"; shift ;;
        --snapshot) SNAPSHOT=1 ;;
        --no-snapshot) SNAPSHOT=0 ;;
        --dedupe) DEDUPE=1 ;;
        --no-dedupe) DEDUPE=0 ;;
        --force) FORCE=1 ;;
        --stop-live) STOP_LIVE=1 ;;
        --dry-run|-n) DRY=1 ;;
        *) die "unknown argument: $1 (try --help)" ;;
    esac; shift
done

BUILD="$(client_build "$CLIENT")"
case "$BUILD" in ''|'?') die "no client build: $CLIENT/.build.info missing (run ./update-client.sh)" ;; esac
OLD_BUILD="$(stamp_get "$DATA/BUILD" build)"
if [ "$FORCE" = 0 ] && [ "$OLD_BUILD" = "$BUILD" ]; then
    echo "skip: data/ already extracted for build $BUILD"
    exit 0
fi
DEFAULT_IMAGE=0
[ -n "$IMAGE" ] || { DEFAULT_IMAGE=1; IMAGE="$("$ROOT/tools/selfupdate/vanilla-image.sh" --build "$BUILD" --print-tag)"; }
DATA_REAL="$(realpath "$DATA" 2>/dev/null || echo "$DATA")"
PRE="${DATA_REAL}.pre-${OLD_BUILD:-unstamped}"

# The containers that mount data/ (by the checkout path or the real path behind it).
data_mounters() {
    local c m
    for c in $(docker ps -q 2>/dev/null); do
        for m in $(docker inspect -f '{{range .Mounts}}{{.Source}} {{end}}' "$c" 2>/dev/null); do
            case "$m" in "$DATA"|"$DATA_REAL"|"$DATA"/*|"$DATA_REAL"/*)
                docker inspect -f '{{.Name}}' "$c" | sed 's|^/||'; break ;; esac
        done
    done
}

if [ "$DRY" = 1 ]; then
    echo "do: extract data/ build ${OLD_BUILD:-none} -> $BUILD with $IMAGE (snapshot=$SNAPSHOT -> $(basename "$PRE"), dedupe=$DEDUPE)"
    exit 0
fi

# Ensure the default extractor image exists and is current; an explicit --image/IMAGE is used as given.
if [ "$DEFAULT_IMAGE" = 1 ]; then "$ROOT/tools/selfupdate/vanilla-image.sh" --build "$BUILD"; fi
image_exists "$IMAGE" \
  || die "Docker image '$IMAGE' not found. Build it first with ./build-trinitycore.sh"

mounters="$(data_mounters || true)"
if [ -n "$mounters" ]; then
    if [ "$STOP_LIVE" = 1 ] && [ "$mounters" = "$LIVE_WORLD" ]; then
        log "Stopping $LIVE_WORLD (it mounts data/)"
        docker stop "$LIVE_WORLD" >/dev/null
    else
        die "container(s) mount data/: $(echo "$mounters" | tr '\n' ' ')- stop them, or pass --stop-live (stops $LIVE_WORLD only)"
    fi
fi

used() { df --output=used -B1 "$DATA_REAL" | tail -1; }
used_start="$(used)"
if [ "$SNAPSHOT" = 1 ] && [ -d "$DATA_REAL" ]; then
    if [ -e "$PRE" ]; then
        info "snapshot $PRE already exists - kept as the rollback copy"
    else
        log "Snapshot: reflink data/ -> $(basename "$PRE")"
        # -RH --preserve=all --reflink=always, never cp -a (the source may be a symlink; docs/traps.md)
        cp -RH --preserve=all --reflink=always "$DATA_REAL" "$PRE.tmp.$$" \
            || { rm -rf "$PRE.tmp.$$"; die "reflink snapshot failed (is data/ on btrfs?)"; }
        mv -T "$PRE.tmp.$$" "$PRE"
    fi
fi
mkdir -p "$DATA"

stage_done() { [ "$FORCE" = 0 ] && [ -e "$DATA/.stage.$BUILD.$1" ]; }
stage_mark() { : > "$DATA/.stage.$BUILD.$1"; }
# A stage stamp of another build is stale; this build's stamps let a re-run resume after a failure.
find "$DATA" -maxdepth 1 -name '.stage.*' ! -name ".stage.$BUILD.*" -delete
[ "$FORCE" = 0 ] || find "$DATA" -maxdepth 1 -name '.stage.*' -delete

run_stage() { # run_stage <n> <label> <docker run args...> - skipped when this build's stamp exists
    local n="$1" label="$2"; shift 2
    if stage_done "$n"; then echo "### stage $n/4 ($label): skip (stamp for build $BUILD)"; return; fi
    echo "### [$(date -Is)] Stage $n/4: $label ###"
    docker run --rm "$@"
    stage_mark "$n"
}

run_stage 1 "mapextractor (dbc + maps + cameras + gt)" --name wow-mapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint mapextractor \
  "$IMAGE" \
  -i /wowclient -o /trinity/data -e 15

if ! stage_done 2; then rm -rf "$DATA/Buildings"; fi
run_stage 2 "vmap4extractor" --name wow-vmapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4extractor \
  "$IMAGE" \
  -d /wowclient -p wow

if ! stage_done 3; then rm -rf "$DATA/vmaps"; fi
run_stage 3 "vmap4assembler" --name wow-vmapassembler \
  --user "$(id -u):$(id -g)" \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4assembler \
  "$IMAGE" \
  /trinity/data/Buildings /trinity/data/vmaps

if ! stage_done 4; then rm -rf "$DATA/mmaps"; fi
run_stage 4 "mmaps_generator (long)" --name wow-mmapgen \
  --user "$(id -u):$(id -g)" \
  -v "$DATA":/trinity/data \
  -w /trinity/data \
  --entrypoint mmaps_generator \
  "$IMAGE" \
  --input /trinity/data --output /trinity/data --threads "$THREADS"

echo "### [$(date -Is)] Extraction complete ###"

# Reflink-dedupe the new outputs against the pre-extraction copy: the bulk of vmaps/mmaps/maps is
# byte-identical across a patch, so the snapshot then costs only the files that really changed.
if [ "$DEDUPE" = 1 ] && [ -d "$PRE" ]; then
    command -v jdupes >/dev/null || die "jdupes not installed (rerun with --no-dedupe, or install it)"
    log "Dedupe: jdupes -B -r $(basename "$DATA_REAL") $(basename "$PRE")"
    used_pre="$(used)"
    jdupes -B -r "$DATA_REAL" "$PRE" | tail -3 || true
    used_post="$(used)"
    info "fs used: start $(numfmt --to=iec "$used_start"), after extract $(numfmt --to=iec "$used_pre"), after dedupe $(numfmt --to=iec "$used_post")"
    info "dedupe reclaimed $(numfmt --to=iec -- "$((used_pre - used_post))"); net vs start $(numfmt --to=iec -- "$((used_post - used_start))")"
fi

{
    printf 'build=%s\n' "$BUILD"
    printf 'previous_build=%s\n' "${OLD_BUILD:-none}"
    printf 'extractor_image=%s\n' "$IMAGE"
    printf 'extractor_image_id=%s\n' "$(docker image inspect -f '{{.Id}}' "$IMAGE" | cut -c8-19)"
    printf 'extracted=%s\n' "$(date -Iseconds)"
    [ ! -d "$PRE" ] || printf 'snapshot=%s\n' "$PRE"
} > "$DATA/BUILD"
echo "ok: data/BUILD written (build=$BUILD)"
