#!/usr/bin/env bash
#
# runtime-relocate.sh - move the runtime trees out of the checkout and behind symlinks (ROADMAP item
# 318), or put them back.
#
#   ./tools/stack/runtime-relocate.sh --check [--runtime-root DIR]   # default: verify, change nothing
#   ./tools/stack/runtime-relocate.sh --apply [--runtime-root DIR]   # move them out
#   ./tools/stack/runtime-relocate.sh --undo  [--runtime-root DIR]   # move them back
#
# Why: `client/`, `data/`, `mysql/`, `tdb/`, `logs/` and the stack directories under `stacks/` are
# ~285 GB. They are git-ignored, so a `cp -a` of the checkout and the harness's own `isolated: true`
# worker copies walk them (recorded failure: `FICLONE …/mysql/auto.cnf: Permission denied`). Behind
# symlinks, a copy of the checkout carries links.
#
# The move is a `mv` on ONE filesystem: no byte is copied, and a *running* container keeps its bind
# mount, because a bind mount holds the inode and not the name. The link is resolved the next time a
# container is created (`docker compose up -d`), which is why the symlinks are absolute. `move_tree`
# *asserts* that (the inode must be the same before and after) - on 2026-10-01 the first version of
# this script mounted the checkout and the runtime root as two container mounts, and `mv` could not
# rename across them: it copied the live datadir, unlinked the original from under the running
# server, and the server died ~90 s later with ~2 minutes of character state lost. A copy is not a
# rename and this script now refuses to let one pass silently.
#
# What it does NOT move: `stacks/*.yml` and `stacks/README.md` (tracked), `stacks/evidence-archive-*/`
# (a curated evidence set committed files cite by path and hash) and `initdb/` (small, mounted by the
# db container).
#
# Consequences a caller has to honour - see tools/stack/runtime-trees.sh and stack.sh:
#   * a COPY whose source is one of these names must dereference it (`cp -RH`, not `cp -a`);
#   * the root helper container needs the runtime root mounted at the same path (stack.sh root_run);
#   * a REPLACER (`mv`, `rm -rf`) must target runtime_dir, never the checkout path.
#
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
# shellcheck source=tools/stack/runtime-trees.sh
source "$HERE/runtime-trees.sh"

MODE=check
RUNTIME_ROOT_OVERRIDE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --check)   MODE=check ;;
        --apply)   MODE=apply ;;
        --undo)    MODE=undo ;;
        --runtime-root) RUNTIME_ROOT_OVERRIDE="${2:?--runtime-root needs a directory}"; shift ;;
        -h|--help) sed -n '2,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; exit 0 ;;
        *) printf 'runtime-relocate: unknown option %s\n' "$1" >&2; exit 2 ;;
    esac
    shift
done

[ -d "$ROOT/trinitycore" ] || { printf 'runtime-relocate: %s is not the checkout\n' "$ROOT" >&2; exit 1; }
if [ -n "$RUNTIME_ROOT_OVERRIDE" ]; then RUNTIME_ROOT="$RUNTIME_ROOT_OVERRIDE"; fi
RUNTIME_ROOT="$(runtime_root "$ROOT")"

NAMES=(client data mysql tdb logs)
STACK_NAMES=(active db-template client-template)

# The helper the repository already uses for anything the host user may not touch (stack.sh's
# root_run): a Debian image with GNU coreutils, run as root, with the repository at /src.
COPY_IMAGE="${COPY_IMAGE:-trinitycore/circle-ci:debian-13-runner}"

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'runtime-relocate: %s\n' "$*" >&2; exit 1; }

# The parent that contains BOTH the checkout and the runtime root: the helper mounts this one
# directory, so the two paths it renames are inside a single mount. That detail is the whole safety
# of the fallback - see move_tree.
BASE="$(dirname "$ROOT")"

# move_tree <src> <dst> - rename, through the helper when the host user may not rename it.
# Two measured host facts shape this:
#   * `mysql/` is uid 999 mode 755, and renaming a *directory* into a new parent rewrites its `..`
#     entry, so the rename needs write permission ON the directory itself - the host user has only
#     r-x and gets EACCES ("mv: Permission denied").
#   * inside a container, two *separate* bind mounts are two mounts even when they are one
#     filesystem, and rename(2) may not cross a mount: `mv` then silently *copies and deletes*. On
#     2026-10-01 that is exactly what happened to the live datadir - the earlier version of this
#     function mounted `$ROOT` and `$RUNTIME_ROOT` separately, `mv` copied the 174 MB datadir, the
#     running server was left with an unlinked directory and died ~90 s later, and the copy became
#     the live data. So: ONE mount (the common parent), and the inode is asserted afterwards - a
#     rename keeps it, a copy does not.
move_tree() {
    local src="$1" dst="$2" ino_before ino_after
    ino_before="$(stat -c %i "$src")"
    if ! mv "$src" "$dst" 2>/dev/null; then
        docker image inspect "$COPY_IMAGE" >/dev/null 2>&1 || die \
            "cannot rename $src as this user, and the helper image $COPY_IMAGE is missing (./build-trinitycore.sh builds it)"
        case "$src$dst" in
            "$BASE"/*) ;;
            *) die "$src and $dst must both live under $BASE for the root helper to rename them (one mount)" ;;
        esac
        docker run --rm --user 0:0 -v "$BASE:/host" -w / "$COPY_IMAGE" \
            mv "/host/${src#"$BASE"/}" "/host/${dst#"$BASE"/}"
    fi
    ino_after="$(stat -c %i "$dst")"
    if [ "$ino_after" != "$ino_before" ]; then
        die "$src -> $dst changed the inode ($ino_before -> $ino_after): that was a copy, not a rename.
runtime-relocate: the tree is now duplicated ($src is gone, $dst holds the copy). Restore it from
runtime-relocate: the copy - and if $src is a mounted datadir, expect the server using it to have
runtime-relocate: lost its data. Check the mounts this script passes before re-running."
    fi
}

# targets -> "<checkout path>|<runtime path>", one per relocated name
targets() {
    local n
    for n in "${NAMES[@]}"; do printf '%s|%s\n' "$ROOT/$n" "$RUNTIME_ROOT/$n"; done
    for n in "${STACK_NAMES[@]}"; do printf '%s|%s\n' "$ROOT/stacks/$n" "$RUNTIME_ROOT/stacks/$n"; done
}

# --- preflight: the conditions that must hold for every name ------------------------------------
preflight() {
    case "$RUNTIME_ROOT/" in
        "$ROOT/"*) die "runtime root $RUNTIME_ROOT is inside the checkout - that would defeat the move" ;;
    esac
    if [ -e "$RUNTIME_ROOT" ]; then
        [ "$(stat -c %d "$ROOT")" = "$(stat -c %d "$RUNTIME_ROOT")" ] \
            || die "runtime root $RUNTIME_ROOT is on another filesystem; the move would copy ~285 GB"
    else
        [ "$(stat -c %d "$ROOT")" = "$(stat -c %d "$(dirname "$RUNTIME_ROOT")")" ] \
            || die "$(dirname "$RUNTIME_ROOT") is on another filesystem; the move would copy ~285 GB"
    fi
    return 0
}

# --- the moves ---------------------------------------------------------------------------------
# Per-name conditions live here, not in preflight, because both modes skip names they have nothing
# to do - which is what makes a half-finished run resumable (the first `--apply` stopped on `mysql`
# and left `client`/`data` linked).
# `if`, never a bare `[ … ] && die …` as the last statement of a body: under `set -e` that makes the
# enclosing function return 1 and kills the script with no message at all (stack.sh carries the same
# warning; the first version of this file exited 1, silently, on every `--apply`).
apply() {
    local src dst moved=0 skipped=0
    log "Moving the runtime trees to $RUNTIME_ROOT (a rename: no data is copied)"
    mkdir -p "$RUNTIME_ROOT/stacks"
    while IFS='|' read -r src dst; do
        if [ -L "$src" ] && [ "$(readlink "$src")" = "$dst" ]; then
            info "$(printf '%-28s already relocated' "${src#"$ROOT"/}")"
            skipped=$((skipped + 1))
            continue
        fi
        if [ -L "$src" ]; then die "$src is a symlink to $(readlink "$src") - resolve that first"; fi
        if [ ! -d "$src" ]; then die "$src is missing or not a directory"; fi
        if [ -e "$dst" ]; then die "$dst already exists - resolve that first"; fi
        move_tree "$src" "$dst"
        ln -s "$dst" "$src"          # absolute, so the container can mount RUNTIME_ROOT at this path
        info "$(printf '%-28s -> %s' "${src#"$ROOT"/}" "$dst")"
        moved=$((moved + 1))
    done < <(targets)
    verify_links
    {
        printf 'relocated=%s\n' "$(date -Is)"
        printf 'runtime_root=%s\n' "$RUNTIME_ROOT"
        printf 'moved=%s\n' "$(printf '%s ' "${NAMES[@]}" "stacks/${STACK_NAMES[*]}")"
        printf 'undo=%s\n' "./tools/stack/runtime-relocate.sh --undo"
    } > "$RUNTIME_ROOT/RELOCATED"
    log "Done ($moved moved, $skipped already in place). A running container keeps its mount; the"
    info "next create resolves the link."
    info "the container-side requirements (root_run's mount, cp -RH, runtime_dir) are in stack.sh,"
    info "tools/stack/runtime-trees.sh and update-tdb.sh - see those files."
}

undo() {
    local src dst restored=0 skipped=0
    log "Moving the runtime trees back into $ROOT"
    while IFS='|' read -r src dst; do
        if [ ! -L "$src" ]; then
            info "$(printf '%-28s not relocated - skipping' "${src#"$ROOT"/}")"
            skipped=$((skipped + 1))
            continue
        fi
        if [ "$(readlink "$src")" != "$dst" ]; then die "$src points at $(readlink "$src"), not $dst"; fi
        if [ ! -d "$dst" ]; then die "$dst is missing - refusing to replace $src"; fi
        rm "$src"                    # the link only - `rm -rf "$src"` would still remove just the link,
        move_tree "$dst" "$src"      # but a plain `rm` fails loudly if it is not one
        info "$(printf '%-28s <- %s' "${src#"$ROOT"/}" "$dst")"
        restored=$((restored + 1))
    done < <(targets)
    rmdir "$RUNTIME_ROOT/stacks" 2>/dev/null || true
    rm -f "$RUNTIME_ROOT/RELOCATED"
    rmdir "$RUNTIME_ROOT" 2>/dev/null || info "$RUNTIME_ROOT is not empty - left in place"
    log "Done ($restored restored, $skipped were not relocated)."
}

# --- reporting ---------------------------------------------------------------------------------
verify_links() {
    local src dst real
    while IFS='|' read -r src dst; do
        [ -L "$src" ] || die "$src is not a symlink after the move"
        [ -d "$src" ] || die "$src does not resolve to a directory"
        real="$(cd "$src" && pwd -P)"
        [ "$real" = "$dst" ] || die "$src resolves to $real, expected $dst"
    done < <(targets)
    info "all ${#NAMES[@]} names plus stacks/{${STACK_NAMES[*]// /,}} resolve into $RUNTIME_ROOT"
}

state() {
    local src dst n=0 linked=0
    while IFS='|' read -r src dst; do
        n=$((n + 1))
        if [ -L "$src" ] && [ "$(readlink "$src")" = "$dst" ]; then
            linked=$((linked + 1))
            info "$(printf '%-28s -> %s' "${src#"$ROOT"/}" "$dst")"
        elif [ -L "$src" ]; then
            info "$(printf '%-28s -> %s (NOT the runtime root)' "${src#"$ROOT"/}" "$(readlink "$src")")"
        elif [ -e "$src" ]; then
            info "$(printf '%-28s in the checkout (%s)' "${src#"$ROOT"/}" "$(du -sh --apparent-size "$src" 2>/dev/null | cut -f1)")"
        else
            info "$(printf '%-28s missing' "${src#"$ROOT"/}")"
        fi
    done < <(targets)
    if [ "$linked" = "$n" ]; then
        log "All $n relocated to $RUNTIME_ROOT - a copy of the checkout carries links only"
    elif [ "$linked" = 0 ]; then
        log "Not relocated: the runtime trees are inside the checkout ($n names)"
    else
        log "PARTIAL: $linked of $n relocated - finish with --apply, or put them back with --undo"
    fi
    # What a running container looks like until it is recreated: its mount still names the old path.
    if command -v docker >/dev/null 2>&1; then
        local mounts moved
        mounts="$(docker ps --format '{{.Names}}' 2>/dev/null | while read -r c; do
            docker inspect -f '{{range .Mounts}}{{.Source}}{{"\n"}}{{end}}' "$c" 2>/dev/null
        done || true)"
        # The trailing `(/|$)` matters: the live db and worldserver mount the directories themselves
        # (`…/mysql`, `…/data`), while the logs and the TDB dumps are mounted as subpaths.
        moved="$(printf '%s\n' "$mounts" | grep -E "^$ROOT/(client|data|mysql|tdb|logs|stacks)(/|$)" | sort -u || true)"
        if [ -n "$moved" ]; then
            info "running containers still hold these paths (kept by inode; a create resolves the link):"
            printf '%s\n' "$moved" | sed "s#^#    #"
        fi
    fi
}

preflight
case "$MODE" in
    apply) apply ;;
    undo)  undo ;;
    check) state ;;
esac
