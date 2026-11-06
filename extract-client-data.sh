#!/usr/bin/env bash
# Extract client data (dbc/db2, maps, vmaps, cameras, gt) from the WoW 12.x client - idempotently.
# The client is a writable btrfs reflink (CoW) copy at ./client because CascLib
# opens .build.info with O_RDWR and fails on a read-only bind mount.
#
# Usage:
#   ./extract-client-data.sh [--image IMG] [--no-snapshot] [--no-dedupe] [--force|--resume] [--full]
#                            [--skip-layout-gate] [--stop-live] [--dry-run]
#
#   --image IMG    extractor image (default: IMAGE env, else the extract image of the client build,
#                  trinitycore/trinitycore:extract-<build> = upstream + the fast tools, built by
#                  tools/selfupdate/vanilla-image.sh when missing or stale; the framework :local image
#                  is the OLD core after a core update, so it is never the default). Tools used when
#                  the image has them: mapextractor_fast -t 8 (stage 1), mmaps_generator_fast
#                  --incremental (stage 4); otherwise the stock mapextractor / mmaps_generator
#   --full         stage 4 builds every mmap tile (no --incremental); a sidecar is still written
#   --skip-layout-gate  stamp even when a data/dbc/enUS DB2 layout does not match the wowdb2 tables
#   --snapshot     (default) reflink-copy data/ to data.pre-<old build> before writing (kept when it
#                  already exists, so a re-run never overwrites the rollback copy); --no-snapshot
#   --dedupe       (default) after extraction `jdupes -B -r data data.pre-<old>` (reflink-dedupe the
#                  files the new extraction left identical) and report the filesystem delta; --no-dedupe
#   --force        extract even when data/BUILD already equals the client build (also re-runs stages,
#                  and removes a stale data.new left by a failed run)
#   --resume       keep a stale data.new from a failed run and skip its finished stages (stamped for
#                  this build) - the re-run after fixing a layout-gate failure
#   --stop-live    stop wowmidnight-worldserver if it mounts data/ (default: refuse while any
#                  container mounts it; checked at the start and again right before the swap)
#   --dry-run      print the plan (one ok/skip/do line, names the data.new staging) and change nothing
#
# Staging (item 534, 2026-10-15): every stage and the layout gate run against data.new, a sibling reflink
# copy of data/ (so the incremental mmaps still reuse tiles); data/ itself is never written. Only when
# the gate passed and data.new/BUILD is stamped does the script swap: data -> data.old.<pid>,
# data.new -> data (mv -T, same filesystem), then data.old.<pid> is removed (data.pre-<old build>
# stays the rollback). On any failure data/ is untouched and data.new stays for inspection; a stale
# data.new makes the next run refuse unless --force (which removes it). Containers mount data/ by
# path, so the swap needs no mounter (same refusal / --stop-live as before, re-checked at the swap).
#
# Versioned layout (tools/versions/versions): when data/ is a link to data-<build>, the current
# data-<old> is the rollback copy and the incremental/dedupe base (no data.pre-* snapshot); the stages
# write data-<build>.new, which is renamed data-<build> and the link flipped. A build whose
# data-<build> already carries its BUILD stamp (taken again after a rollback) is only re-pointed.
#
# Stage 1 first removes dbc/, gt/, cameras/ (upstream map_extractor never overwrites existing files
# there; they are in the reflink snapshot). Stage 4 `--incremental` reads the pre-extract snapshot
# data.pre-<old build> (its mmaps/.inputs.tsv sidecar) and reuses every tile whose input digest is
# unchanged - the digest covers .map + neighbours, .vmtile/.vmo, Map.db2/LiquidType rows and parent
# maps (item 535 G9), so the "regenerate changed maps" rule of item 534 is the digest's job. Every run
# writes a fresh sidecar (--write-inputs). No sidecar in the snapshot (or no snapshot) = a full build.
# After stage 1 a DB2 layout gate (dev-tools/wowdb2 check against data/dbc/enUS) must pass before
# data/BUILD is written; regenerate wowdb2 tables first after a core update (gen_tables.py).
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
IMAGE="${IMAGE:-}" SNAPSHOT=1 DEDUPE=1 FORCE=0 RESUME=0 STOP_LIVE=0 DRY=0 FULL=0 GATE=1
WOWDB2="${WOWDB2:-$ROOT/dev-tools/wowdb2/bin/wowdb2}"
MAPEX_THREADS="${MAPEX_THREADS:-8}"
while [ $# -gt 0 ]; do
    case "$1" in
        -h|--help) usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
        --image) IMAGE="${2:?--image needs a tag}"; shift ;;
        --snapshot) SNAPSHOT=1 ;;
        --no-snapshot) SNAPSHOT=0 ;;
        --dedupe) DEDUPE=1 ;;
        --no-dedupe) DEDUPE=0 ;;
        --force) FORCE=1 ;;
        --resume) RESUME=1 ;;
        --full) FULL=1 ;;
        --skip-layout-gate) GATE=0 ;;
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
VLINK="$(version_link "$DATA")"
if [ -n "$VLINK" ]; then
    # Versioned (tools/versions/versions): data/ links to data-<build>. The current data-<old> is kept
    # as it is - it is the rollback copy, the incremental mmaps base and the dedupe partner - so no
    # snapshot copy is taken; the new build is staged as data-<build>.new, renamed data-<build>, and
    # the link flips to it.
    PRE="$DATA_REAL" TARGET="$(dirname "$DATA_REAL")/data-$BUILD" SNAPSHOT=0
    if [ "$FORCE" = 0 ] && [ "$TARGET" != "$DATA_REAL" ] && [ "$(stamp_get "$TARGET/BUILD" build)" = "$BUILD" ]; then
        # a build extracted before (rolled back from, now taken again): re-point, nothing to extract
        if [ "$DRY" = 1 ]; then echo "do: re-point data/ -> data-$BUILD (already extracted for build $BUILD)"; exit 0; fi
        flip_link "$VLINK" "data-$BUILD"
        echo "ok: data/ -> data-$BUILD (already extracted for build $BUILD; the next container start mounts it)"
        exit 0
    fi
else
    PRE="${DATA_REAL}.pre-${OLD_BUILD:-unstamped}" TARGET="$DATA_REAL"
fi
W="${TARGET}.new"   # the staging tree: every stage writes here, never into data/
REFLINK="${EXTRACT_REFLINK:-always}"   # test seam: --reflink=always needs btrfs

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
    # Predict from what the snapshot WILL contain: the one taken now is a copy of data/ (so its sidecar is
    # data/mmaps/.inputs.tsv); an existing snapshot is kept as is (its own sidecar).
    prev_from="$(basename "$PRE")" prev_sidecar="$PRE/mmaps/.inputs.tsv"
    if [ ! -e "$PRE" ] && [ "$SNAPSHOT" = 1 ] && [ -d "$DATA_REAL" ]; then
        prev_sidecar="$DATA_REAL/mmaps/.inputs.tsv"; prev_from="$(basename "$PRE") (snapshot of data/)"
    fi
    mm="incremental from $prev_from"
    if [ "$FULL" = 1 ]; then mm="full"
    elif [ ! -f "$prev_sidecar" ]; then mm="full (no ${prev_from%% *}/mmaps/.inputs.tsv)"; fi
    stale=""; [ ! -e "$W" ] || stale=" [stale $(basename "$W") exists: $( [ "$RESUME" = 1 ] && echo "resumes its finished stages" || echo "REFUSES - --resume keeps it, --force drops it")]"
    into="$( [ -n "$VLINK" ] && echo "versioned: keep $(basename "$PRE"), link -> $(basename "$TARGET")" || echo "snapshot=$SNAPSHOT -> $(basename "$PRE")")"
    echo "do: extract data/ build ${OLD_BUILD:-none} -> $BUILD with $IMAGE ($into, dedupe=$DEDUPE, mmaps=$mm, layout-gate=$GATE; stage into $(basename "$W"), swap into data/ only after the gate + BUILD stamp)$stale"
    exit 0
fi

# A data.new left by a failed run is evidence, not scratch: refuse unless --resume keeps it (its stage
# stamps skip the finished stages, e.g. after a layout-gate failure fixed with gen_tables.py) or
# --force drops it.
[ "$FORCE" = 0 ] || [ "$RESUME" = 0 ] || die "--force and --resume contradict (--force re-runs every stage)"
KEPT=0
if [ -e "$W" ]; then
    if [ "$RESUME" = 1 ]; then
        log "--resume: continuing in $(basename "$W") (stages stamped for build $BUILD are skipped)"
        KEPT=1
    else
        [ "$FORCE" = 1 ] || die "stale staging tree $W from a failed run (data/ is untouched) - inspect it, then --resume (keep its finished stages), remove it, or pass --force"
        log "--force: removing stale $(basename "$W")"
        rm -rf -- "$W"
    fi
fi

# Ensure the default extractor image exists and is current; an explicit --image/IMAGE is used as given.
if [ "$DEFAULT_IMAGE" = 1 ]; then "$ROOT/tools/selfupdate/vanilla-image.sh" --build "$BUILD"; fi
image_exists "$IMAGE" \
  || die "Docker image '$IMAGE' not found. Build it first (tools/selfupdate/vanilla-image.sh, or ./build-trinitycore.sh)"
# The fast tools are used when the image carries them (the extract image does; upstream-<build> does not).
image_has() { docker run --rm --entrypoint sh "$IMAGE" -c "command -v $1" >/dev/null 2>&1; }
MAPEX=mapextractor MAPEX_ARGS=()
if image_has mapextractor_fast; then MAPEX=mapextractor_fast MAPEX_ARGS=(-t "$MAPEX_THREADS"); fi
MMGEN=mmaps_generator
image_has mmaps_generator_fast && MMGEN=mmaps_generator_fast
info "extractor tools: $MAPEX ${MAPEX_ARGS[*]:-} / $MMGEN"

mounters="$(data_mounters || true)"
if [ -n "$mounters" ]; then
    if [ "$STOP_LIVE" = 1 ] && [ "$mounters" = "$LIVE_WORLD" ]; then
        log "Stopping $LIVE_WORLD (it mounts data/)"
        docker stop "$LIVE_WORLD" >/dev/null
        "$ROOT/tools/hooks/statusline-refresh.sh" >/dev/null 2>&1 || true # live:down on the status line now (item 539)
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
        cp -RH --preserve=all --reflink="$REFLINK" "$DATA_REAL" "$PRE.tmp.$$" \
            || { rm -rf "$PRE.tmp.$$"; die "reflink snapshot failed (is data/ on btrfs?)"; }
        mv -T "$PRE.tmp.$$" "$PRE"
    fi
fi
# The staging tree: a reflink copy of data/ (incremental tiles and untouched stores stay shared extents).
if [ "$KEPT" = 1 ]; then
    :
elif [ -d "$DATA_REAL" ]; then
    log "Staging: reflink data/ -> $(basename "$W")"
    cp -RH --preserve=all --reflink="$REFLINK" "$DATA_REAL" "$W.tmp.$$" \
        || { rm -rf "$W.tmp.$$"; die "reflink staging copy failed (is data/ on btrfs?); data/ untouched"; }
    mv -T "$W.tmp.$$" "$W"
else
    mkdir -p "$W"
fi
on_fail() { [ "$?" = 0 ] || echo "FAILED: data/ is untouched; the partial extraction is in $W (re-run with --force to drop it and start over)" >&2; }
trap on_fail EXIT

stage_done() { [ "$FORCE" = 0 ] && [ -e "$W/.stage.$BUILD.$1" ]; }
stage_mark() { : > "$W/.stage.$BUILD.$1"; }
# A stage stamp of another build is stale; this build's stamps let a re-run resume after a failure.
find "$W" -maxdepth 1 -name '.stage.*' ! -name ".stage.$BUILD.*" -delete
[ "$FORCE" = 0 ] || find "$W" -maxdepth 1 -name '.stage.*' -delete

run_stage() { # run_stage <n> <label> <docker run args...> - skipped when this build's stamp exists
    local n="$1" label="$2"; shift 2
    if stage_done "$n"; then echo "### stage $n/4 ($label): skip (stamp for build $BUILD)"; return; fi
    echo "### [$(date -Is)] Stage $n/4: $label ###"
    if [ -n "${STAGE_LOG:-}" ]; then   # keep the tool's output (stage 4: the incremental reuse counts)
        docker run --rm "$@" 2>&1 | tee "$STAGE_LOG"
        [ "${PIPESTATUS[0]}" = 0 ] || die "stage $n ($label) failed (log: $STAGE_LOG)"
    else
        docker run --rm "$@"
    fi
    stage_mark "$n"
}

# Upstream map_extractor never overwrites an existing dbc/gt/camera file (534 gap 10): clear them (the
# reflink snapshot keeps the old ones) so a patched DB2 cannot survive the run.
if ! stage_done 1; then rm -rf "$W/dbc" "$W/gt" "$W/cameras"; fi
run_stage 1 "$MAPEX (dbc + maps + cameras + gt)" --name wow-mapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$W":/trinity/data \
  -w /trinity/data \
  --entrypoint "$MAPEX" \
  "$IMAGE" \
  "${MAPEX_ARGS[@]}" -i /wowclient -o /trinity/data -e 15

# DB2 layout gate (534 gap 10): every extracted DB2 must match the layout hash/field count the wowdb2
# tables (generated from the framework's DB2Metadata.h) expect. wowdb2 covers the tables it has layouts
# for (not every store the core loads); a table outside its list is not checked. Runs on every
# invocation (not stage-stamped), so a refused run is retried after regenerating the tables.
if [ "$GATE" = 1 ]; then
    log "Layout gate: wowdb2 check over $(basename "$W")/dbc/enUS"
    gate_out="$("$WOWDB2" --dbc "$W/dbc/enUS" check 2>&1)" && gate_rc=0 || gate_rc=$?
    gate_fail="$(printf '%s\n' "$gate_out" | grep -E ' FAIL ' || true)"
    if [ "$gate_rc" != 0 ] || [ -n "$gate_fail" ]; then
        printf '%s\n' "${gate_fail:-$gate_out}" >&2
        die "DB2 layout gate failed (rc=$gate_rc): data/ NOT swapped, BUILD not written. After a core update run: python3 dev-tools/wowdb2/gen_tables.py (needs the rebased DB2Metadata.h), then re-run with --resume (keeps the finished stages); --skip-layout-gate overrides"
    fi
    GATE_TABLES="$(printf '%s\n' "$gate_out" | grep -c ' ok ' || true)"
    info "layout gate: $GATE_TABLES tables ok"
else GATE_TABLES=skipped; fi

if ! stage_done 2; then rm -rf "$W/Buildings"; fi
run_stage 2 "vmap4extractor" --name wow-vmapextractor \
  --user "$(id -u):$(id -g)" \
  -v "$CLIENT":/wowclient \
  -v "$W":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4extractor \
  "$IMAGE" \
  -d /wowclient -p wow

if ! stage_done 3; then rm -rf "$W/vmaps"; fi
run_stage 3 "vmap4assembler" --name wow-vmapassembler \
  --user "$(id -u):$(id -g)" \
  -v "$W":/trinity/data \
  -w /trinity/data \
  --entrypoint vmap4assembler \
  "$IMAGE" \
  /trinity/data/Buildings /trinity/data/vmaps

if ! stage_done 4; then rm -rf "$W/mmaps"; fi
# Stage 4: the fast generator reuses unchanged tiles from the pre-extract snapshot (mounted read-only)
# and always leaves mmaps/.inputs.tsv; --full or a missing sidecar builds everything.
MM_ARGS=() MM_MOUNT=() MM_MODE=stock
if [ "$MMGEN" = mmaps_generator_fast ]; then
    MM_MODE=full MM_ARGS=(--write-inputs)
    if [ "$FULL" = 0 ] && [ -d "$PRE" ] && [ -f "$PRE/mmaps/.inputs.tsv" ]; then
        MM_MODE=incremental
        MM_MOUNT=(-v "$PRE":/trinity/prev:ro)
        MM_ARGS=(--incremental /trinity/prev)
    fi
fi
info "stage 4: $MMGEN mode=$MM_MODE$([ "$MM_MODE" = incremental ] && echo " prev=$(basename "$PRE")")"
STAGE_LOG="$W/.stage.$BUILD.4.log"
run_stage 4 "$MMGEN ($MM_MODE; long unless incremental)" --name wow-mmapgen \
  --user "$(id -u):$(id -g)" \
  -v "$W":/trinity/data \
  "${MM_MOUNT[@]}" \
  -w /trinity/data \
  --entrypoint "$MMGEN" \
  "$IMAGE" \
  --input /trinity/data --output /trinity/data --threads "$THREADS" "${MM_ARGS[@]}"
STAGE_LOG=""

echo "### [$(date -Is)] Extraction complete ###"

# Reflink-dedupe the new outputs against the pre-extraction copy: the bulk of vmaps/mmaps/maps is
# byte-identical across a patch, so the snapshot then costs only the files that really changed.
if [ "$DEDUPE" = 1 ] && [ -d "$PRE" ]; then
    command -v jdupes >/dev/null || die "jdupes not installed (rerun with --no-dedupe, or install it)"
    log "Dedupe: jdupes -B -r $(basename "$W") $(basename "$PRE")"
    used_pre="$(used)"
    jdupes -B -r "$W" "$PRE" | tail -3 || true
    used_post="$(used)"
    info "fs used: start $(numfmt --to=iec "$used_start"), after extract $(numfmt --to=iec "$used_pre"), after dedupe $(numfmt --to=iec "$used_post")"
    info "dedupe reclaimed $(numfmt --to=iec -- "$((used_pre - used_post))"); net vs start $(numfmt --to=iec -- "$((used_post - used_start))")"
fi

xrev="$(docker run --rm --entrypoint cat "$IMAGE" /etc/wowmidnight-build-identity 2>/dev/null | sed -n 's/^revision=//p' | head -1)"
{
    printf 'build=%s\n' "$BUILD"
    printf 'previous_build=%s\n' "${OLD_BUILD:-none}"
    printf 'extractor_image=%s\n' "$IMAGE"
    printf 'extractor_image_id=%s\n' "$(docker image inspect -f '{{.Id}}' "$IMAGE" | cut -c8-19)"
    # the source revision the extract image was built from (build-trinitycore.sh's identity stamp)
    printf 'extractor_rev=%s\n' "$xrev"
    # the upstream commit the extractor source sits on (merge-base of extractor_rev with origin/master)
    printf 'extractor_base=%s\n' "$(git -C "$(tree_path "$ROOT" trinitycore)" merge-base "$xrev" origin/master 2>/dev/null | cut -c1-12)"
    printf 'extractor_tools=%s,%s\n' "$MAPEX" "$MMGEN"
    printf 'mmaps_mode=%s\n' "$MM_MODE"
    [ "$MM_MODE" != incremental ] || printf 'mmaps_prev=%s\n' "$PRE"
    printf 'mmaps_incremental=%s\n' "$(sed -n 's/.*incremental: \([0-9]*\) tiles reused from prev, \([0-9]*\) built or empty.*/reused=\1 built=\2/p' "$W/.stage.$BUILD.4.log" 2>/dev/null | tail -1)"
    printf 'layout_gate=%s\n' "$GATE_TABLES"
    printf 'extracted=%s\n' "$(date -Iseconds)"
    [ ! -d "$PRE" ] || printf 'snapshot=%s\n' "$PRE"
} > "$W/BUILD"
[ "$(stamp_get "$W/BUILD" build)" = "$BUILD" ] || die "BUILD stamp in $W is not build $BUILD - not swapping (data/ untouched)"

# The swap. Containers mount data/ by path, so nothing may hold it open: re-check (the live stack may
# have been started during the extraction). Both renames are on one filesystem; data/ is replaced by a
# single rename and data.old.<pid> removed afterwards (data.pre-<old build> remains the rollback).
mounters="$(data_mounters || true)"
[ -z "$mounters" ] || die "container(s) mount data/ again: $(echo "$mounters" | tr '\n' ' ')- not swapping; $W is complete, stop them and swap by hand (mv -T) or re-run"
OLDD="${TARGET}.old.$$"
log "Swap: $(basename "$W") -> $(basename "$TARGET")"
if [ -e "$TARGET" ]; then mv -T "$TARGET" "$OLDD" || die "swap failed (data/ untouched)"; fi
if ! mv -T "$W" "$TARGET"; then
    [ ! -e "$OLDD" ] || mv -T "$OLDD" "$TARGET"
    die "swap failed - data/ restored"
fi
[ -z "$VLINK" ] || flip_link "$VLINK" "$(basename "$TARGET")"
rm -rf -- "$OLDD"
if [ -n "$VLINK" ]; then
    echo "ok: data/BUILD written (build=$BUILD); data/ -> $(basename "$TARGET") ($(basename "$PRE") kept for tools/versions/versions rollback)"
else
    echo "ok: data/BUILD written (build=$BUILD); swapped $(basename "$W") into data/"
fi
