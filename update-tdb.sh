#!/usr/bin/env bash
#
# Fetch the newest TrinityCore TDB full release matching the worldserver image,
# unpack it, and repoint docker-compose.yml at the new files.
#
# Usage:
#   ./update-tdb.sh              # fetch + extract + update compose mounts
#   ./update-tdb.sh --reset-db   # ... then wipe ./mysql and auto-populate from
#                                #     the new TDB baseline (DESTROYS all data)
#   ./update-tdb.sh --help       # show this help
#
# Notes:
#  * The full TDB is only imported when a database is empty, so a normal
#    running server gets new content from the image's SQL updates automatically
#    (applied on worldserver restart). --reset-db is how you adopt a brand-new
#    baseline on a throwaway/fresh server.
#  * The expected filenames are read from the worldserver binary in the image,
#    so run ./build-trinitycore.sh first if you also rebuilt the image.
#
# Env overrides:
#   IMAGE=trinitycore/trinitycore:local
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
TDB_DIR="$ROOT/tdb"
COMPOSE="$ROOT/docker-compose.yml"
# Where the runtime trees really are (ROADMAP item 318; one definition, shared with stack.sh). Only
# `--reset-db` needs it - every other path here reads or writes *through* the checkout symlink,
# which the shell and `docker` resolve.
# shellcheck source=tools/stack/runtime-trees.sh
source "$ROOT/tools/stack/runtime-trees.sh"
# log/info/die and the shared calls: tools/stack/lib.sh (one definition, shared with stack.sh).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
API="https://api.github.com/repos/TrinityCore/TrinityCore/releases"
RESET_DB=0
case "${1:-}" in
    -h|--help)  usage_from 2 "${BASH_SOURCE[0]}"; exit 0 ;;
    --reset-db) RESET_DB=1 ;;
    "") ;;
    *) die "unknown option: $1 (try --help)" ;;
esac

command -v 7z >/dev/null || die "7z not found (install p7zip)"
command -v jq >/dev/null || die "jq not found (install jq)"

# 1. Expected base filenames, read from the image binary (authoritative).
log "Expected TDB files (from $IMAGE)"
expected="$(docker run --rm --entrypoint sh "$IMAGE" -c 'grep -aoE "TDB_[A-Za-z0-9._-]+\.sql" /usr/local/bin/worldserver | sort -u' || true)"
[ -n "$expected" ] || die "Could not read TDB filenames from the image"
printf '%s\n' "$expected"
world_expected="$(printf '%s\n' "$expected" | grep '^TDB_full_world' || true)"
hotfix_expected="$(printf '%s\n' "$expected" | grep '^TDB_full_hotfixes' || true)"
[ -n "$world_expected" ] || die "No TDB_full_world* filename in image"

prefix="$(printf '%s' "$world_expected" | sed -E 's/^TDB_full_world_([0-9]+)\..*/\1/')"
log "Branch TDB prefix: ${prefix}"

# 2. Latest matching GitHub release.
log "Finding latest release for TDB${prefix}.*"
releases="$(curl -fsSL "$API?per_page=100")"
tag="$(printf '%s' "$releases" | jq -r --arg p "TDB${prefix}." '[.[] | select(.tag_name|startswith($p))][0].tag_name // empty')"
[ -n "$tag" ] || die "No GitHub release found starting with TDB${prefix}."
log "Latest release: $tag"

asset_url="$(printf '%s' "$releases" | jq -r --arg t "$tag" '.[] | select(.tag_name==$t) | .assets[] | select(.name|endswith(".7z")) | .browser_download_url' | head -1)"
[ -n "$asset_url" ] || die "No .7z asset for $tag"
asset_name="$(basename "$asset_url")"
log "Asset: $asset_name"

# 3. Download + extract.
mkdir -p "$TDB_DIR"
if [ -f "$TDB_DIR/$asset_name" ]; then
    log "Archive already downloaded"
else
    log "Downloading $asset_url"
    curl -fL --retry 3 --retry-delay 2 -o "$TDB_DIR/$asset_name" "$asset_url"
fi

log "Extracting"
7z x -y -o"$TDB_DIR" "$TDB_DIR/$asset_name" >/dev/null

# 4. Verify expected files now exist.
missing=0
for f in $expected; do
    if [ -f "$TDB_DIR/$f" ]; then
        printf '  ok  %s\n' "$f"
    else
        printf '  !!  %s (not in archive)\n' "$f"; missing=1
    fi
done
[ "$missing" = 0 ] || echo "WARNING: image expects files not present in $tag."

# If the archive used different names than the image, fall back to newest on disk.
if [ ! -f "$TDB_DIR/$world_expected" ]; then
    # shellcheck disable=SC2012  # ls -t: newest by mtime; the glob is a fixed, space-free path pattern
    world_expected="$(ls -t "$TDB_DIR"/TDB_full_world_*.sql 2>/dev/null | head -1 | xargs -r basename || true)"
fi
if [ ! -f "$TDB_DIR/$hotfix_expected" ]; then
    # shellcheck disable=SC2012  # ls -t: newest by mtime; the glob is a fixed, space-free path pattern
    hotfix_expected="$(ls -t "$TDB_DIR"/TDB_full_hotfixes_*.sql 2>/dev/null | head -1 | xargs -r basename || true)"
fi

# 5. Repoint docker-compose.yml (both sides of each mount).
cp "$COMPOSE" "$COMPOSE.bak"
sed -i -E "s#\./tdb/TDB_full_world_[^:]*\.sql:/home/circleci/TDB_full_world_[^:]*\.sql:ro#./tdb/${world_expected}:/home/circleci/${world_expected}:ro#g" "$COMPOSE"
sed -i -E "s#\./tdb/TDB_full_hotfixes_[^:]*\.sql:/home/circleci/TDB_full_hotfixes_[^:]*\.sql:ro#./tdb/${hotfix_expected}:/home/circleci/${hotfix_expected}:ro#g" "$COMPOSE"
log "docker-compose.yml mounts now:"
grep -E "TDB_full_(world|hotfixes)" "$COMPOSE"

# 6. Optionally rebuild the DB from the new baseline.
if [ "$RESET_DB" = 1 ]; then
    echo
    echo "!! --reset-db will DELETE all characters / world data (mysql/ is moved aside)."
    read -r -p "Type RESET to continue: " ans
    [ "$ans" = "RESET" ] || { echo "Aborted."; exit 1; }
    log "Stopping stack"
    (cd "$ROOT" && docker compose down)
    "$ROOT/tools/hooks/statusline-refresh.sh" >/dev/null 2>&1 || true # item 539
    # `runtime_dir`, not `$ROOT/mysql`: after the relocation that path is a *symlink*, so `mv` would
    # rename the link - `./mysql` would then be absent, `docker compose` would create an empty
    # directory for it, and the live DB would boot empty while the datadir sat orphaned beside the
    # checkout. The backup belongs next to the real datadir, not in the checkout either.
    backup="$(runtime_root "$ROOT")/mysql.bak.$(date +%Y%m%d%H%M%S)"
    log "Moving the mysql datadir -> $(basename "$backup")"
    mv "$(runtime_dir "$ROOT" mysql)" "$backup"
    log "Starting stack (auto-populating from new TDB)"
    (cd "$ROOT" && docker compose up -d)
    "$ROOT/tools/hooks/statusline-refresh.sh" >/dev/null 2>&1 || true # item 539
    echo "Watch: docker logs -f wowmidnight-worldserver"
else
    echo
    echo "TDB files ready. Apply incremental updates with:"
    echo "  docker compose up -d && docker logs -f wowmidnight-worldserver"
    echo "Rebuild the world from this baseline (DESTRUCTIVE): ./update-tdb.sh --reset-db"
fi
