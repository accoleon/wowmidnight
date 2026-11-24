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
#   ./update-client.sh --check         # report versions, change nothing: client vs source build, addons,
#                                      data/BUILD, the client-template build, and the build-specific
#                                      constants that lag (WowTestHarness Interface, wowdb2 tables)
#   ./update-client.sh --addons-only   # refresh only _retail_/Interface/AddOns/ of the current ./client (the
#                                      directory the link points at: no new client-<build>, no link flip, no
#                                      Data/ or executables); refused when the source build differs from ./client's
#   ./update-client.sh --test          # ... and smoke-test CASC after updating
#
# What is refreshed: Data/, _retail_/Interface/AddOns/ and the executables below, each reflinked
# from the source client, so addons updated in the live client reach this copy too. Both directory
# trees are replaced wholesale (--check compares the addon trees by path, size and mtime, so an updated
# addon of the same name counts as changed); ./client carries no addon of its own (the test addon is per-slice -
# stack.sh install_client_addons / ./client.sh <slice> addon install).
#
# Versioned layout (tools/versions/versions): when ./client links to client-<build>, a new build is
# refreshed into its own client-<build> (a reflink copy of the current one) and the link flips after
# the refresh; the previous client-<build> stays as the rollback copy.
#
# Env overrides:
#   PREFIX_ID=3138993175               # Steam compatdata app id
#   WOW_CLIENT_SRC=/path/to/WoW        # source client root
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX_ID="${PREFIX_ID:-3138993175}"
DEFAULT_SRC="$HOME/.steam/steam/steamapps/compatdata/$PREFIX_ID/pfx/drive_c/Program Files (x86)/World of Warcraft"
IMAGE="${IMAGE:-trinitycore/trinitycore:local}"
# log/die and the reflink helpers: tools/stack/lib.sh (one definition, shared with stack.sh, whose
# snapshot path makes the same copies).
# shellcheck source=tools/stack/lib.sh
source "$ROOT/tools/stack/lib.sh"
DEST="$(tree_path "$ROOT" client)"

SRC="${WOW_CLIENT_SRC:-$DEFAULT_SRC}"
CHECK_ONLY=0
RUN_TEST=0
ADDONS_ONLY=0
for arg in "$@"; do
    case "$arg" in
        -n|--check) CHECK_ONLY=1 ;;
        --test)     RUN_TEST=1 ;;
        --addons-only) ADDONS_ONLY=1 ;;
        -h|--help)  sed -n '2,/^set -euo/p' "$0" | sed '$d'; exit 0 ;;
        -*)         echo "unknown option: $arg" >&2; exit 2 ;;
        *)          SRC="$arg" ;;
    esac
done

# Client build from `.build.info` (Version is field 13 of 15).
build_of() {
    local f="$1/.build.info"
    [ -f "$f" ] || { echo '?'; return; }
    awk -F'|' 'NR==2 { print $(NF-2) }' "$f"
}

# Addon-set delta for --check: "+<would be added> -<would be removed>". The copy mirrors the source
# exactly, so the source's own name set is what an update produces.
# The entry names directly under a directory (ls -1 without its word-splitting hazards); nothing if absent.
addon_names() { find "$1" -mindepth 1 -maxdepth 1 -name '[!.]*' -printf '%f\n' 2>/dev/null; }

addon_delta() { # addon_delta <src-addons> <dst-addons>
    local src="$1" dst="$2"          # LC_ALL=C so the lists and comm agree on collation
    local -x LC_ALL=C
    printf '+%s -%s' \
        "$(comm -23 <(addon_names "$src" | LC_ALL=C sort) <(addon_names "$dst" | LC_ALL=C sort) | wc -l)" \
        "$(comm -13 <(addon_names "$src" | LC_ALL=C sort) <(addon_names "$dst" | LC_ALL=C sort) | wc -l)"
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

printf 'source : %s\n' "$SRC"
printf 'dest   : %s\n' "$DEST"
printf 'build  : %s -> %s\n' "${dst_build:-none}" "$src_build"

if [ "$CHECK_ONLY" = 1 ]; then
    [ -f "$src_exe" ] && printf 'Wow.exe: %s\n' "$(stat -c '%s bytes, mtime %y' "$src_exe")"
    # The addon tree is replaced wholesale, so what an update would change is worth seeing here.
    if [ ! -d "$addons_src" ]; then
        printf 'AddOns : none in source (an update removes the client copy)\n'
        [ ! -d "$addons_dst" ] || printf 'AddOns : client copy present, differs from the source\n'
    else
        printf 'AddOns : %s in source, %s in client (%s)\n' \
            "$(addon_names "$addons_src" | wc -l)" "$(addon_names "$addons_dst" | wc -l)" \
            "$(addon_delta "$addons_src" "$addons_dst")"
        if addon_trees_match "$addons_src" "$addons_dst"; then printf 'AddOns : content matches the source\n'
        else printf 'AddOns : %s changed (path, size or mtime differs from the source) -> ./update-client.sh --addons-only\n' \
            "$(addon_changed_count "$addons_src" "$addons_dst")"; fi
    fi

    # --- what else lags the client build (read-only; the realmlist gamebuild is one
    # SELECT through tools/observe/observe live db, "unknown" when the live db is down) -----------
    num() { printf '%s' "${1##*.}"; }
    cb="$(num "$dst_build")"
    lag() { printf '%-22s: %s\n' "$1" "$2"; }
    data_dir="$(tree_path "$ROOT" data)"
    data_build="$(stamp_get "$data_dir/BUILD" build)"
    if [ -z "$data_build" ]; then lag "data/BUILD" "none -> extract needed (./extract-client-data.sh)"
    elif [ "$data_build" = "$cb" ]; then lag "data/BUILD" "$data_build (matches client $cb)"
    else lag "data/BUILD" "$data_build LAGS client $cb -> ./extract-client-data.sh"; fi
    # realmlist.gamebuild is what the bnetserver offers the client; a build that differs from the client's
    # makes the login refuse. Only a SELECT, bounded; an unreachable db is a report, never a failure.
    rl_raw="$(timeout 20 "${OBSERVE:-$ROOT/tools/observe/observe}" live db --database auth "SELECT gamebuild FROM realmlist" 2>/dev/null)" || rl_raw=""
    rl_builds="$(printf '%s\n' "$rl_raw" | grep -oE '[0-9]{4,}' | sort -u | tr '\n' ' ' | sed 's/ $//' || true)"
    if [ -z "$rl_builds" ]; then lag "realmlist" "unknown (live db not reachable)"
    elif [ "$rl_builds" = "$cb" ]; then lag "realmlist" "$rl_builds (matches client $cb)"
    else lag "realmlist" "gamebuild $rl_builds MISMATCHES client $cb -> UPDATE auth.realmlist after the promote that lands build $cb"; fi
    ct="$(tree_path "$ROOT" stacks/client-template)"
    ct_build="$(num "$(build_of "$ct/client")")"
    if [ "$ct_build" = "$cb" ]; then lag "client-template" "$ct_build (matches client)"
    else lag "client-template" "$ct_build LAGS client $cb -> ./stack.sh template --client-only"; fi
    # Newest Interface number the live client's own addons declare (a toc may list several).
    iface_dir="$addons_src"; [ -d "$iface_dir" ] || iface_dir="$addons_dst"
    newest="$(grep -rhs --include='*.toc' -m1 -E '^## Interface(-[A-Za-z]+)?:' "$iface_dir" 2>/dev/null \
        | sed 's/^[^:]*://' | tr -c '0-9\n' ' ' | tr ' ' '\n' | grep -E '^[0-9]{6}$' | sort -n | tail -1 || true)"
    harness="$(sed -n 's/^## Interface: *//p' "$ROOT/tools/client-testing/addons/WowTestHarness/WowTestHarness.toc" | head -1)"
    if [ -z "$newest" ]; then lag "WowTestHarness" "Interface $harness (no client tocs to compare)"
    elif [ "$newest" = "$harness" ]; then lag "WowTestHarness" "Interface $harness (matches newest client toc)"
    else lag "WowTestHarness" "Interface $harness LAGS client tocs $newest -> toc + Core.lua + README"; fi
    # gen_tables --check reads the core's headers + the extracted dbc dir and writes nothing.
    if [ -x "$ROOT/dev-tools/wowdb2/gen_tables.py" ] || [ -f "$ROOT/dev-tools/wowdb2/gen_tables.py" ]; then
        tcds="$(tree_path "$ROOT" trinitycore)/src/server/game/DataStores"
        if [ -d "$tcds" ]; then
            if out="$(WOWDB2_DATASTORES_DIR="$tcds" WOWDB2_DATA_DIR="$data_dir/dbc/enUS" python3 -I "$ROOT/dev-tools/wowdb2/gen_tables.py" --check 2>&1)"; then
                lag "wowdb2 tables" "$(printf '%s' "$out" | tail -1 | sed "s|$ROOT/||")"
            else
                lag "wowdb2 tables" "STALE or unreadable: $(printf '%s' "$out" | tail -1 | sed "s|$ROOT/||") -> python3 dev-tools/wowdb2/gen_tables.py after the rebase"
            fi
        else lag "wowdb2 tables" "skipped (no $tcds)"; fi
    fi
    exit 0
fi

[ "$src_build" != "?" ] || die "could not parse source build"

# The addon tree is replaced wholesale: the live client is where addons are actually updated, so
# a stale copy here is what makes the headless client's UI differ from the one under test. Nothing is
# overlaid afterwards - this copy carries no addon of its own, the test addon is per-slice.
refresh_addons() {
    if [ -d "$addons_src" ]; then
        log "Reflinking _retail_/Interface/AddOns/ ($(du -sh --apparent-size "$addons_src" | cut -f1), CoW)"
        reflink_dir "$addons_src" "$addons_dst"
    else
        # Same semantics as Data/: the copy mirrors the source, so an absent source tree means an absent
        # copy. Cheap to undo - the copy shares its extents with the source.
        log "Source has no _retail_/Interface/AddOns - removing the client's copy"
        rm -rf -- "$addons_dst"
    fi
}

if [ "$ADDONS_ONLY" = 1 ]; then
    [ "${src_build##*.}" = "${dst_build##*.}" ] || die "--addons-only needs the source build ($src_build) to equal ./client's ($dst_build): run ./update-client.sh for the full refresh"
    DEST="$(readlink -f "$DEST")"      # the directory the link points at; the link stays
    addons_dst="$DEST/_retail_/Interface/AddOns"
    if addon_trees_match "$addons_src" "$addons_dst"; then
        info "AddOns already match the source: nothing to refresh"
    else
        refresh_addons
    fi
    printf 'addons       : %s (replaced from the source)\n' "$(addon_names "$addons_dst" | wc -l)"
    exit 0
fi

# Versioned layout (tools/versions/versions): ./client links to client-<build>. A new build gets its own
# client-<build> - a reflink copy of the current one, refreshed below - and the link flips only after the
# refresh succeeded, so the previous client-<build> stays whole as the rollback copy. A build that already
# has its directory (re-taken after a rollback) is refreshed in place and the link flipped to it.
VLINK="$(version_link "$DEST")" FLIP=""
src_num="${src_build##*.}"
if [ -z "$VLINK" ]; then
    info "./client is not versioned (a plain directory): refreshed in place, no rollback copy (tools/versions/versions adopt)"
elif [ "$src_num" != "${dst_build##*.}" ]; then
    NEW="$(dirname "$VLINK")/client-$src_num"
    if [ ! -d "$NEW" ]; then
        log "New build: reflink $(basename "$(readlink -f "$DEST")") -> client-$src_num"
        rm -rf -- "$NEW.tmp.$$"
        reflink_copy "$DEST" "$NEW.tmp.$$" || { rm -rf -- "$NEW.tmp.$$"; die "reflink copy to client-$src_num failed; ./client untouched"; }
        mv -T "$NEW.tmp.$$" "$NEW"
    fi
    DEST="$NEW" FLIP="client-$src_num"
    addons_dst="$DEST/_retail_/Interface/AddOns"
fi

# Files that make up the extraction client. The Data store is replaced whole
# (content addressed, so per-file diffing is pointless); the executables are
# re-pointed individually so local launcher customisations survive.
log "Reflinking Data/ ($(du -sh --apparent-size "$SRC/Data" | cut -f1), CoW)"
reflink_dir "$SRC/Data" "$DEST/Data"

refresh_addons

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

if [ -n "$FLIP" ]; then
    flip_link "$VLINK" "$FLIP"
    info "./client -> $FLIP (the previous build's directory is kept for tools/versions/versions rollback)"
fi

log "Result"
printf 'client build : %s\n' "$(build_of "$DEST")"
[ -f "$DEST/_retail_/Wow.exe" ] && printf 'Wow.exe size : %s\n' "$(stat -c '%s' "$DEST/_retail_/Wow.exe")"
printf 'addons       : %s (replaced from the source)\n' "$(addon_names "$addons_dst" | wc -l)"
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
