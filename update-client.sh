#!/usr/bin/env bash
#
# update-client.sh — CoW (btrfs reflink) refresh of the extraction client
# from the live Proton / Steam prefix client.
#
# Why a copy at all?
#   CascLib opens the client's `.build.info` with O_RDWR while probing the CASC
#   storage, so the extractors cannot read a read-only bind mount (EROFS) and
#   they must not modify the live game client either. We therefore keep ./client
#   as a *writable* btrfs reflink copy of the live client.
#
# Why reflink?
#   `cp --reflink=always` makes the new ./client/Data share the same physical
#   extents with the live client (copy-on-write). Re-pointing ./client at a
#   freshly patched client costs almost no disk space and no large data copy:
#   only metadata + the blocks that actually differ are new.
#
# Usage:
#   ./update-client.sh                 # auto-detect the Steam prefix client
#   ./update-client.sh "/path/to/WoW"  # explicit source client root
#   ./update-client.sh --check         # report versions, change nothing
#   ./update-client.sh --test          # ... and smoke-test CASC after updating
#
# What is refreshed: Data/, _retail_/Interface/AddOns/ and the executables below, each reflinked
# from the source client (so addons updated in the live client reach this copy too). The addon tree
# is replaced wholesale, then the repo's own test addons - tools/client-testing/addons, which the
# source client does not have - are installed on top.
#
# Env overrides:
#   PREFIX_ID=3138993175               # Steam compatdata app id
#   WOW_CLIENT_SRC=/path/to/WoW        # source client root
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DEST="$ROOT/client"
PREFIX_ID="${PREFIX_ID:-3138993175}"
DEFAULT_SRC="$HOME/.steam/steam/steamapps/compatdata/$PREFIX_ID/pfx/drive_c/Program Files (x86)/World of Warcraft"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"

SRC="${WOW_CLIENT_SRC:-$DEFAULT_SRC}"
CHECK_ONLY=0
RUN_TEST=0
for arg in "$@"; do
    case "$arg" in
        -n|--check) CHECK_ONLY=1 ;;
        --test)     RUN_TEST=1 ;;
        -h|--help)  sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 0 ;;
        -*)         echo "unknown option: $arg" >&2; exit 2 ;;
        *)          SRC="$arg" ;;
    esac
done

log()  { printf '\n=== %s ===\n' "$*"; }
die()  { echo "ERROR: $*" >&2; exit 1; }

# Client build from `.build.info` (Version is field 13 of 15).
build_of() {
    local f="$1/.build.info"
    [ -f "$f" ] || { echo '?'; return; }
    awk -F'|' 'NR==2 { print $(NF-2) }' "$f"
}

# Reflink a whole directory into place, atomically-ish: build the copy next to
# the target first (sharing extents), then swap it in.
reflink_dir() {
    local src="$1" dst="$2" tmp
    mkdir -p -- "$(dirname "$dst")"
    tmp="$(dirname "$dst")/.$(basename "$dst").cow.$$"
    rm -rf -- "$tmp"
    cp -a --reflink=always -- "$src" "$tmp"
    rm -rf -- "$dst"
    mv -T -- "$tmp" "$dst"
}

# Reflink a single file into place.
reflink_file() {
    local src="$1" dst="$2" tmp
    [ -f "$src" ] || die "missing source file: $src"
    mkdir -p -- "$(dirname "$dst")"
    tmp="$dst.cow.$$"
    cp -f --reflink=always -- "$src" "$tmp"
    mv -fT -- "$tmp" "$dst"
}

# Addon-set delta for --check: "+<would be added> -<would be removed>". The set an update produces is
# the source's plus the repo's test addons (which install_test_addons puts back every run), so neither
# the test addons nor a missing source tree count as drift.
addon_delta() { # addon_delta <src-addons> <dst-addons>
    local src="$1" dst="$2" expected          # LC_ALL=C so the lists and comm agree on collation
    local -x LC_ALL=C
    expected="$({ ls -1 "$src" 2>/dev/null
                  [ -d "$TEST_ADDONS" ] && ls -1 "$TEST_ADDONS" 2>/dev/null; } | LC_ALL=C sort -u)"
    printf '+%s -%s' \
        "$(comm -23 <(printf '%s\n' "$expected") <(ls -1 "$dst" 2>/dev/null | LC_ALL=C sort) | wc -l)" \
        "$(comm -13 <(printf '%s\n' "$expected") <(ls -1 "$dst" 2>/dev/null | LC_ALL=C sort) | wc -l)"
}

# The repo's own test addons: not part of the source client, so they are re-installed over the copy
# every time the addon tree is replaced (the same stack stack.sh/client.sh install from).
install_test_addons() {
    local dst="$1"
    [ -d "$TEST_ADDONS" ] || return 0
    mkdir -p -- "$dst"
    cp -a -- "$TEST_ADDONS/." "$dst/"
    log "Re-installed the repo's test addons"
    ls -1 "$TEST_ADDONS" | sed 's/^/  /'
}

# ---------------------------------------------------------------------------
[ -d "$SRC" ] || die "source client not found: $SRC"
[ -f "$SRC/.build.info" ] || die "source has no .build.info: $SRC"
[ -d "$SRC/Data" ] || die "source has no Data/: $SRC"

src_build="$(build_of "$SRC")"
dst_build="$(build_of "$DEST")"
src_exe="$SRC/_retail_/Wow.exe"
addons_src="$SRC/_retail_/Interface/AddOns"
addons_dst="$DEST/_retail_/Interface/AddOns"
TEST_ADDONS="${CLIENT_ADDONS_SRC:-$ROOT/tools/client-testing/addons}"

printf 'source : %s\n' "$SRC"
printf 'dest   : %s\n' "$DEST"
printf 'build  : %s -> %s\n' "${dst_build:-none}" "$src_build"

if [ "$CHECK_ONLY" = 1 ]; then
    [ -f "$src_exe" ] && printf 'Wow.exe: %s\n' "$(stat -c '%s bytes, mtime %y' "$src_exe")"
    # The addon tree is replaced wholesale, so what an update would change is worth seeing here.
    if [ ! -d "$addons_src" ]; then
        printf 'AddOns : none in source (an update removes the client copy)\n'
    else
        printf 'AddOns : %s in source, %s in client (%s)\n' \
            "$(ls -1 "$addons_src" | wc -l)" "$(ls -1 "$addons_dst" 2>/dev/null | wc -l)" \
            "$(addon_delta "$addons_src" "$addons_dst")"
    fi
    printf 'test addons: %s (%s)\n' \
        "$([ -d "$addons_dst/WowTestHarness" ] && echo 'WowTestHarness in client' || echo 'WowTestHarness absent from client')" \
        "$TEST_ADDONS"
    exit 0
fi

[ "$src_build" != "?" ] || die "could not parse source build"

# Files that make up the extraction client. The Data store is replaced whole
# (content addressed, so per-file diffing is pointless); the executables are
# re-pointed individually so local launcher customisations survive.
log "Reflinking Data/ ($(du -sh --apparent-size "$SRC/Data" | cut -f1), CoW)"
reflink_dir "$SRC/Data" "$DEST/Data"

# The addon tree is replaced wholesale too: the live client is where addons are actually updated, so
# a stale copy here is what makes the headless client's UI differ from the one under test. Replacing
# the tree necessarily drops the repo's test addon, which is re-installed immediately below.
if [ -d "$addons_src" ]; then
    log "Reflinking _retail_/Interface/AddOns/ ($(du -sh --apparent-size "$addons_src" | cut -f1), CoW)"
    reflink_dir "$addons_src" "$addons_dst"
else
    # Same semantics as Data/: the copy mirrors the source, so an absent source tree means an absent
    # copy. Cheap to undo - the copy shares its extents with the source.
    log "Source has no _retail_/Interface/AddOns - removing the client's copy"
    rm -rf -- "$addons_dst"
fi
install_test_addons "$addons_dst"

log "Reflinking client executables / build metadata"
reflink_file "$SRC/.build.info" "$DEST/.build.info"
[ -f "$src_exe" ] && reflink_file "$src_exe" "$DEST/_retail_/Wow.exe"
# Wow.exe statically imports Wow_loader.dll, so the two MUST always be the same
# build. Leaving a stale loader behind makes the client hang before it even
# opens its logs (symptom: Burralis launcher stuck at "Waiting for client
# initialization..." / "Waiting for game process...").
[ -f "$SRC/_retail_/wow_loader.dll" ] && \
    reflink_file "$SRC/_retail_/wow_loader.dll" "$DEST/_retail_/wow_loader.dll"
[ -f "$SRC/_retail_/BlizzardError.exe" ] && \
    reflink_file "$SRC/_retail_/BlizzardError.exe" "$DEST/_retail_/BlizzardError.exe"
# Root launcher + db are optional; copy when present.
for f in "Launcher.db" ".product.db" ".patch.result" "World of Warcraft Launcher.exe"; do
    [ -f "$SRC/$f" ] && reflink_file "$SRC/$f" "$DEST/$f"
done

log "Result"
printf 'client build : %s\n' "$(build_of "$DEST")"
[ -f "$DEST/_retail_/Wow.exe" ] && printf 'Wow.exe size : %s\n' "$(stat -c '%s' "$DEST/_retail_/Wow.exe")"
printf 'addons       : %s (WowTestHarness %s)\n' \
    "$(ls -1 "$addons_dst" 2>/dev/null | wc -l)" \
    "$([ -d "$addons_dst/WowTestHarness" ] && echo present || echo ABSENT)"
echo
btrfs filesystem du -s "$DEST/Data" 2>/dev/null || true
echo
echo "Shared extents are expected: 'Exclusive' should stay small after a reflink."
echo "Sample file fragmentation:"
sample="$(find "$DEST/Data" -type f -printf '%s %p\n' | sort -rn | sed -n '1p' | cut -d' ' -f2-)"
[ -n "$sample" ] && filefrag -v "$sample" 2>/dev/null | sed -n '1,6p' || true

if [ "$RUN_TEST" = 1 ]; then
    log "Smoke-testing CASC with mapextractor (build detection only)"
    tmp_out="$(mktemp -d)"
    set +e
    timeout 120 docker run --rm \
        --user "$(id -u):$(id -g)" \
        -v "$DEST":/wowclient \
        -v "$tmp_out":/out \
        -w /out \
        --entrypoint mapextractor \
        "$IMAGE" \
        -i /wowclient -o /out -e 4 2>&1 | tee "$tmp_out/mapextractor.log" | \
        grep -E "Opened casc storage|Detected client build|Extracting|Done|error|Error" | head -20
    rm -rf "$tmp_out"
    set -e
fi

echo
echo "Client refreshed. Next: ./extract-client-data.sh  (re-extract dbc/maps/vmaps/mmaps)"
