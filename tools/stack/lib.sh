#!/usr/bin/env bash
# tools/stack/lib.sh - the shell vocabulary every stack script shares.
#
# Sourced (never executed) by stack.sh, client.sh, dev-loop.sh and every host script that needs
# `log`/`info`/`die`/`dbq` (build-trinitycore.sh, update-client.sh, update-tdb.sh,
# update-trinitycore.sh, extract-client-data.sh, the tools/*-compiler importers), and it has no side
# effects: it is sourced after the caller has set ROOT but before it parses its own arguments. One
# definition each means an `info` line and a `docker exec … mysql` call read the same in every
# script, and a fix lands once. Keep ROOT-dependent paths out of here: a function takes what it
# needs as an argument (a slice name, a container name), and nothing here derives a path at source
# time. The slice vocabulary at the bottom reads the caller's $ACTIVE/$STACKS/$ROOT - set by
# stack.sh and client.sh before sourcing; a caller that never calls those functions need not set them.

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }

# dbq [-i] <db-container> [mysql args...] - the one MySQL invocation.
# The credentials and the `docker exec` shape were repeated at 16 sites across the stack scripts;
# every one ran exactly this command. `-i` is for a call that pipes SQL on stdin.
dbq() {
    local docker_args=()
    case "${1:-}" in -i) docker_args+=(-i); shift ;; esac
    docker exec "${docker_args[@]}" "$1" mysql \
        -u"${DB_USER:-root}" -p"${DB_PASS:-trinitycore}" "${@:2}"
}

# usage_from <start-line> <file> - the script's own header comment, from <start-line> to its
# `set -euo` line, with the comment marks stripped. The file is an argument on purpose: this
# function is *defined* here, so ${BASH_SOURCE[0]} inside it names this file, not the caller's.
usage_from() { sed -n "$1,/^set -euo/p" "$2" | sed 's/^# \{0,1\}//' | sed '$d'; }

# image_exists <tag> / container_exists <name> - the existence probes `docker inspect` answers.
# (For a named container `docker container inspect` is the same lookup the bare `docker inspect`
# made; it just says which namespace is meant.)
image_exists()     { docker image inspect "$1" >/dev/null 2>&1; }
container_exists() { docker container inspect "$1" >/dev/null 2>&1; }

# require_server_room <slice> [--force] - exit 3 with the reason when the host or the calling session has no room to
# start the slice's worldserver (`usage servers`), else record the session as the server's owner; a slice whose
# worldserver runs passes. --force records and never refuses. A count that cannot be read does not stop the start.
require_server_room() {
    local rc=0
    "$ROOT/tools/usage/usage" servers --start "$@" || rc=$?
    [ "$rc" != 3 ] || exit 3
}

# online_bots <db-container> [account-id] - how many characters are online: all of them, or one
# account's. online_names <db-container> [account-id] [sql-expr] - their names, comma-separated
# (the expression defaults to `name`; a caller that wants a different projection passes it).
# Seven call sites carried this query copy-pasted, in three shapes.
online_bots() {
    local acct=""
    [ $# -ge 2 ] && acct=" AND account=$2"
    dbq "$1" -N -B characters -e "SELECT COUNT(*) FROM characters WHERE online=1${acct}"
}
online_names() {
    local acct="" expr="${3:-name}"
    [ $# -ge 2 ] && [ -n "$2" ] && acct=" AND account=$2"
    dbq "$1" -N -B characters -e "SELECT GROUP_CONCAT($expr) FROM characters WHERE online=1${acct}"
}

# The reflink vocabulary: a copy-on-write copy that falls back to a byte copy where the filesystem
# cannot reflink, because `--reflink=always` fails outright there and the caller wanted a copy, not
# an error. `-RH --preserve=all` dereferences the source *named on the command line* and keeps the
# links found inside it (a source here is one of the relocated runtime trees, i.e. a symlink).
# reflink_dir/reflink_file replace the destination through a sibling temporary, so a copy that dies
# halfway never leaves a half-tree where the destination was.
reflink_copy() { # reflink_copy <src> <dst> - <dst> must not exist
    # A failed --reflink=always pass leaves the directories it made; the fallback starts from nothing, or
    # `cp -R src dst` into the existing dst would nest the tree as dst/<basename src>.
    cp -RH --preserve=all --reflink=always "$1" "$2" 2>/dev/null \
        || { rm -rf -- "$2"; cp -RH --preserve=all --reflink=auto "$1" "$2"; }
}
reflink_dir() { # reflink_dir <src> <dst>
    local src="$1" dst="$2" tmp
    mkdir -p -- "$(dirname "$dst")"
    tmp="$(dirname "$dst")/.$(basename "$dst").cow.$$"
    rm -rf -- "$tmp"
    reflink_copy "$src" "$tmp"
    rm -rf -- "$dst"
    mv -T -- "$tmp" "$dst"
}
reflink_file() { # reflink_file <src> <dst>
    local src="$1" dst="$2" tmp
    [ -f "$src" ] || die "missing source file: $src"
    mkdir -p -- "$(dirname "$dst")"
    tmp="$dst.cow.$$"
    reflink_copy "$src" "$tmp"
    mv -fT -- "$tmp" "$dst"
}

# The AddOns tree comparison: two trees match when their sorted manifests (relative path, type, and for a
# file its size and mtime) are equal, so an updated addon of the same name shows. The reflink copies keep
# mtimes (`cp --preserve=all`), so a tree just copied by reflink_dir matches its source. An absent tree
# has a manifest of its own: absent matches absent only. Paths hold spaces, so nothing is word-split.
addon_manifest() { # addon_manifest <addons-dir>
    [ -d "$1" ] || { printf '(absent)\n'; return 0; }
    find -H "$1" -mindepth 1 \( -type f -printf '%P\tf\t%s\t%T@\n' \) -o \( -type d -printf '%P\td\n' \) \
        -o \( -printf '%P\t%y\n' \) | LC_ALL=C sort
}
addon_trees_match() { # addon_trees_match <src> <dst> - 0 when the manifests are equal
    local a b
    a="$(addon_manifest "$1")"; b="$(addon_manifest "$2")"
    [ "$a" = "$b" ]
}
addon_changed_count() { # addon_changed_count <src> <dst> - paths whose manifest line differs or exists on one side only
    LC_ALL=C comm -3 <(addon_manifest "$1") <(addon_manifest "$2") | sed 's/^\t//' | cut -f1 | LC_ALL=C sort -u | wc -l
}

# --- self-update vocabulary (item 534) ----------------------------------------------------------
# tree_path <root> <rel> - where a runtime tree (client, data, stacks/client-template, trinitycore...)
# is read from: the checkout's own path when it exists, else the same path in the MAIN checkout (a
# `git worktree` carries no runtime symlinks, so a tooling worktree's read-only `--check`/`--dry-run`
# would otherwise see nothing). In the main checkout the first branch always applies.
tree_path() {
    local base="$1" rel="$2" common main
    if [ -e "$base/$rel" ] || [ -L "$base/$rel" ]; then printf '%s/%s' "$base" "$rel"; return; fi
    common="$(git -C "$base" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
    main="${common%/.git}"
    if [ -n "$common" ] && [ "$main" != "$base" ] && { [ -e "$main/$rel" ] || [ -L "$main/$rel" ]; }; then
        printf '%s/%s' "$main" "$rel"
    else
        printf '%s/%s' "$base" "$rel"
    fi
}

# client_build <client-dir> - the build number in <client-dir>/.build.info (Version, field 13 of 15
# -> the last-but-two column); `?` when the file is absent.
client_build() {
    local f="$1/.build.info"
    [ -f "$f" ] || { echo '?'; return; }
    awk -F'|' 'NR==2 { n = split($(NF-2), v, "."); print v[n] }' "$f"
}

# rev_expected_build <repo> <rev> - the newest client build the core at <rev> knows: the highest
# `(build,major,minor,bugfix,...` row any sql/updates/auth file inserts into `build_info` (upstream's
# "Core: Update to ..." commits add it). Empty when the rev has none / is not a ref.
rev_expected_build() {
    local repo="$1" rev="$2" f
    # shellcheck disable=SC2016  # the backticks are the SQL identifier quotes being grepped for
    git -C "$repo" grep -l 'INSERT INTO `build_info`' "$rev" -- sql/updates/auth 2>/dev/null | while IFS= read -r f; do
        git -C "$repo" show "$f" 2>/dev/null | grep -oE '^\(([0-9]+),[0-9]+,[0-9]+,[0-9]+,' | tr -dc '0-9\n,' | cut -d, -f1
    done | sort -n | tail -1
}

# --- versioned runtime trees (tools/versions/versions) ------------------------------------------
# client, data and stacks/client-template/client are each a symlink to a per-build sibling
# (client-<build>, data-<build>, client-<build>); the old build stays on disk as the rollback copy.
# version_link <path> - the symlink in <path>'s chain whose target is `<name>-<digits>` (the one an
# update or a rollback flips), or nothing when the tree is not versioned (a real directory).
version_link() {
    local p="$1" t n=0
    while [ -L "$p" ] && [ "$n" -lt 16 ]; do
        t="$(readlink "$p")"
        if [[ "$(basename "$t")" =~ -[0-9]+$ ]]; then printf '%s' "$p"; return 0; fi
        case "$t" in /*) p="$t" ;; *) p="$(dirname "$p")/$t" ;; esac
        n=$((n + 1))
    done
}

# flip_link <link> <target> - point <link> at <target> (a sibling name) in one rename, so a reader
# sees the old tree or the new one, never a missing link.
flip_link() {
    ln -sfn "$2" "$1.tmp.$$" && mv -T "$1.tmp.$$" "$1"
}

# stamp_get <file> <key> - a `key=value` line of a stamp/REVISION file. A stamp written by hand as a
# bare build number (`echo 70391 > data/BUILD`) reads as build=<number>.
stamp_get() {
    local f="$1" k="$2"
    [ -f "$f" ] || return 0
    if [ "$k" = build ] && grep -qE '^[0-9]+$' "$f"; then head -1 "$f"; return; fi
    sed -n "s/^${k}=//p" "$f" | head -1
}

# --- slice vocabulary --------------------------------------------------------------------------
# stack.sh's reference copy of the words every slice command shares; client.sh calls the same
# functions. They read the caller's $ACTIVE/$STACKS/$ROOT, which both scripts set before sourcing.

stack_dir() { printf '%s/%s' "$ACTIVE" "$1"; }
env_file()  { printf '%s/.env' "$(stack_dir "$1")"; }

# The client's own config: exactly one `SET portal` line (the launcher refuses duplicates) and a
# modest window, so the container renders 1280x720 at a capped frame rate on the shared GPU.
wtf_set() { # wtf_set <Config.wtf> <KEY> <VALUE>
    local f="$1" k="$2" v="$3"
    [ -f "$f" ] || die "no $f (is the client tree complete?)"
    sed -i -E "/^SET ${k} /d" "$f"
    printf 'SET %s "%s"\n' "$k" "$v" >> "$f"
}

# The compose override files a slice runs with, in order. The client override is always carried (it
# defines the profile-gated client service and the default display path). The client's *opt-in*
# second display mode - the game presenting straight into the HOST compositor, docs/dev-stacks.md ->
# Client slice - adds one more file, and it is read from the slice's own .env (CLIENT_DISPLAY_MODE=
# wayland, which only client.sh writes): every compose call for that slice must then carry it too,
# or a plain `stack.sh up` would recreate the client back into the default mode.
compose_files() { # compose_files <name>
    local mode
    printf '%s\n' -f "$ROOT/docker-compose.yml" -f "$STACKS/compose.slice.yml" -f "$STACKS/compose.client-sway.yml"
    # A stack with a STACK_SUBNET in its .env pins its project network to that /24 (stacks/compose.slice-net.yml);
    # one without keeps the daemon's pick, so a network that already exists is never reconfigured.
    grep -q '^STACK_SUBNET=' "$(env_file "$1")" 2>/dev/null && printf '%s\n' -f "$STACKS/compose.slice-net.yml"
    mode="$(sed -n 's/^CLIENT_DISPLAY_MODE=//p' "$(env_file "$1")" 2>/dev/null | tail -1 || true)"
    [ "$mode" = wayland ] && printf '%s\n' -f "$STACKS/compose.client-wayland.yml"
    return 0
}

# slice_network <name> - the slice's compose project network (project wow-<name>, network key trinitycore).
slice_network() { printf 'wow-%s_trinitycore\n' "$1"; }

# STACK_SUBNET_POOL - the range the per-stack /24 networks are cut from (override in the environment).
# Docker's own default pool hands every network a /16 from 172.17-31/16 and 192.168/16 (as /20), about 31
# networks in all; a stack needs one address (the db container owns the namespace the rest join).
STACK_SUBNET_POOL="${STACK_SUBNET_POOL:-10.200.0.0/14}"

# stack_subnets_in_use <name> - the subnets other stacks and docker networks hold, one per word: every docker
# network except <name>'s own project network, and every other stack's .env STACK_SUBNET.
stack_subnets_in_use() {
    local name="${1:-}" own="" ids line f
    [ -z "$name" ] || own="$(slice_network "$name")"
    ids="$(docker network ls -q 2>/dev/null || true)"
    # shellcheck disable=SC2086
    [ -z "$ids" ] || docker network inspect -f '{{.Name}} {{range .IPAM.Config}}{{.Subnet}} {{end}}' $ids 2>/dev/null |
        while read -r line; do
            [ "${line%% *}" = "$own" ] || printf '%s\n' "${line#* }"
        done || true
    for f in "$ACTIVE"/*/.env; do
        [ -f "$f" ] || continue
        [ "$f" = "$(env_file "$name")" ] || sed -n 's/^STACK_SUBNET=//p' "$f"
    done
    return 0
}

# alloc_stack_subnet [name] - print the first /24 of STACK_SUBNET_POOL that overlaps no other docker network
# (read-only `docker network ls`/`inspect`) and no other stack's STACK_SUBNET; rc 1 when the pool is full.
# Callers hold the subnet lock (with_subnet_lock) from this pick through writing the choice to the stack's .env.
alloc_stack_subnet() {
    local -a used_a; read -r -d '' -a used_a <<< "$(stack_subnets_in_use "${1:-}" | tr '\n' ' ')" || true
    python3 -I - "$STACK_SUBNET_POOL" "${used_a[@]}" <<'PY'
import ipaddress, sys
pool = ipaddress.ip_network(sys.argv[1])
used = []
for a in sys.argv[2:]:
    try:
        used.append(ipaddress.ip_network(a, strict=False))
    except ValueError:
        pass
for net in pool.subnets(new_prefix=24):
    if not any(net.version == u.version and net.overlaps(u) for u in used):
        print(net)
        sys.exit(0)
sys.exit(1)
PY
}

# subnet_collides <name> <cidr> - rc 0 when <cidr> overlaps a subnet another stack or network holds.
subnet_collides() {
    local -a used_a; read -r -d '' -a used_a <<< "$(stack_subnets_in_use "$1" | tr '\n' ' ')" || true
    python3 -I - "$2" "${used_a[@]}" <<'PY'
import ipaddress, sys
try:
    me = ipaddress.ip_network(sys.argv[1], strict=False)
except ValueError:
    sys.exit(0)
for a in sys.argv[2:]:
    try:
        u = ipaddress.ip_network(a, strict=False)
    except ValueError:
        continue
    if u.version == me.version and me.overlaps(u):
        sys.exit(0)
sys.exit(1)
PY
}

# ensure_stack_subnet <name> - give a stack a STACK_SUBNET that no other stack or docker network holds, but only
# while its project network does not exist (an existing network keeps the daemon's pick, as compose would
# otherwise see a changed network config). A recorded subnet that collides is replaced while the network is
# absent; with the network present the collision is an error (rc 1). The pick and the .env write happen under
# one flock on $STACKS/.subnet.lock, so concurrent `new`/`up` calls see each other's choice.
ensure_stack_subnet() {
    local name="$1" f; f="$(env_file "$name")"
    [ -f "$f" ] || return 0
    mkdir -p "$STACKS"
    (
        flock 8
        local cur sub netexists=0
        docker network inspect "$(slice_network "$name")" >/dev/null 2>&1 && netexists=1
        cur="$(sed -n 's/^STACK_SUBNET=//p' "$f" | tail -1)"
        if [ -n "$cur" ]; then
            subnet_collides "$name" "$cur" || exit 0
            if [ "$netexists" = 1 ]; then
                printf 'error: stack %s subnet %s collides with another stack or docker network, and its network %s exists - run "./stack.sh down %s", then "./stack.sh up %s" to reallocate\n' \
                    "$name" "$cur" "$(slice_network "$name")" "$name" "$name" >&2
                exit 1
            fi
            sub="$(alloc_stack_subnet "$name")" || { printf 'error: stack %s subnet %s collides and no free /24 is left in %s\n' "$name" "$cur" "$STACK_SUBNET_POOL" >&2; exit 1; }
            sed -i '/^STACK_SUBNET=/d' "$f"
            printf 'STACK_SUBNET=%s\n' "$sub" >> "$f"
            printf 'stack %s: subnet %s collided, reallocated to %s\n' "$name" "$cur" "$sub" >&2
            exit 0
        fi
        [ "$netexists" = 1 ] && exit 0
        sub="$(alloc_stack_subnet "$name")" || { printf 'warning: no free /24 in %s - stack %s uses the daemon default network\n' "$STACK_SUBNET_POOL" "$name" >&2; exit 0; }
        printf 'STACK_SUBNET=%s\n' "$sub" >> "$f"
    ) 8>"$STACKS/.subnet.lock"
}

# ensure_stage_dir <name> - the slice's stage directory (mounted at /stage) exists and its .env names
# it, so the compose file's `${STAGE_DIR}` bind source is never missing: a slice created before the
# mount existed gets both on its next compose call. Idempotent; a name with no .env is left alone.
ensure_stage_dir() {
    local f; f="$(env_file "$1")"
    [ -f "$f" ] || return 0
    grep -q '^STAGE_DIR=' "$f" || printf 'STAGE_DIR=./stacks/active/%s/stage\n' "$1" >> "$f"
    mkdir -p "$(stack_dir "$1")/stage"
}

# compose_slice <name> <compose args...> - docker compose for a slice, addressed through its .env.
# It deliberately does NOT repair a stale .env: normalize_client_env stays with stack.sh, the tool
# that knows the sway paths.
compose_slice() {
    local name="$1"; shift
    ensure_stage_dir "$name"
    local -a files=(); local x
    while IFS= read -r x; do files+=("$x"); done < <(compose_files "$name")
    docker compose -p "wow-$name" --env-file "$(env_file "$name")" "${files[@]}" "$@"
}

# --- the client container's machine identity ----------------------------------------------------
# The client image ships no /etc/machine-id (there is no systemd inside it) and the Burralis launcher
# reads it as its machine identity, exiting before it draws anything without one.  Every client service
# mounts this ONE shared file over it (compose key CLIENT_MACHINE_ID), shared on purpose: a machine
# identity belongs to the host, not to a slice.  It must exist before the first container create,
# because docker turns a bind mount of a MISSING file into a *directory* - and /etc/machine-id as a
# directory fails the launcher exactly like no file at all (trap client-container-machine-id).
machine_id_path() { printf '%s/client-template/machine-id' "$STACKS"; }

# ensure_machine_id [path] - seed it once (host id if there is one, else the kernel uuid) and repair
# the directory a previous missing-file mount may have left in its place.  Idempotent.
ensure_machine_id() {
    local p="${1:-$(machine_id_path)}"
    if [ -f "$p" ] && [ -s "$p" ]; then return 0; fi
    if [ -d "$p" ]; then
        # An empty directory is what docker creates for a missing bind source - and `-s` alone would
        # accept it, since a directory's size is non-zero.  Heal it; refuse only if it holds something.
        rmdir "$p" 2>/dev/null \
            || die "$p is a directory with content in it - remove it (the client's /etc/machine-id is mounted from it)"
        info "replacing the directory at $p (a missing-file mount created it) with the machine-id file"
    elif [ -e "$p" ] && [ ! -f "$p" ]; then
        die "$p is not a regular file - remove it (the client's /etc/machine-id is mounted from it)"
    fi
    # an EMPTY regular file falls through to the seeding below: a truncated id is not a usable one
    mkdir -p "$(dirname "$p")"
    if [ -s /etc/machine-id ]; then head -1 /etc/machine-id > "$p"
    else tr -d '-' < /proc/sys/kernel/random/uuid > "$p"; fi
    info "seeded the client machine-id ($p, mounted at /etc/machine-id)"
}

# seed_client_machine_id <slice> - the same, for a stack addressed by name, and only when that stack's
# own profiles actually carry the client (the one service that mounts the file).
seed_client_machine_id() {
    case "$(sed -n 's/^COMPOSE_PROFILES=//p' "$(env_file "$1")" 2>/dev/null | tail -1)" in
        *client*) ensure_machine_id "$(machine_id_path)";;
    esac
}

# --- the running binary vs the slice's own tree (trap slice-stale-seeded-build) ---------------
#
# A new slice runs the server image's binaries (ensure_slice_server), so it starts in seconds. But when the slice's
# worktree is AHEAD of the image's revision, that binary is the OLD code and nothing looks wrong: the
# worldserver boots, the mounted SQL applies, characters work, and the feature the slice is about
# is simply absent (item 357's phase 3 lost 19 minutes and blamed the empty hotfix tables for it,
# because the slice's first run drove the pre-port binary be69c5135cc6). The one fact that tells
# the two apart is the binary's own revision, so every entry point that hands a slice to a driver
# compares it with the tree's HEAD.
#
# The oracle is the --version STAMP (CMake's revision_data.h), not the binary's bytes: a rebuild in
# place can keep the revision it was configured with (item 150 measured that), so a match says "not a
# seeded other revision" rather than "this is the tree's code exactly" - enough for this trap, because
# the seed carries the host's own stamp. A `rev ok` is not a licence to skip a rebuild after an edit.

# slice_tree_rev <slice> - the worktree's HEAD, short form (the length the --version banner prints).
# The `|| true` is load-bearing: a reader that FAILS (a missing worktree, a down container) must come
# back as the empty string so the caller can say which of the two it could not read - without it the
# failing command substitution trips the script's `set -e` and the stack tools die with no message at
# all (found by tools/stack/tests/slice-rev-guard.sh, which drives exactly that shape).
slice_tree_rev() {
    git -C "$(stack_dir "$1")/tree" rev-parse HEAD 2>/dev/null | cut -c1-12 || true
}

# slice_running_rev <slice> - the revision the RUNNING worldserver reports, or "" when it cannot be read.
# A build from a dirty tree prints its revision with a trailing `+`; it is kept (hex cut to 12 chars).
slice_running_rev() {
    local rev
    rev="$(docker exec "wow-$1-worldserver" /usr/local/bin/worldserver --version 2>/dev/null \
        | sed -n 's/^TrinityCore rev\. \([0-9a-f]\{7,40\}\)\(+\{0,1\}\) .*/\1\2/p' | head -1 || true)"
    case "$rev" in
        *+) printf '%s+' "$(printf '%s' "${rev%+}" | cut -c1-12)" ;;
        *)  printf '%s' "$rev" | cut -c1-12 ;;
    esac
}

# --- the server a slice runs -----------------------------------------------------------------
# A slice's compose services mount their executables from stacks/active/<name>/server/{bin,lib}. dev-loop.sh puts the
# tree's build there; before the first build it holds the image's.
SERVER_IMAGE="${SERVER_IMAGE:-trinitycore/trinitycore:local}"

# mount_source <container> <destination> - the host path mounted there, or nothing.
mount_source() {
    docker inspect -f "{{range .Mounts}}{{if eq .Destination \"$2\"}}{{.Source}}{{end}}{{end}}" "$1" 2>/dev/null || true
}

# place_server_file <source> <destination> - by a rename: a running server keeps the file it was started from. The
# compiler never writes into a file it has published, so a second link to it is enough.
place_server_file() {
    cp -lf "$1" "$2.new" 2>/dev/null || cp -f "$1" "$2.new"
    mv -fT "$2.new" "$2"
}

# check_server_libs <dir with bin/ and lib/> - both servers find every library inside the server image. One that does
# not would end with status 127 in a restart loop.
check_server_libs() {
    local out
    out="$(docker run --rm --network none --entrypoint sh \
        -v "$1/bin/worldserver:/usr/local/bin/worldserver:ro" -v "$1/bin/bnetserver:/usr/local/bin/bnetserver:ro" \
        -v "$1/lib/libopenssl_ed25519.so:/usr/local/lib/libopenssl_ed25519.so:ro" \
        "$SERVER_IMAGE" -c 'ldd /usr/local/bin/worldserver /usr/local/bin/bnetserver' 2>&1)" \
        || { printf '%s\n' "$out" >&2; return 1; }
    ! grep 'not found' <<<"$out" >&2
}

# ensure_slice_server <slice> - every mounted file exists before compose creates a container (docker would make a
# directory of a missing one). A stack from before the mounts gives its deployed binaries.
ensure_slice_server() {
    local dir file from id=""
    dir="$(stack_dir "$1")"
    mkdir -p "$dir/server/bin" "$dir/server/lib"
    for file in bin/worldserver bin/bnetserver lib/libopenssl_ed25519.so; do
        [ ! -f "$dir/server/$file" ] || continue
        from="$dir/deploy/${file#*/}"
        if [ -f "$from" ]; then
            place_server_file "$from" "$dir/server/$file"
            continue
        fi
        [ -n "$id" ] || id="$(docker create "$SERVER_IMAGE")" || die "cannot read the server from $SERVER_IMAGE"
        docker cp "$id:/usr/local/$file" "$dir/server/$file.new" >/dev/null
        mv -fT "$dir/server/$file.new" "$dir/server/$file"
    done
    [ -z "$id" ] || docker rm "$id" >/dev/null
}

# ensure_slice_rev <slice> - return 1 (with the remedy) when the running binary is not the tree's HEAD.
ensure_slice_rev() {
    local name="$1" want got
    want="$(slice_tree_rev "$name")"
    [ -n "$want" ] || die "cannot read the tree revision of stack '$name' (is $(stack_dir "$name")/tree a git worktree?)"
    got="$(slice_running_rev "$name")"
    [ -n "$got" ] || die "cannot read the running worldserver's revision on stack '$name' (is it up?)"
    if [ "${got%+}" != "$want" ]; then
        printf 'error: stack %s runs %s but its tree is %s\n' "$name" "$got" "$want" >&2
        printf '       a new stack runs the server image'"'"'s binaries, so this one is\n' >&2
        printf '       running other code than its tree holds - build it before driving it:\n' >&2
        printf '         ./dev-loop.sh --stack %s        (or: wow_stack op=build slice=%s)\n' "$name" "$name" >&2
        return 1
    fi
    case "$got" in
        *+) printf 'rev ok: %s runs %s (its tree HEAD, built from uncommitted changes)\n' "$name" "$got" ;;
        *)  printf 'rev ok: %s runs %s (its tree HEAD)\n' "$name" "$got" ;;
    esac
}

# warn_slice_rev <slice> - the same comparison as a WARNING, for the two entry points that cannot
# refuse: `new` (a seeded build is the documented state of a fresh slice - the caller is about to
# build) and `client.sh launch` (a launch is how you look at the slice; `new --launch` legitimately
# reaches the character list on a seeded binary). It never fails; the point is that the driver of a
# seeded slice is TOLD, because the trap's whole danger is that everything looks fine.
warn_slice_rev() {
    local name="$1" want got
    want="$(slice_tree_rev "$name")"; got="$(slice_running_rev "$name")"
    if [ -n "$want" ] && [ -n "$got" ] && [ "${got%+}" = "$want" ]; then return 0; fi
    printf 'warning: stack %s runs %s but its tree is %s\n' "$name" "${got:-<unreadable>}" "${want:-<no worktree>}" >&2
    printf '         a new stack runs the server image'"'"'s binaries, so this slice is not running its own\n' >&2
    printf '         code - build it first:  ./dev-loop.sh --stack %s   (or: wow_stack op=build slice=%s)\n' "$name" "$name" >&2
    return 0
}

# --- the Windows build of a client prefix ---------------------------------------------------------
# The client launcher refuses Windows build 22000, which Wine writes into a prefix it updates. Rewrites the build
# keys of the two `Windows NT\CurrentVersion` stanzas; no wineserver may be running on the prefix.
stamp_win_build() { # stamp_win_build <system.reg>
    local reg="$1"
    [ -f "$reg" ] || { info "no prefix registry at $reg"; return 1; }
    awk '
        /^\[/ { sec = (index($0, "[Software\\\\Microsoft\\\\Windows NT\\\\CurrentVersion]") == 1) \
                     || (index($0, "[Software\\\\Wow6432Node\\\\Microsoft\\\\Windows NT\\\\CurrentVersion]") == 1) }
        sec && /^"CurrentBuild"/       { print "\"CurrentBuild\"=\"26100\"";                n++; next }
        sec && /^"CurrentBuildNumber"/ { print "\"CurrentBuildNumber\"=\"26100\"";          n++; next }
        sec && /^"ProductName"/        { print "\"ProductName\"=\"Microsoft Windows 11\"";  n++; next }
        sec && /^"DisplayVersion"/     { print "\"DisplayVersion\"=\"24H2\"";               n++; next }
        { print }
        END { exit (n >= 8 ? 0 : 1) }
    ' "$reg" > "$reg.stamp" || { rm -f "$reg.stamp"; return 1; }
    chmod --reference="$reg" "$reg.stamp" 2>/dev/null || true
    mv "$reg.stamp" "$reg"
}
