#!/usr/bin/env bash
#
# stack.sh - per-slice bot stacks (roadmap item 58). See docs/dev-stacks.md.
#
#   ./stack.sh template [--with-db-stop]   snapshot the DB datadir (btrfs reflink)
#   ./stack.sh new  <name> [options]       worktree + branch + stack, up and ready
#   ./stack.sh list                        every slice stack and its state
#   ./stack.sh live                        the LIVE stack: ports, binary, drift
#   ./stack.sh status <name>               containers, branch, boss of the tree
#   ./stack.sh logs  <name> [worldserver|db]   follow the stack's log
#   ./stack.sh console <name>              attach the worldserver pty console
#   ./stack.sh exec  <name> <cmd...>       docker exec inside the worldserver
#   ./stack.sh db    <name> "<sql>"        mysql query against the stack's DB
#   ./stack.sh bots  <name>                the stack's online bots
#   ./stack.sh up|down <name>              start/stop without destroying
#   ./stack.sh rm    <name> [--keep-branch] [--keep-db]   tear down cleanly
#   ./stack.sh rm --all
#
# Everything a slice needs lives under stacks/<name>/ - the git worktree
# (tree/), its configs, logs, deploy dir and its own reflinked mysql datadir.
# Nothing is published to the host network, so any number of stacks coexist.
#
# A subagent workflow (stand up, verify, tear down) is in docs/dev-stacks.md;
# the short version is:
#
#   ./stack.sh new slice-x --bots 2
#   ./dev-loop.sh --stack slice-x          # build the slice's tree, deploy, restart
#   ./stack.sh console slice-x             # drive it (printf 'bots list\n' | ...)
#   ./stack.sh logs slice-x                # watch behaviour
#   ./stack.sh rm slice-x                  # containers, datadir, worktree, branch
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACKS="$ROOT/stacks"
TREE="$ROOT/trinitycore"
DB_TEMPLATE="${DB_TEMPLATE:-$STACKS/db-template}"
DB_NAME="${DB_NAME:-wowmidnight-db}"          # source of the template + the DB oracle
SRC_WORLD_CONTAINER="${SRC_WORLD_CONTAINER:-wowmidnight-worldserver}"

log()  { printf '\n=== %s ===\n' "$*"; }
info() { printf '  %s\n' "$*"; }
die()  { printf 'error: %s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

# The MySQL datadir is owned by the container's mysql user (uid 999, and its
# subdirectories are mode 700), so the host user cannot read it: every operation
# on a datadir therefore runs as root inside a throwaway container that sees the
# same btrfs filesystem through the bind mount. `cp --reflink=always` is an
# ioctl, so it still shares the extents with the source (copy-on-write) instead
# of copying bytes.
COPY_IMAGE="${COPY_IMAGE:-trinitycore/circle-ci:debian-13-runner}"
require_copy_image() {
    docker image inspect "$COPY_IMAGE" >/dev/null 2>&1 || die \
        "helper image '$COPY_IMAGE' is missing (it is built by ./build-trinitycore.sh); set COPY_IMAGE=<a Debian-based image with GNU cp>"
}
root_run()   { docker run --rm --user 0:0 -v "$ROOT:/src" -w / "$COPY_IMAGE" "$@"; }
copy_reflink() { root_run cp -a --reflink=always "/src/$1" "/src/$2"; }
root_rm()    { root_run rm -rf "$1"; }
datadir_size() { # datadir_size <stack> - reported from inside the stack's db container
    docker exec "wow-$1-db" du -sh /var/lib/mysql 2>/dev/null | cut -f1 || echo '?'
}

usage() { sed -n '3,/^set -euo/p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//' | sed '$d'; }

stack_dir() { printf '%s/%s' "$STACKS" "$1"; }
env_file()  { printf '%s/.env' "$(stack_dir "$1")"; }
compose()   { # compose <name> <compose args...>
    local name="$1"; shift
    docker compose -p "wow-$name" --env-file "$(env_file "$name")" \
        -f "$ROOT/docker-compose.yml" -f "$STACKS/compose.slice.yml" "$@"
}
exists() { [ -f "$(env_file "$1")" ]; }
require_stack() { exists "$1" || die "no stack '$1' (./stack.sh list)"; }

wait_healthy() { # wait_healthy <name> [timeout]
    local name="$1" t="${2:-180}" started; started=$(date +%s)
    printf '  waiting for wow-%s-db to be healthy' "$name"
    until [ "$(docker inspect -f '{{.State.Health.Status}}' "wow-$name-db" 2>/dev/null)" = "healthy" ]; do
        [ $(( $(date +%s) - started )) -gt "$t" ] && { echo; die "wow-$name-db not healthy after ${t}s"; }
        printf '.'; sleep 2
    done
    echo " ok"
}

world_port() { # world_port <container> - the port its own config listens on; empty/0 when it binds none
    # A slice stack deliberately runs `WorldServerPort = 0` (cmd_slice) so concurrent slices cannot
    # clash, so the port probe in wait_world_ready simply does not apply there.
    docker exec "$1" bash -c "grep -hoE '^WorldServerPort[[:space:]]*=[[:space:]]*[0-9]+' /configs/worldserver.conf 2>/dev/null | grep -oE '[0-9]+$'" 2>/dev/null \
        | head -1 | tr -d '[:space:]'
}

init_boot_lines() { # init_boot_lines <container> <since-epoch> - 'World initialized' lines in that window
    # `grep -c` and not `grep -q`: -q returns at the first match, which SIGPIPEs `docker logs`, and
    # the `pipefail` above then makes the pipeline report 141 even though the line was found (see
    # wait_world_ready for the measurement). A count reads the whole stream, so nothing dies early.
    local n
    n=$(docker logs --since "$2" "$1" 2>&1 | grep -c 'World initialized' || true)
    printf '%s' "${n:-0}"
}

wait_world_ready() { # wait_world_ready <name> [timeout]
    # Readiness = the boot line, or a connect to the world port for a stack that binds one.
    # The 240 s timeout is generous on purpose (measured boots are 11-29 s of world init) and a
    # timeout is a WARNING rather than a fatal error, because the expensive mistake here is a slice
    # abandoning a working stack. Slice `RubyLifePoolsPrep` (2026-09-27) supplied the reason: one
    # `up` waited the full 240 s and gave up while `docker ps` showed the container `Up 8 seconds`,
    # i.e. it had (re)started right as the gate expired. Item 147 then found the fault in the gate
    # itself: `docker logs ... | grep -q` returns as soon as it matches, `docker logs` is killed by
    # SIGPIPE, and the `pipefail` at the top of this file turns that pipeline into 141 - so on any
    # container that has written more than one pipe buffer (64 KiB) of stdout the gate *reads the
    # boot line* and still concludes "not ready". Reproduced end to end (2026-09-27,
    # wow-loadercrash-worldserver, 246,763 bytes of stdout with the line at line 2038): `stack.sh up`
    # waited the full 240 s while the container was `running`, RestartCount 0, ExitCode 0, OOMKilled
    # false and its own log carried `World initialized in 0 minutes 10 seconds`. The rule is the pipe
    # buffer (`fcntl(F_GETPIPE_SZ)` = 65,536 B on this host): a *fresh* container passes only while
    # its whole stdout is under it, because `docker logs` then writes everything and exits 0 before
    # `grep` exits (throwaway containers: 12 bytes = status 0, 1.29 MB = 141) - and a *restarted*
    # container keeps its previous run's stdout, so it is over the buffer before the new boot writes
    # a line and the gate can never see that boot. That is the slice's case: an established stack
    # (bots on the console appender push it over 64 KiB within seconds), whose every `up` was blind.
    # Hence `init_boot_lines`: a count reads the whole stream, so no writer is ever killed early.
    # `--since` the container's own start keeps the previous run's line from satisfying this one (a
    # restarted container keeps its stdout, so a stale `World initialized` would otherwise pass a
    # stack whose new boot has not finished yet).
    # The timeout report prints the container's start time and RestartCount: that is the datum a
    # teardown destroys and the only easy way to tell a restart from a slow boot. In the slice's case
    # that `Up 8 seconds` was a real restart; the blindness above is what made it look like a boot
    # that had failed, because a gate that cannot see the line cannot tell either case apart.
    # (Do not read the `DBErrors.log.<utc>` rotations as boot stamps: that appender rotates at
    # 10 MB - `Appender.DBErrors=2,2,0,/logs/DBErrors.log,w,10485760` - so every window is exactly
    # 10,587,420 bytes / 101,687 lines, the windows are byte-identical, and the last line is a
    # byte-budget boundary rather than a stop point.)
    local name="$1" t="${2:-240}" started port c since started_at
    c="wow-$name-worldserver"
    started=$(date +%s)
    # `|| true`: world_port fails when the container does not exist, and a failing command
    # substitution in an assignment is fatal under `set -e` - which would abort `up` before the
    # NO SUCH CONTAINER warning below could explain what happened.
    port=$(world_port "$c" || true)
    started_at=$(docker inspect -f '{{.State.StartedAt}}' "$c" 2>/dev/null || true)
    since=$(date -u -d "$started_at" +%s 2>/dev/null || true); since=${since:-0}
    since=$(( since > 2 ? since - 2 : 0 ))   # tolerate daemon/container clock skew
    printf '  waiting for %s to initialize' "$c"
    while :; do
        if [ "$(init_boot_lines "$c" "$since")" -gt 0 ]; then echo " ok (boot line)"; return 0; fi
        if [ -n "$port" ] && [ "$port" != 0 ] \
           && docker exec "$c" bash -c "exec 3<>/dev/tcp/127.0.0.1/$port" 2>/dev/null; then
            echo " ok (port $port)"; return 0
        fi
        if [ $(( $(date +%s) - started )) -gt "$t" ]; then
            # `|| true` again: when the container does not exist, `docker inspect` fails, and the
            # bare assignment aborts the function under `set -e` - which is the very case this
            # warning exists for (measured 2026-09-27: it printed nothing at all).
            local cstate; cstate=$(docker inspect -f 'started {{.State.StartedAt}}  restarts {{.RestartCount}}' "$c" 2>/dev/null || true)
            echo
            info "warning: wow-$name-worldserver did not report readiness in ${t}s - that is NOT proof it is broken."
            info "warning:   ${cstate:-NO SUCH CONTAINER (never started, or removed) - so ./stack.sh logs $name will be empty too}"
            info "warning:   a restart count above 0, or a start time later than this wait began, means it died and was"
            info "warning:   replaced rather than being slow - look for a boot that never finished in its log."
            info "warning:   Check before abandoning the stack:  ./stack.sh logs $name ; docker ps"
            return 1
        fi
        printf '.'; sleep 2
    done
}

# ---------------------------------------------------------------------------
# template: a btrfs reflink snapshot of the live DB datadir
# ---------------------------------------------------------------------------
cmd_template() {
    local with_db_stop=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --with-db-stop) with_db_stop=1 ;;
            *) die "unknown option for template: $1" ;;
        esac; shift
    done

    [ -d "$ROOT/mysql" ] || die "$ROOT/mysql does not exist (run the live stack once)"
    [ "$(stat -f -c %T "$ROOT")" = "btrfs" ] || \
        printf 'warning: %s is not btrfs; reflink cloning will copy every byte\n' "$ROOT" >&2
    require_copy_image

    # Whatever happens below (including a failed copy), the source stack must be
    # running again when this function returns - the live stack is shared with
    # everything else on this machine.
    cleanup_source() {
        docker start "$DB_NAME" >/dev/null 2>&1 || true
        for _ in $(seq 1 90); do
            [ "$(docker inspect -f '{{.State.Health.Status}}' "$DB_NAME" 2>/dev/null)" = "healthy" ] && break
            sleep 2
        done
        docker start "$SRC_WORLD_CONTAINER" >/dev/null 2>&1 || true
    }
    trap cleanup_source EXIT

    log "Quiescing the source stack ($SRC_WORLD_CONTAINER${with_db_stop:+, $DB_NAME})"
    docker stop "$SRC_WORLD_CONTAINER" >/dev/null 2>&1 || true
    [ "$with_db_stop" = 1 ] && docker stop "$DB_NAME" >/dev/null

    log "Reflink-cloning mysql -> stacks/db-template/mysql"
    root_rm /src/stacks/db-template/mysql
    mkdir -p "$DB_TEMPLATE"
    local used_before used_after
    used_before="$(df --output=used -B1 "$ROOT" | tail -1)"
    copy_reflink mysql stacks/db-template/mysql \
        || die "reflink clone failed (is $ROOT on btrfs? see docs/dev-stacks.md)"
    used_after="$(df --output=used -B1 "$ROOT" | tail -1)"

    local datadir; datadir="$(root_run du -sh /src/stacks/db-template/mysql | cut -f1)"
    local datadir_kib; datadir_kib="$(root_run du -s -B1 /src/stacks/db-template/mysql | cut -f1)"   # bytes
    local delta=$(( (used_after - used_before) / 1024 ))
    local delta_pct=$(( delta * 100 / (datadir_kib / 1024) ))
    {
        printf 'source_stack=%s\n'      "${SRC_WORLD_CONTAINER}"
        printf 'captured=%s\n'          "$(date -Iseconds)"
        printf 'branch=%s\n'            "$(git -C "$TREE" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
        printf 'revision=%s\n'          "$(git -C "$TREE" rev-parse --short HEAD 2>/dev/null || echo unknown)"
        printf 'patch_series=%s\n'      "$(ls "$ROOT/local_sql_fixes/cpp/patches"/0*.patch 2>/dev/null | wc -l)"
        printf 'datadir=%s\n'           "$datadir"
        printf 'fs_used_delta_kib=%s\n' "$delta"
        printf 'fs_used_delta_pct=%s\n' "$delta_pct"
    } > "$DB_TEMPLATE/REVISION"

    cleanup_source
    trap - EXIT

    log "Template ready: $DB_TEMPLATE"
    info "revision $(sed -n 's/^revision=//p' "$DB_TEMPLATE/REVISION"), datadir $datadir"
    # `cp --reflink=always` cannot silently fall back - it fails on a filesystem
    # without reflink - so the copy's success is the primary proof; the
    # filesystem delta is the reading, and it is small only when extents are
    # shared (unrelated writes on a busy filesystem inflate it slightly).
    if [ "$delta" -lt $(( datadir_kib / 1024 / 4 )) ]; then
        info "copy-on-write: the filesystem gained ${delta} KiB (${delta_pct}% of ${datadir}) - extents shared, not copied"
    else
        info "warning: the filesystem gained ${delta} KiB (${delta_pct}% of ${datadir}) - the clone may not be sharing extents (is $STACKS on btrfs?)"
    fi
    printf '  a slice stack clones this in ~1 s; refresh it whenever the source DB changes in a way a slice should inherit\n'
}


# ---------------------------------------------------------------------------
# new: worktree + branch + per-stack dirs + stack
# ---------------------------------------------------------------------------
cmd_new() {
    local name="${1:-}"; shift || true
    [ -n "$name" ] || die "usage: stack.sh new <name> [--bots N] [--max M] [--branch B] [--from REV] [--clone-data] [--with-bnetserver]"
    case "$name" in wowmidnight|wow-*) die "pick a slice name that is not the main stack ('$name')";; esac

    local bots=2 max=4 branch="slice/$name" from="bots" clone_data=0 with_bnet=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --bots)      bots="${2:?}"; shift ;;
            --max)       max="${2:?}"; shift ;;
            --branch)    branch="${2:?}"; shift ;;
            --from)      from="${2:?}"; shift ;;
            --clone-data) clone_data=1 ;;
            --with-bnetserver) with_bnet=1 ;;
            *) die "unknown option for new: $1" ;;
        esac; shift
    done

    exists "$name" && die "stack '$name' already exists (./stack.sh rm $name first)"
    [ -d "$DB_TEMPLATE/mysql" ] || die "no DB template; run ./stack.sh template first"
    require_copy_image
    git -C "$TREE" show-ref --verify --quiet "refs/heads/$branch" && die "branch '$branch' already exists"

    local dir; dir="$(stack_dir "$name")"
    log "Creating stack '$name' under $dir"
    mkdir -p "$dir/logs/worldserver" "$dir/deploy" "$dir/tree"
    chmod -R 777 "$dir/logs" 2>/dev/null || true   # the container runs as uid 1001; Appender.Server must be able to create Server.log

    # 1. the code: a worktree on its own branch, so the slice can edit and
    #    build without touching the main tree the other slices use.
    log "git worktree + branch $branch (from $from)"
    git -C "$TREE" worktree add "$dir/tree" -b "$branch" "$from" >/dev/null
    info "worktree: $dir/tree"

    # 2. the data: a reflink clone of the DB template (~1 s, no extra bytes)
    log "Reflink-cloning the DB template"
    local used_before used_after
    used_before="$(df --output=used -B1 "$ROOT" | tail -1)"
    copy_reflink stacks/db-template/mysql "stacks/$name/mysql"
    used_after="$(df --output=used -B1 "$ROOT" | tail -1)"
    local clone_kib=$(( (used_after - used_before) / 1024 ))
    local dd_kib; dd_kib=$(( $(root_run du -s -B1 "/src/stacks/$name/mysql" | cut -f1) / 1024 ))
    info "mysql: $dir/mysql ($(( clone_kib * 100 / (dd_kib ? dd_kib : 1) ))% of its $(( dd_kib / 1024 / 1024 )) GiB came from the filesystem - the rest is shared with the template)"

    # 3. the configs: the main configs with slice-safe values
    log "Preparing configs (bot pool $bots/$max${clone_data:+, data cloned})"
    mkdir -p "$dir/configs"
    cp -a "$ROOT/configs/." "$dir/configs/"
    sed -i -E \
        -e "s/^Bot\.AutoLogin\.Min *=.*/Bot.AutoLogin.Min = $bots/" \
        -e "s/^Bot\.AutoLogin\.Max *=.*/Bot.AutoLogin.Max = $max/" \
        -e "s/^WorldServerPort *=.*/WorldServerPort = 0/" \
        "$dir/configs/worldserver.conf"
    grep -E '^(Bot\.AutoLogin\.(Min|Max)|WorldServerPort)' "$dir/configs/worldserver.conf" | sed 's/^/  /'

    local data_dir="$ROOT/data"
    if [ "$clone_data" = 1 ]; then
        log "Reflink-cloning data/ (~30 GB of extents, no new bytes)"
        cp -a --reflink=always "$ROOT/data" "$dir/data"
        data_dir="$dir/data"
    fi

    # 4. the env the compose override interpolates. The relative dirs need a
    #    leading ./ or compose parses them as *named volumes* ("refers to
    #    undefined volume stacks/<name>/configs").
    cat > "$(env_file "$name")" <<EOF
# slice stack '$name' (see docs/dev-stacks.md) - written by stack.sh new
STACK_NAME=$name
STACK_DIR=./stacks/$name
LOGS_DIR=./stacks/$name/logs
CONFIGS_DIR=./stacks/$name/configs
DEPLOY_DIR=./stacks/$name/deploy
DATA_DIR=$data_dir
DB_BUFFER_POOL=512M
COMPOSE_PROFILES=$([ "$with_bnet" = 1 ] && printf bnetserver)
EOF
    sed -n '1,99p' "$(env_file "$name")" >/dev/null

    # 5. a note for whoever lands in this directory in six weeks
    cat > "$dir/README.md" <<EOF
# slice stack: $name

branch \`$branch\` (worktree \`tree/\`), own mysql datadir (reflinked), own logs and configs,
no published ports. Manage it with \`./stack.sh\` from the repo root; the subagent workflow is in
\`docs/dev-stacks.md\`. Built by \`stack.sh new\` at $(date -Iseconds).
EOF

    log "Starting the stack"
    compose "$name" up -d >/dev/null
    wait_healthy "$name"
    wait_world_ready "$name"
    cmd_status "$name"
}

# ---------------------------------------------------------------------------
# live: the one port-publishing stack (promoted with ./work.sh promote)
# ---------------------------------------------------------------------------
cmd_live() {
    log "live stack (the only one publishing ports; the game client connects here)"
    docker compose -f "$ROOT/docker-compose.yml" ps --format '  {{.Name}}  {{.Status}}' 2>/dev/null || true
    info "ports  : $(docker port wowmidnight-worldserver 2>/dev/null | tr '\n' ' ')$(docker port wowmidnight-bnetserver 2>/dev/null | tr '\n' ' ')"
    local img live
    img="$(docker run --rm --entrypoint worldserver trinitycore/trinitycore:local --version 2>/dev/null | head -1 || echo 'image not built')"
    live="$(docker exec wowmidnight-worldserver /usr/local/bin/worldserver --version 2>/dev/null | head -1 || echo 'not running')"
    info "image  : $img"
    info "live   : $live"
    [ "$img" = "$live" ] || info "drift  : the live stack runs a dev-loop artifact, not the image - ./work.sh promote fixes it"
    info "bots   : $(docker exec wowmidnight-db mysql -uroot -ptrinitycore -N -B characters \
        -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null || echo '?') online"
    info "logs   : logs/worldserver/Server.log"
    info "promote: ./work.sh promote   (rebuild the image + re-stand the live stack after committing to main)"
}

# ---------------------------------------------------------------------------
# inspection
# ---------------------------------------------------------------------------
cmd_list() {
    shopt -s nullglob
    local dirs=("$STACKS"/*/)
    shopt -u nullglob
    printf '%-18s %-28s %-10s %s\n' SLICE BRANCH STATE BOTS
    for d in "${dirs[@]}"; do
        local n; n="$(basename "$d")"
        [ "$n" = "db-template" ] && continue
        [ -f "$d/.env" ] || continue
        local br state bots
        br="$(git -C "$d/tree" rev-parse --abbrev-ref HEAD 2>/dev/null || echo -)"
        state="$(docker inspect -f '{{.State.Status}}' "wow-$n-worldserver" 2>/dev/null || echo stopped)"
        bots="$(docker exec "wow-$n-db" mysql -uroot -ptrinitycore -N -B characters \
                -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null || echo -)"
        printf '%-18s %-28s %-10s %s\n' "$n" "$br" "$state" "$bots"
    done
    if [ -d "$DB_TEMPLATE/mysql" ]; then
        printf '\ntemplate: %s (revision %s, %s, CoW cost %s KiB)\n' "$DB_TEMPLATE" \
            "$(sed -n 's/^revision=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)" \
            "$(sed -n 's/^datadir=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)" \
            "$(sed -n 's/^fs_used_delta_kib=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)"
    else
        printf '\ntemplate: none (./stack.sh template)\n'
    fi
}

cmd_status() {
    local name="$1"; require_stack "$name"
    local dir; dir="$(stack_dir "$name")"
    log "slice stack '$name'"
    info "worktree : $dir/tree ($(git -C "$dir/tree" rev-parse --abbrev-ref HEAD 2>/dev/null) @ $(git -C "$dir/tree" rev-parse --short HEAD 2>/dev/null))"
    info "configs  : $dir/configs   logs: $dir/logs/worldserver"
    info "mysql    : $dir/mysql ($(datadir_size "$name"))"
    compose "$name" ps --format '  {{.Name}}  {{.Status}}' 2>/dev/null || true
    local bins; bins="$(docker exec "wow-$name-worldserver" /usr/local/bin/worldserver --version 2>/dev/null | head -1 || true)"
    [ -n "$bins" ] && info "binary   : $bins"
    local bots; bots="$(docker exec "wow-$name-db" mysql -uroot -ptrinitycore -N -B characters \
        -e 'SELECT COUNT(*) FROM characters WHERE online=1' 2>/dev/null || echo '?')"
    info "bots online: $bots"
}

cmd_bots() {
    local name="$1"; require_stack "$name"
    docker exec "wow-$name-db" mysql -uroot -ptrinitycore characters \
        -e "SELECT c.name, c.level, c.online, r.guide_key, r.step FROM characters c \
            LEFT JOIN character_bot_route r ON r.guid = c.guid WHERE c.online = 1 ORDER BY c.level DESC;"
}

cmd_logs() {
    local name="$1" what="${2:-worldserver}"; require_stack "$name"
    case "$what" in
        worldserver) tail -f "$(stack_dir "$name")/logs/worldserver/Server.log" ;;
        db)          docker logs -f "wow-$name-db" ;;
        *)           docker logs -f "wow-$name-$what" ;;
    esac
}

cmd_console() {
    local name="$1"; require_stack "$name"
    docker attach "wow-$name-worldserver"
}

cmd_exec() {
    local name="$1"; shift; require_stack "$name"
    docker exec -it "wow-$name-worldserver" "$@"
}

cmd_db() {
    local name="$1"; shift; require_stack "$name"
    docker exec "wow-$name-db" mysql -uroot -ptrinitycore -e "$*"
}

cmd_up()   { local n="$1"; require_stack "$n"; compose "$n" up -d >/dev/null; wait_healthy "$n"; wait_world_ready "$n"; }
cmd_down() { local n="$1"; require_stack "$n"; compose "$n" stop; }

# ---------------------------------------------------------------------------
# rm: tear a slice down completely
# ---------------------------------------------------------------------------
cmd_rm() {
    local name="" keep_branch=0 keep_db=0 all=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --all) all=1 ;;
            --keep-branch) keep_branch=1 ;;
            --keep-db) keep_db=1 ;;
            -*) die "unknown option for rm: $1" ;;
            *) name="$1" ;;
        esac; shift
    done

    if [ "$all" = 1 ]; then
        shopt -s nullglob
        local dirs=("$STACKS"/*/); shopt -u nullglob
        for d in "${dirs[@]}"; do
            local n; n="$(basename "$d")"
            [ "$n" = "db-template" ] && continue
            [ -f "$d/.env" ] && cmd_rm "$n"
        done
        return
    fi

    [ -n "$name" ] || die "usage: stack.sh rm <name>|--all [--keep-branch] [--keep-db]"
    require_stack "$name"
    local dir; dir="$(stack_dir "$name")"

    log "Tearing down stack '$name'"
    compose "$name" down --remove-orphans >/dev/null 2>&1 || true
    docker rm -f "wow-$name-db" "wow-$name-worldserver" "wow-$name-bnetserver" "wow-$name-builder" >/dev/null 2>&1 || true
    # Its own build volume goes; the ccache volume is shared with every stack and stays.
    docker volume rm "wow-$name-builder-build" >/dev/null 2>&1 || true

    local br; br="$(git -C "$dir/tree" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
    git -C "$TREE" worktree remove --force "$dir/tree" >/dev/null 2>&1 || true
    git -C "$TREE" worktree prune
    if [ "$keep_branch" = 0 ] && [ -n "$br" ] && [ "$br" != "bots" ]; then
        # Keep the commits if the branch is not merged anywhere: the slice's work
        # is the point of the stack, so only delete a branch already integrated.
        if git -C "$TREE" merge-base --is-ancestor "$br" bots 2>/dev/null; then
            git -C "$TREE" branch -D "$br" >/dev/null && info "branch $br deleted (already in bots)"
        else
            info "branch $br kept (not integrated into bots yet - ./stack.sh rm --keep-branch to silence this)"
        fi
    fi

    [ "$keep_db" = 1 ] || root_rm "/src/stacks/$name/mysql"
    # Keep the logs: Appender.Server's Server.log is the debug-level evidence a
    # verification needs *after* the stack is gone (this used to delete it, which
    # cost us a slice's run evidence once).
    if [ -d "$dir/logs" ]; then
        local kept="./stacks/$name-logs-$(date +%Y%m%d-%H%M%S)"
        mv "$dir/logs" "$kept" && info "logs kept: $kept"
    fi
    rm -rf "$dir"
    [ -d "$dir" ] && printf '  note: %s still exists\n' "$dir"
    log "Stack '$name' removed"
}

# ---------------------------------------------------------------------------
case "${1:-}" in
    template) shift; cmd_template "$@" ;;
    new)      shift; cmd_new "$@" ;;
    list)     shift; cmd_list "$@" ;;
    live)     shift; cmd_live "$@" ;;
    status)   shift; cmd_status "${1:?usage: stack.sh status <name>}" ;;
    bots)     shift; cmd_bots "${1:?usage: stack.sh bots <name>}" ;;
    logs)     shift; cmd_logs "${1:?usage: stack.sh logs <name> [worldserver|db]}" "${2:-worldserver}" ;;
    console)  shift; cmd_console "${1:?usage: stack.sh console <name>}" ;;
    exec)     shift; cmd_exec "${1:?usage: stack.sh exec <name> <cmd...>}" "${@:2}" ;;
    db)       shift; cmd_db "${1:?usage: stack.sh db <name> \"<sql>\"}" "${@:2}" ;;
    up)       shift; cmd_up "${1:?usage: stack.sh up <name>}" ;;
    down)     shift; cmd_down "${1:?usage: stack.sh down <name>}" ;;
    rm)       shift; cmd_rm "$@" ;;
    ""|-h|--help|help) usage ;;
    *) die "unknown command '$1' (./stack.sh help)" ;;
esac
