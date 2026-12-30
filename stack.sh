#!/usr/bin/env bash
#
# stack.sh - per-slice bot stacks (roadmap item 58). See docs/dev-stacks.md.
#
#   ./stack.sh template [--with-db-stop] [--with-client]
#                                          snapshot the DB datadir (btrfs reflink); STOPS and
#                                          restarts the live worldserver (~20 s); --with-client
#                                          also snapshots the game client + Wine prefix
#   ./stack.sh template --client-only [--force]
#                                          refresh ONLY stacks/client-template/client from ./client
#                                          (reflink; skipped when the build already matches; no DB, no stop)
#   ./stack.sh template --roll-forward     bring the DB template to the last promoted revision without
#                                          stopping live: its SQL updates and live's compiled guides are
#                                          applied to a copy, which then replaces the template (the merge
#                                          queue runs it after a landing; the roster stays the capture's)
#   ./stack.sh new  <name> [options]       worktree + branch + stack, up and ready
#          options: --bots N --max M --branch B --from REV --clone-data --with-bnetserver
#                   --no-wait --no-start --launch --hold-client OPTIONS --live-guides --reuse --fresh --no-sweep --allow-build-mismatch --force
#                   --stage FILE [--suffix X]   |   --ref ENCOUNTER[@D][:CODE#FIGHT]|run:RUN ... [--suffix X]
#                   --bots N          the pool size (default 2): sets Bot.AutoLogin.Min, and
#                                     Bot.AutoLogin.Max too unless --max overrides it. It sets a
#                                     COUNT, not a choice: the pool keeps the first min(Max, enabled
#                                     roster entries) enabled bots online in guid order, and the
#                                     clone's roster is the live one. Named bots: `party` below.
#                   --max M           the pool cap alone, for a slice whose Min must differ from it
#                   --with-client     also stand up a game client for this slice: one *container-
#                                     local, X-free* compositor running the headless backend only -
#                                     agent-only, with no window and no host compositor involved, so
#                                     the client renders through winewayland with no X server at
#                                     all and the agent gets pixels (grim/wf-recorder) and input
#                                     (client-inputd/keyinject) on the same surface - for ~13% of a
#                                     core against Xvfb's ~110%.  It needs nothing from the host at
#                                     all, neither its input path nor its compositor.  See
#                                     docs/dev-stacks.md -> Client slice.
#                   --from REV        the base of a new slice branch (default: refs/promoted/bots, the
#                                     last promoted revision; `bots` while none is recorded)
#                   --no-wait         do not wait for the worldserver's first boot - the DB is still
#                                     awaited (the guide checksum and the slice's own SQL need it).
#                                     Saves the 12 s boot gate of a `new` whose slice is about to be
#                                     rebuilt anyway: `./dev-loop.sh --stack <name>` boots it again at
#                                     the end of that build, and that boot is the real gate
#                   --hold-client OPTIONS
#                                     start the client while the slice boots and stages, its login held;
#                                     `./client.sh <name> launch OPTIONS` lets it in (OPTIONS has --enter)
#                   --live-guides     replace the slice's compiled guides with the live DB's (about 20 s), for a
#                                     slice that works on guide compilation or import. Without it the
#                                     slice keeps the guides of the DB template it is cloned from;
#                                     `reset-db` + `up` follow the choice made here
#                   --no-start        create the worktree, DB clone, configs and .env, but start no
#                                     container (./stack.sh up <name> does that later, with the
#                                     --with-client realm repoint and client account it skipped)
#                   --allow-build-mismatch  `new` refuses when the client build the slice's core
#                                     expects (newest build_info row in its sql/updates/auth) is not
#                                     the build in data/BUILD - the worldserver would crash-loop on
#                                     the DB2 layouts (item 534 gap 8). This opts out.
#                   --launch          launch the slice's client in this same call, as one
#                                     `./stack.sh new` instead of a second `./client.sh <name> launch`.
#                                     Requires --with-client, and is explicit so it always launches.
#                   --reuse           (the default) when the slice branch already exists with work
#                                     not yet in `bots` - a slice `rm` reaped left it - attach the new
#                                     worktree to that branch instead of dying: the collision that
#                                     cost 22% of `new` calls a second spawn (2026-10-03).
#                   --fresh           the opposite: die instead of reusing an un-integrated branch.
#                   --force           start the worldserver even when the host has no room for one (see `up`)
#                   --no-sweep        skip the pre-create sweep of stacks older than
#                                     STACK_STALE_HOURS (default 3) - what a session-start reaper
#                                     cannot catch because the leak happened inside the session.
#   ./stack.sh list                        every slice stack and its state and age, plus any
#                                          *unregistered* stack directory under stacks/active/ (a
#                                          skeleton with no .env, which `list` used to skip and
#                                          `rm --all` never reached)
#   ./stack.sh live                        the LIVE stack: ports, binary, drift
#   ./stack.sh status <name>               containers, branch, boss of the tree
#   ./stack.sh client <name> <op...>       the slice's headless game client (forwards to ./client.sh;
#                                          `./client.sh --help` lists the ops - see docs/dev-stacks.md)
#   ./stack.sh logs  <name> [worldserver|db|client] [--no-follow|--lines N|--grep RE]
#                                          follow the stack's log; any of those flags turns the follow
#                                          off and delegates to
#                                          tools/observe/observe <name> logs --what <what>
#   ./stack.sh console <name> [ "<line>" ] attach the worldserver pty console; with a line it goes
#                                          through tools/observe/observe <name> console instead
#   ./stack.sh stage <name> <file> [--timeout S] [--suffix X]
#   ./stack.sh stage <name> --ref ENCOUNTER[@D][:CODE#FIGHT]|run:RUN [--ref ...] [--timeout S] [--suffix X]
#                                          the .stage of a stored Warcraft Logs reference (`wcl-ref list`):
#                                          the encounter's default, or the stored kill code#fight (@D names
#                                          the difficulty when several are stored); run:RUN is a stored
#                                          raider.io run, its party with its key and route. Several --ref stage
#                                          one raid each, in one file (`stage-library compose`; a bot name
#                                          two references share is respelled in the later one).
#                                          run a stage file (`.bots` lines) on the slice: `stage-library
#                                          check` runs first and a line it cannot parse or resolve (kinds
#                                          parse, unknown-id) stops the call with exit 2; --suffix X
#                                          appends X to every bot name (a name is cut to keep the game's
#                                          12 characters) and stages <stem>-X.stage, so a fresh roster
#                                          needs no rename script. The file is copied to
#                                          stacks/active/<name>/stage/ (/stage in the container), send
#                                          `bots stage <file>` through observe console, wait (default
#                                          600 s) for the Bots.log "Stage '<file>' done" line, print it
#                                          and every logs/worldserver/stage/<file>.out line that is
#                                          not ok/exists. Exit 0 only with 0 failed/refused/timed out;
#                                          1 otherwise; 2 on a usage error. `new ... --stage <file>
#                                          [--suffix X]` (or `--ref ...` as above) checks the file the same way, sets
#                                          Bot.Stage.File so the first boot on the slice's database runs
#                                          it (a restart does not re-run it), waits for the done line, prints the time from `new` to staged and exits 1 when
#                                          a line failed, was refused or timed out.
#   ./stack.sh exec  <name> <cmd...>      docker exec inside the worldserver (a tty only when the
#                                          caller has one; otherwise tools/observe/observe exec)
#   ./stack.sh db    <name> "<sql>"        mysql query against the stack's DB
#   ./stack.sh db --batch <name> "<sql>"   the same as machine-readable rows (mysql -N -B: tab
#                                          separated, no column header).  A caller that parses the
#                                          result needs it: the default output's first line is the
#                                          column header, so "the first cell" is the column NAME
#                                          (client-actions.py's assert-db, 2026-10-06).
#   ./stack.sh bots  <name>                the stack's online bots
#   ./stack.sh party <name> A,B,C,D,E [--timeout S] [--no-wait]
#                                          stage exactly those bots online: refuses a name that is not
#                                          a roster bot (or is stopped on a guide step, or a Max below
#                                          the set), disables every roster row and enables exactly
#                                          those, prints each bot's predicted Dungeon Finder seat (guid
#                                          order + class roles), then waits until `.bots list` shows
#                                          exactly that set in world twice 40 s apart (default 300 s)
#   ./stack.sh up <name> [--force] | down <name>
#                                          start / stop without destroying: `down` removes the stack's
#                                          containers and its project network (the datadir, configs, logs
#                                          and deploy dir stay), `up` recreates them and restores the
#                                          deployed binaries (`up` and `new` exit 3 at once when the host
#                                          has no room for one more slice worldserver - `usage servers`:
#                                          max_servers, the available memory and one Claude Code
#                                          session's share, max_servers_per_session; --force, for a
#                                          person, starts it anyway) (`up` refuses a stack whose running
#                                          worldserver is not its tree's HEAD - the seeded host build;
#                                          trap slice-stale-seeded-build). Each stack's network is its own
#                                          /24 from STACK_SUBNET_POOL (default 10.200.0.0/14), recorded as
#                                          STACK_SUBNET in the stack's .env, not a /16 of the daemon's pool
#   ./stack.sh reset-db <name>             a slice's bots start over without a new build: take its containers down
#                                          (as `down`), replace its MySQL datadir with a new reflink of the DB
#                                          template (as `new` does) and remove the bots' event archive
#                                          (logs/worldserver/bots-events.sqlite, -wal, -shm). The tree, build,
#                                          configs, deploy directory, logs and branch stay. `up` then starts
#                                          it, with the compiled guides and the branch's SQL applied as after
#                                          `new`. Refused while an `mplus-run play` or `dev-loop.sh` of the
#                                          slice runs; slices only, never the live stack.
#   ./stack.sh prune-networks [--remove]   the wow-* project networks that have no stack directory under
#                                          stacks/active/ and no running container: listed (dry run), and
#                                          removed only with --remove
#   ./stack.sh rev <name>                  the running worldserver's revision vs the tree's HEAD
#   ./stack.sh opcode-trace <name> [on|off|status]
#                                          the slice's opt-in packet trace (item 562): logger
#                                          network.opcode.trace -> logs/worldserver/Opcode.log, applied by
#                                          `reload config` when the slice runs; read it with
#                                          tools/observe/observe <name> opcodes. Slices only, never live.
#   ./stack.sh hold  <name> [reason]       mark the stack 'awaiting review' (writes the timestamp +
#                                          reason into <dir>/.hold): `rm --stale`, the session
#                                          sweeps and `new`'s pre-sweep skip it and report it as
#                                          held until the orchestrator reaps it with `rm <name>`
#                                          or ./stack.sh release <name> drops the hold
#   ./stack.sh release <name>              drop the hold (does not reap - the stack stays up)
#   ./stack.sh rm    <name> [--keep-branch] [--keep-db] [--drop-branch] [--force]   tear down cleanly
#                                          (an un-integrated branch is KEPT by default - the slice's
#                                          work is the point; --drop-branch deletes it, losing it)
#                                          (a branch in `bots` is kept too while a landing holds the
#                                          landing lock: --drop-branch is the only delete then)
#                                          (a worktree with uncommitted changes is NOT reaped unless
#                                          --force: the reap keeps no log archive, so that work is lost)
#   ./stack.sh rm --all                    every registered stack *and* every unregistered stack
#                                          directory
#   ./stack.sh rm --stale <hours>          every stack whose `new` stamp is older than <hours> -
#                                          what a killed or crashed agent leaves behind;
#                                          a stack whose creating run is alive (.run) is kept,
#                                          a stack with bots online is reported and kept, and so is
#                                          one whose worktree has uncommitted changes, and so is a
#                                          held one (held (awaiting review); see `hold`)
#   ./stack.sh rm -- <name>                a name beginning with '-'. Option parsing would read it
#                                          as a flag, so `--` ends it and the rest is the name - the
#                                          same form works for every command that takes a name.
#                                          (`new` still refuses to *create* one: a slice name cannot
#                                          begin with '-'.)
#
# Everything a slice needs lives under stacks/active/<name>/ - the git worktree
# (tree/), its configs, logs, deploy dir and its own reflinked mysql datadir.
# Nothing is published to the host network, so any number of stacks coexist.
#
# Those directories - and `client/`, `data/`, `mysql/`, `tdb/`, `logs/` beside them - are *runtime*
# data, not source: since roadmap item 318 they live in RUNTIME_ROOT, outside the checkout, and the
# paths named above are symlinks into it, so a copy of this repository carries links instead of
# ~285 GB. `tools/stack/runtime-relocate.sh --check|--apply|--undo` moves them and verifies it; the
# one place this file has to honour is the `-RH` in the copiers, annotated below.
#
# stacks/active/ is the cleanup boundary: `rm`, `rm --all` and the unregistered-skeleton sweep only
# ever look inside it. The templates (`stacks/db-template`, `stacks/client-template`) stay directly
# under stacks/ - structurally unreachable from a teardown.
#
# A reaped stack no longer leaves a `stacks/<name>-logs-<stamp>/` archive behind (user decision,
# 2026-10-01: 232 of them had accumulated, 17 GB, 87% of it `DBErrors.log` rotations). See cmd_rm.
#
# A subagent workflow (stand up, verify, tear down) is in docs/dev-stacks.md;
# the short version is:
#
#   ./stack.sh new slice-x --bots 2
#   ./dev-loop.sh --stack slice-x          # build the slice's tree, deploy, restart
#   ./stack.sh console slice-x             # drive it (printf 'bots list\n' | ...)
#   ./stack.sh logs slice-x                # watch behaviour
#   ./stack.sh hold slice-x "item N: one line"   # hand back: stop + await the orchestrator's review
#   ./stack.sh down slice-x                # stop containers without destroying the stack
#   ./stack.sh rm slice-x                  # the orchestrator's reap, after review
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STACKS="$ROOT/stacks"
# Live slice stacks live under stacks/active/; the templates stay
# directly under stacks/ (`$STACKS`), so nothing that cleans up a stack can reach them. See the header.
ACTIVE="$STACKS/active"
TREE="$ROOT/trinitycore"
# The last promoted revision of `bots`: a ref in the TrinityCore repo that the merge queue (tools/queue/drain)
# and `framework/work promote` write once the live worldserver runs the revision. `bots` itself moves earlier
# (the queue replays a batch onto it before the promote and rolls it back when the live watch fails), so a
# decision that must not see an unpromoted commit reads this ref. Also named in tools/queue/drain
# (PROMOTED_REF) and framework/work (PROMOTED_REF): keep the three equal.
PROMOTED_REF="refs/promoted/bots"
DB_TEMPLATE="${DB_TEMPLATE:-$STACKS/db-template}"
DB_NAME="${DB_NAME:-wowmidnight-db}"          # source of the template + the DB oracle
SRC_WORLD_CONTAINER="${SRC_WORLD_CONTAINER:-wowmidnight-worldserver}"

# --- runtime trees behind symlinks (roadmap item 318) -----------------------------------------
# Where they live and how a *replacer* reaches one is runtime-trees.sh's business (one definition,
# three callers). This file has to honour the other consequence, annotated where it applies: a copy
# whose SOURCE is one of the names must dereference it (`-RH`, not `-a`, or the *link* is copied -
# which would have made `stacks/db-template/mysql` an alias of the live datadir).
# shellcheck source=tools/stack/runtime-trees.sh
source "$ROOT/tools/stack/runtime-trees.sh"
RUNTIME_ROOT="$(runtime_root "$ROOT")"

# --- headless game client (roadmap item 58, the "client slice") -------------------------------
# A slice with --with-client gets its own reflinked copy of the game tree *and* of the Steam Wine
# prefix the stack's client runs from. Both are owned by the host user (unlike the mysql datadir,
# which is container-owned), so they clone without the root helper.
CLIENT_TEMPLATE="${CLIENT_TEMPLATE:-$STACKS/client-template}"
CLIENT_SRC="${CLIENT_SRC:-$ROOT/client}"                       # the tree ./update-client.sh maintains
CLIENT_PREFIX_SRC="${CLIENT_PREFIX_SRC:-$HOME/.local/share/Steam/steamapps/compatdata/3631701727}"
PROTON_TOOL="${PROTON_TOOL:-/usr/share/steam/compatibilitytools.d/proton-cachyos-slr}"
CLIENT_IMAGE="${CLIENT_IMAGE:-trinitycore/wowclient:local}"
CLIENT_ACCOUNT_NAME="${CLIENT_ACCOUNT_NAME:-test@test}"        # the auto-login written to login.txt
CLIENT_ACCOUNT_PASS="${CLIENT_ACCOUNT_PASS:-test}"
CLIENT_RESOLUTION="${CLIENT_RESOLUTION:-1280x720}"
CLIENT_MAXFPS="${CLIENT_MAXFPS:-30}"                           # the client's maxFPS and maxFPSBk (Config.wtf); 60 for a 60 fps recording
CLIENT_ADDONS_SRC="${CLIENT_ADDONS_SRC:-$ROOT/tools/client-testing/addons}"

# log/info/die (and dbq, the shared MySQL call) are ONE definition, shared with client.sh and
# dev-loop.sh: tools/stack/lib.sh.
STACK_LIB="$ROOT/tools/stack/lib.sh"
[ -f "$STACK_LIB" ] || { printf 'error: missing %s (the shared shell vocabulary)\n' "$STACK_LIB" >&2; exit 1; }
# shellcheck source=tools/stack/lib.sh
source "$STACK_LIB"

# The readiness gate ("wait until a container's startup marker appears") is ONE implementation,
# shared with dev-loop.sh and framework/work.sh: tools/stack/readiness.sh. It carries the two
# load-bearing rules - `grep -c` and not `grep -q` (or the SIGPIPE + pipefail turns a found boot
# line into exit 141), and `--since` the container's own start (or the previous boot's line
# satisfies this one) - so the three copies cannot drift. Its own selftest is
# tools/stack/tests/selftest.sh.
# shellcheck source=tools/stack/readiness.sh
source "$ROOT/tools/stack/readiness.sh"

# Every service runs as the host user (`user: ${HOST_UID}:${HOST_GID}` in docker-compose.yml, roadmap
# item 538), so a MySQL datadir is this user's own tree: it is copied, measured and removed with plain
# commands. Until 2026-10-15 the datadir was uid 999 (mode 700 subdirectories) and each of these went
# through a root helper container. `reflink_copy` (tools/stack/lib.sh) is the
# `-RH --preserve=all` + `--reflink=always` copy: a btrfs ioctl, so the clone shares the extents.
copy_reflink() { reflink_copy "$ROOT/$1" "$ROOT/$2"; }
# The snapshot's binary logs are dead weight: the live datadir carries ~3 GB of them
# (`binlog_expire_logs_seconds` defaults to 30 days, so they never age out during development) and
# they were 2.9 GB of the template's 7.0 GB. Nothing reads a binlog (no replica, no point-in-time
# recovery), and a slice's db runs with `--skip-log-bin` (stacks/compose.slice.yml), so a clone
# never misses them - but even a mysqld started with log_bin on simply creates a fresh
# `binlog.000001` next to a pruned datadir (verified 2026-10-01 on a reflink clone of a pruned
# template: both arms came up in ~1.9 s, the log_bin arm creating binlog.000001). Removing them
# here, in the same window as the copy, keeps the template honest (7.0 GB -> 4.1 GB measured) and
# stops every slice's clone from carrying the extents and the 26 extra inodes.
prune_template_binlogs() {
    rm -f "$DB_TEMPLATE"/mysql/binlog.*
}

# report_template_age <base-rev> - what the snapshot this slice clones carries, and whether it
# predates the revision being sliced. The template is a *data* snapshot: a slice's boot applies the
# branch's schema migrations (they travel in `sql/`, and since 2026-10-01 the slice mounts its own
# tree's), but never the rows - so a template captured before this slice's base is a slice that starts
# from a stale roster (`characters`), stale applied-update rows, stale compiled guides
# (ROADMAP item 238). It says the date and revision and how to refresh; it never blocks, because an
# older snapshot is still a valid slice - it just cannot answer a question about the live world.
# (`new` warns.)
report_template_age() {
    local base="$1" tmpl_rev tmpl_captured base_full tmpl_full
    tmpl_rev="$(sed -n 's/^revision=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null || true)"
    tmpl_captured="$(sed -n 's/^captured=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null || true)"
    info "db template: captured ${tmpl_captured:-unknown} at ${tmpl_rev:-unknown}"
    [ -n "$tmpl_rev" ] || return 0
    tmpl_full="$(git -C "$TREE" rev-parse --verify --quiet "${tmpl_rev}^{commit}" 2>/dev/null || true)"
    base_full="$(git -C "$TREE" rev-parse --verify --quiet "${base}^{commit}" 2>/dev/null || true)"
    if [ -n "$tmpl_full" ] && [ -n "$base_full" ] && [ "$tmpl_full" != "$base_full" ]; then
        info "warning:   the template predates this slice - it was captured at $tmpl_rev, while $base is"
        info "warning:   $base_full. The clone's characters roster, applied-update rows and compiled"
        info "warning:   guides come from the capture, not from $base (only the *schema* travels with"
        info "warning:   the branch's sql/), so a conclusion that depends on the live world needs a"
        info "warning:   refresh: ./stack.sh template --roll-forward (live keeps running; the roster needs a full ./stack.sh template)"
    fi
}
# clone_db_template <name> [subdir] - a slice's MySQL datadir: a reflink of the DB template under
# stacks/active/<name>/<subdir> (default mysql).
clone_db_template() {
    local name="$1" sub="${2:-mysql}" used_before used_after clone_kib
    log "Reflink-cloning the DB template"
    used_before="$(df --output=used -B1 "$ROOT" | tail -1)"
    { flock -s 9; reflink_copy "$DB_TEMPLATE/mysql" "$(stack_dir "$name")/$sub"; } 9>"$DB_TEMPLATE/.lock"
    used_after="$(df --output=used -B1 "$ROOT" | tail -1)"
    # The clone's CoW share is the filesystem delta / (a second helper container measuring the
    # datadir with `du`) used to say it as a percentage - a whole extra `docker run` per `new` for
    # one info line. The delta alone carries the information, and the line is measured, not guessed.
    clone_kib="$(python3 "$ROOT/tools/stack/parse.py" kib-delta --before "$used_before" --after "$used_after")"
    info "mysql: $(stack_dir "$name")/mysql (filesystem gained $(( clone_kib / 1024 )) MiB; the rest is shared with the template)"
}
datadir_size() { # datadir_size <stack> - reported from inside the stack's db container
    docker exec "wow-$1-db" du -sh /var/lib/mysql 2>/dev/null | cut -f1 || echo '?'
}

# --- client-slice helpers (roadmap item 58) --------------------------------------------------
# The game tree and the Wine prefix are host-user owned, so they reflink without a helper container.
copy_reflink_user() { # copy_reflink_user <src> <dst>
    rm -rf "$2"
    # The same `-RH --preserve=all` + `--reflink=always`-then-`auto` copy as the helpers in lib.sh
    # (the client tree's source is one of the relocated names, so the top-level link is dereferenced).
    reflink_copy "$1" "$2"
}

require_client_image() {
    image_exists "$CLIENT_IMAGE" && return 0
    log "Building the headless client image ($CLIENT_IMAGE)"
    docker build -f "$ROOT/docker/Dockerfile.wowclient" -t "$CLIENT_IMAGE" "$ROOT/docker" \
        || die "client image build failed (docker/Dockerfile.wowclient)"
}

client_template_ready() { [ -d "$CLIENT_TEMPLATE/client/_retail_" ] && [ -d "$CLIENT_TEMPLATE/prefix/pfx" ]; }

# client_template_update_prefix - bring the template's Wine prefix up to the Wine tool that is installed.
# Wine updates a prefix on its first start when the prefix's .update-timestamp is not wine.inf's mtime, and that
# update writes Windows build 22000, which the client launcher refuses (client.sh stamp_win_build). A slice cloned
# from an old prefix pays the update, the refusal and a second launcher start at its first launch, so the template
# is updated and stamped once, in a copy that replaces it when it is whole.
client_template_prefix_current() {
    [ "$(tr -dc 0-9 < "$CLIENT_TEMPLATE/prefix/pfx/.update-timestamp" 2>/dev/null)" = "$(stat -Lc %Y "$PROTON_TOOL/files/share/wine/wine.inf" 2>/dev/null)" ]
}
client_template_update_prefix() {
    client_template_prefix_current && return 0
    local new="$CLIENT_TEMPLATE/prefix.new" wine="$PROTON_TOOL/files/bin"
    (
        flock -w 120 9 || die "another run holds the client template's prefix ($CLIENT_TEMPLATE/.prefix.lock)"
        if client_template_prefix_current; then exit 0; fi
        log "Updating the client template's Wine prefix to the installed Wine tool"
        copy_reflink_user "$CLIENT_TEMPLATE/prefix" "$new"
        if docker run --rm -i --network none --user "$(id -u):$(id -g)" --entrypoint bash \
                -e HOME=/tmp -e WINEPREFIX=/prefix/pfx -e WINEDEBUG=-all -e DISPLAY= -e WINEDLLOVERRIDES="winex11.drv=d" \
                -v "$new:/prefix" -v "$PROTON_TOOL:$PROTON_TOOL:ro" "$CLIENT_IMAGE" \
                -c "timeout 90 '$wine/wine' cmd /c exit; timeout 30 '$wine/wineserver' -w" >/dev/null 2>&1 \
            && stamp_win_build "$new/pfx/system.reg"; then
            rm -rf "$CLIENT_TEMPLATE/prefix.old"
            mv "$CLIENT_TEMPLATE/prefix" "$CLIENT_TEMPLATE/prefix.old"
            mv "$new" "$CLIENT_TEMPLATE/prefix"
            rm -rf "$CLIENT_TEMPLATE/prefix.old"
        else
            rm -rf "$new"
            info "warning: the template's prefix was not updated - the slice's first launch updates its own copy"
        fi
    ) 9>"$CLIENT_TEMPLATE/.prefix.lock"
}

snapshot_client_template() {
    [ -d "$CLIENT_SRC/_retail_" ] || die "no game client at $CLIENT_SRC (run ./update-client.sh)"
    [ -d "$CLIENT_PREFIX_SRC/pfx" ] || die "no Wine prefix at $CLIENT_PREFIX_SRC (set CLIENT_PREFIX_SRC)"
    [ -x "$PROTON_TOOL/files/bin/wine" ] || die "no Wine tool at $PROTON_TOOL (set PROTON_TOOL)"
    log "Reflink-cloning the game client + Wine prefix -> $CLIENT_TEMPLATE"
    mkdir -p "$CLIENT_TEMPLATE"
    local before after
    before="$(df --output=used -B1 "$ROOT" | tail -1)"
    copy_reflink_user "$CLIENT_SRC" "$CLIENT_TEMPLATE/client"
    copy_reflink_user "$CLIENT_PREFIX_SRC" "$CLIENT_TEMPLATE/prefix"
    after="$(df --output=used -B1 "$ROOT" | tail -1)"
    {
        printf 'captured=%s\n'    "$(date -Iseconds)"
        printf 'client_src=%s\n'  "$CLIENT_SRC"
        printf 'prefix_src=%s\n'  "$CLIENT_PREFIX_SRC"
        printf 'proton_tool=%s\n' "$PROTON_TOOL"
        printf 'build=%s\n'       "$(client_build "$CLIENT_TEMPLATE/client")"
        printf 'client=%s\n'      "$(du -sh "$CLIENT_TEMPLATE/client" | cut -f1)"
        printf 'prefix=%s\n'      "$(du -sh "$CLIENT_TEMPLATE/prefix" | cut -f1)"
        printf 'fs_used_delta_kib=%s\n' "$(python3 "$ROOT/tools/stack/parse.py" kib-delta --before "$before" --after "$after")"
    } > "$CLIENT_TEMPLATE/REVISION"
    info "client $(du -sh "$CLIENT_TEMPLATE/client" | cut -f1), prefix $(du -sh "$CLIENT_TEMPLATE/prefix" | cut -f1), filesystem gained $(python3 "$ROOT/tools/stack/parse.py" kib-delta --before "$before" --after "$after") KiB (extents shared)"
}

# template --client-only (item 534): refresh stacks/client-template/client from ./client by reflink and
# nothing else - no DB re-clone, no live quiesce, the Wine prefix untouched. Idempotent: when the template's
# build equals ./client's (the build is read from .build.info; REVISION records it as build=) only the AddOns
# tree is compared, refreshed when it differs (REVISION gets a note=) and otherwise skipped.
refresh_client_template_only() {
    local force="${1:-0}" src_build tmpl_build before after
    [ -d "$CLIENT_SRC/_retail_" ] || die "no game client at $CLIENT_SRC (run ./update-client.sh)"
    client_template_ready || die "no client template yet (run ./stack.sh template --with-client once)"
    src_build="$(client_build "$CLIENT_SRC")"
    tmpl_build="$(client_build "$CLIENT_TEMPLATE/client")"
    if [ "$force" = 0 ] && [ "$src_build" = "$tmpl_build" ]; then
        # Same build: an addon added or updated in ./client still has to reach the template (slice clients
        # are cloned from it), so only the AddOns tree is compared and, when it differs, refreshed.
        local asrc="$CLIENT_SRC/_retail_/Interface/AddOns" tdir adst
        tdir="$(readlink -f "$CLIENT_TEMPLATE/client")"      # the directory the template's client link resolves to
        adst="$tdir/_retail_/Interface/AddOns"
        if addon_trees_match "$asrc" "$adst"; then
            echo "skip: client-template already at build $src_build, addons match"
            return 0
        fi
        log "Reflink-refreshing the client template's AddOns only (build $src_build, $(addon_changed_count "$asrc" "$adst") paths differ)"
        if [ -d "$asrc" ]; then reflink_dir "$asrc" "$adst"; else rm -rf -- "$adst"; fi
        local rev="$CLIENT_TEMPLATE/REVISION"
        touch "$rev"
        sed -i -E '/^(captured|client_src|note)=/d' "$rev"
        {
            printf 'captured=%s\n'   "$(date -Iseconds)"
            printf 'client_src=%s\n' "$CLIENT_SRC"
            printf 'note=addon-only refresh at build %s\n' "$src_build"
        } >> "$rev"
        echo "ok: client-template AddOns refreshed from ./client (build $src_build)"
        return 0
    fi
    log "Reflink-refreshing the client template (build $tmpl_build -> $src_build)"
    before="$(df --output=used -B1 "$ROOT" | tail -1)"
    # Versioned (tools/versions/versions): client links to client-<build>; the new build is copied into
    # its own client-<build> and the link flipped, so the previous one stays as the rollback copy.
    local vlink; vlink="$(version_link "$CLIENT_TEMPLATE/client")"
    if [ -n "$vlink" ]; then
        reflink_dir "$CLIENT_SRC" "$(dirname "$vlink")/client-$src_build"
        flip_link "$vlink" "client-$src_build"
    else
        reflink_dir "$CLIENT_SRC" "$CLIENT_TEMPLATE/client"
    fi
    after="$(df --output=used -B1 "$ROOT" | tail -1)"
    local rev="$CLIENT_TEMPLATE/REVISION" delta
    delta="$(python3 "$ROOT/tools/stack/parse.py" kib-delta --before "$before" --after "$after")"
    touch "$rev"
    sed -i -E '/^(captured|client_src|build|client|fs_used_delta_kib|note)=/d' "$rev"
    {
        printf 'captured=%s\n'   "$(date -Iseconds)"
        printf 'client_src=%s\n' "$CLIENT_SRC"
        printf 'build=%s\n'      "$src_build"
        printf 'client=%s\n'     "$(du -sh "$CLIENT_TEMPLATE/client" | cut -f1)"
        printf 'fs_used_delta_kib=%s\n' "$delta"
        printf 'note=client-only refresh from build %s\n' "$tmpl_build"
    } >> "$rev"
    echo "ok: client-template refreshed to build $src_build (filesystem gained $delta KiB, extents shared)"
}

# Point a slice's client at its own stack. The client, bnetserver and worldserver share one network
# namespace (stacks/compose.slice.yml), so 127.0.0.1 is *this stack* everywhere - which is also the
# only form the client's TLS handshake to the battle.net port survives (an IP literal completes, a
# hostname sends SNI and the handshake is dropped).
slice_client_addressing() { # slice_client_addressing <name>
    local name="$1" port=8185
    wtf_set "$(stack_dir "$name")/client/_retail_/WTF/Config.wtf" portal 127.0.0.1
    sed -i -E "s|^LoginREST\.ExternalAddress=.*|LoginREST.ExternalAddress=127.0.0.1|;s|^LoginREST\.LocalAddress=.*|LoginREST.LocalAddress=127.0.0.1|;s|^RealmsStateUpdateDelay *=.*|RealmsStateUpdateDelay = 1|" \
        "$(stack_dir "$name")/configs/bnetserver.conf"
    sed -i -E "s/^WorldServerPort *=.*/WorldServerPort = $port/" "$(stack_dir "$name")/configs/worldserver.conf"
    info "client target: portal=127.0.0.1 (bnet 1119 + LoginREST 8181), world=127.0.0.1:$port"
}

slice_realmlist() { # slice_realmlist <name> - the realm the bnetserver advertises to the client
    # 127.0.0.1, not the worldserver's container name: the client is in the same namespace, and the
    # address the *client* is handed should read exactly like the live stack's.
    # The UPDATE is read back: `2>/dev/null` used to hide a failure, and the row *is* the whole point -
    # a clone that keeps the template's live address (192.168.1.120) sends this slice's client to the
    # LIVE realm (measured 2026-10-07 on arch-p3, when `new` died before this ran).
    local name="$1" row
    row="$(dbq "wow-$name-db" -N -B auth -e \
        "UPDATE realmlist SET address='127.0.0.1', port=8185 WHERE id=1;
         SELECT CONCAT(address, ':', port) FROM realmlist WHERE id=1;" 2>/dev/null)" || true
    [ "$row" = "127.0.0.1:8185" ] \
        || die "stack '$name': the auth realmlist is '${row:-unreadable}' after the repoint, expected 127.0.0.1:8185 - this slice's client would join whatever realm that names"
}

slice_client_setup() { # slice_client_setup <name> - the client half of a slice's first start
    # The realm the bnetserver hands the client is read from the slice's own auth DB, and the
    # snapshot inherits the live stack's address - so it must be repointed at this stack's
    # worldserver before any client logs in, and the bnetserver restarted to re-read it.
    # `new` runs this when it starts the stack; `up` runs it for a client stack whose .env has no
    # CLIENT_ACCOUNT_ID yet (one created with --no-start), so the line doubles as the done marker.
    local name="$1" acct_id env; env="$(env_file "$name")"
    slice_realmlist "$name"
    compose "$name" restart bnetserver >/dev/null 2>&1 || true
    # The game account the client logs in with (from login.txt): client.sh needs it to answer
    # "is the client in the world" from characters.online, without knowing a character name.
    acct_id="$(dbq "wow-$name-db" -N -B auth -e \
        "SELECT a.id FROM account a JOIN battlenet_accounts b ON a.battlenet_account=b.id
         WHERE LOWER(b.email)=LOWER('${CLIENT_ACCOUNT_NAME}') ORDER BY a.id LIMIT 1;" 2>/dev/null | tr -dc 0-9)"
    sed -i '/^CLIENT_ACCOUNT_ID=/d' "$env"
    printf 'CLIENT_ACCOUNT_ID=%s\n' "${acct_id:-0}" >> "$env"
    if [ -z "$acct_id" ]; then
        info "warning: no game account for ${CLIENT_ACCOUNT_NAME} in this slice's auth DB -"
        info "         ./client.sh $name enter-world will fall back to the socket check"
    fi
    info "client account: ${CLIENT_ACCOUNT_NAME} (game account id ${acct_id:-unknown})"
}

# slice_client_pending <name> - a client stack whose client setup has not run yet.
slice_client_pending() {
    local env; env="$(env_file "$1")"
    case "$(sed -n 's/^COMPOSE_PROFILES=//p' "$env" 2>/dev/null | tail -1)" in
        *client*) ! grep -q '^CLIENT_ACCOUNT_ID=' "$env" ;;
        *) return 1 ;;
    esac
}

install_client_addons() { # install_client_addons <name> - the agent-facing test addons
    local name="$1" dst; dst="$(stack_dir "$name")/client/_retail_/Interface/AddOns"
    [ -d "$CLIENT_ADDONS_SRC" ] || return 0
    [ -d "$dst" ] || return 0
    cp -a "$CLIENT_ADDONS_SRC/." "$dst/" && info "test addons installed in $dst"
    # The secure carrier behind launch --character/--enter; only those launches load it.
    "$ROOT/tools/client-testing/secure/wth-carrier" build "$(dirname "$(dirname "$dst")")" >/dev/null \
        || info "warning: no secure carrier for this client build - launch --character/--enter need ./client.sh $name addon install --secure"
}

usage() { usage_from 3 "${BASH_SOURCE[0]}"; }

# A slice's .env is written once by `new` and then owned by the tools, so a slice created before the
# sway config was renamed still points CLIENT_SWAY_CONFIG at the
# deleted `etc/sway/config.headless` - compose would then die on a bind source that does not exist and
# take the whole stack down with it (a plain `stack.sh up`, or dev-loop.sh --stack's recreate).  The
# value is one host-relative path, so repair it in place: quiet, idempotent, and it touches nothing
# while the path it names still exists.
normalize_client_env() { # normalize_client_env <name>
    local f; f="$(env_file "$1")"
    [ -f "$f" ] || return 0
    local cfg; cfg="$(sed -n 's/^CLIENT_SWAY_CONFIG=//p' "$f" | tail -1)"
    [ -n "$cfg" ] || return 0
    [ -e "$ROOT/${cfg#./}" ] && return 0
    if ! sed 's|^CLIENT_SWAY_CONFIG=.*$|CLIENT_SWAY_CONFIG=./etc/sway/config|' "$f" > "$f.tmp"; then
        rm -f "$f.tmp"
        die "could not rewrite CLIENT_SWAY_CONFIG in $f (the '$cfg' it names is gone)"
    fi
    mv "$f.tmp" "$f"
    info "client env: CLIENT_SWAY_CONFIG '$cfg' is gone -> ./etc/sway/config"
}

compose() { # compose <name> <compose args...> - the stack tool's slice compose, with the .env repair
    normalize_client_env "$1"
    if [ "${2:-}" = up ]; then
        ensure_slice_server "$1"
        # The compile service watches this slice's tree from here on (docs/build-tooling.md). A slice runs without it.
        "${COMPILER:-$ROOT/tools/build/compiler}" up || info "warning: the compile service did not start; ./dev-loop.sh --stack $1 tries again"
    fi
    compose_slice "$@"
}
exists() { [ -f "$(env_file "$1")" ]; }
require_stack() { exists "$1" || die "no stack '$1' (./stack.sh list)"; }

# A stack name is one path component; a leading '-' is allowed (the `--` form addresses it, see the
# dispatch), but nothing that could escape stacks/ is. `new` refuses to create a '-' name outright.
valid_stack_name() {
    case "${1:-}" in
        ""|.|..) return 1 ;;
        */*) return 1 ;;
    esac
    return 0
}

# Stack *skeletons* with no .env: the layout `new` makes (configs/, mysql/, and later logs/) but no
# stack the tool can address. `list` skipped these and `rm --all` only walked the ones with a .env,
# so one could sit there with its containers running and be invisible to every command - which is
# how `stack.sh new --help` (a usage probe read as a slice name) left a crashed-looping worldserver
# up for eight hours on 2026-09-30. The sweep walks stacks/active/ only; the pattern below is
# belt-and-braces, so a legacy archive or a template that somehow lands inside the active area is still
# never reaped by a sweep that thinks it is a stack (no archive is created any more - see cmd_rm).
orphan_stack_dirs() {
    local d n
    shopt -s nullglob
    for d in "$ACTIVE"/*/; do
        n="$(basename "$d")"
        case "$n" in db-template|client-template|*-logs-[0-9]*) continue ;; esac
        [ -f "$d/.env" ] && continue
        { [ -d "$d/configs" ] || [ -d "$d/mysql" ]; } || continue
        printf '%s\n' "$n"
    done
    shopt -u nullglob
}

wait_healthy() { # wait_healthy <name> [timeout]
    # The poll policy is readiness.sh's, not a second one: this gate holds the whole `new`/`up`
    # critical path (the worldserver's `depends_on: service_healthy` is satisfied by the same
    # probe), and at a flat 2 s it charged up to two seconds of latency for a mysqld that is
    # accepting TCP in ~1.5 s (measured 2026-10-01 on a reflink clone of the DB template).
    local name="$1" t="${2:-180}" started elapsed; started=$(date +%s)
    printf '  waiting for wow-%s-db to be healthy' "$name"
    until [ "$(docker inspect -f '{{.State.Health.Status}}' "wow-$name-db" 2>/dev/null)" = "healthy" ]; do
        elapsed=$(( $(date +%s) - started ))
        if [ "$elapsed" -gt "$t" ]; then echo; die "wow-$name-db not healthy after ${t}s"; fi
        printf '.'; sleep "$(readiness_poll_interval "$elapsed")"
    done
    echo " ok"
}

world_port() { # world_port <container> - the port its own config listens on; empty/0 when it binds none
    # A slice stack deliberately runs `WorldServerPort = 0` (cmd_slice) so concurrent slices cannot
    # clash, so the port probe in wait_world_ready simply does not apply there.
    docker exec "$1" cat /configs/worldserver.conf 2>/dev/null | python3 "$ROOT/tools/stack/parse.py" world-port
}

wait_world_ready() { # wait_world_ready <name> [timeout]
    # Readiness = the boot line, or a connect to the world port for a stack that binds one.
    # The 240 s timeout is generous on purpose (measured boots are 9-29 s of world init) and a
    # timeout is a WARNING rather than a fatal error, because the expensive mistake here is a slice
    # abandoning a working stack. Slice `RubyLifePoolsPrep` (2026-09-27) supplied the reason: one
    # `up` waited the full 240 s and gave up while `docker ps` showed the container `Up 8 seconds`,
    # i.e. it had (re)started right as the gate expired.
    # The timeout report prints the container's start time and RestartCount: that is the datum a
    # teardown destroys and the only easy way to tell a restart from a slow boot.
    # (Do not read the `DBErrors.log.<utc>` rotations as boot stamps: that appender rotates at
    # 10 MB - `Appender.DBErrors=2,2,0,/logs/DBErrors.log,w,10485760` at `configs/worldserver.conf`
    # - so the last line of a window is a byte-budget boundary rather than a stop point.
    # Measured 2026-10-01 over the 603 live rotations: 4 distinct sizes and only 5 distinct
    # contents, so the windows are *near*-identical rather than byte-identical, and nothing prunes
    # them - the live `logs/worldserver/` directory is 6.0 GB of them, ~500 MB/day.)
    local name="$1" t="${2:-240}" started port c
    c="wow-$name-worldserver"
    started=$(date +%s)
    # `|| true`: world_port fails when the container does not exist, and a failing command
    # substitution in an assignment is fatal under `set -e` - which would abort `up` before the
    # NO SUCH CONTAINER warning below could explain what happened.
    port=$(world_port "$c" || true)
    printf '  waiting for %s to initialize' "$c"
    if wait_for_marker "$c" 'World initialized' "$t" "${port:-0}"; then
        echo " ok ($WAIT_MARKER_REASON, $(( $(date +%s) - started ))s)"
        return 0
    fi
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
}

# ---------------------------------------------------------------------------
# template: a btrfs reflink snapshot of the live DB datadir
# ---------------------------------------------------------------------------
# template_roll_forward - the SQL updates of the last promoted revision and live's compiled guides, applied to a copy
# of the template that replaces it when both succeeded. Each slice cloned from a template that is behind applies the
# same updates at its first boot. Its own database container and the live image's updater do the work: the live
# stack is only read (the guides).
TEMPLATE_ROLL=template          # ensure_slice_guides addresses the database as wow-<name>-db
template_roll_forward() {
    [ -d "$DB_TEMPLATE/mysql" ] || die "no DB template; run ./stack.sh template first"
    local rev next="$DB_TEMPLATE/next" db="wow-$TEMPLATE_ROLL-db" rc=0
    rev="$(git -C "$TREE" rev-parse --verify --quiet "$PROMOTED_REF^{commit}")" || die "no $PROMOTED_REF: nothing to roll the template forward to"
    exec 8>"$DB_TEMPLATE/.roll.lock"
    flock -n 8 || { info "another roll-forward is running"; return 0; }
    if [ "$(sed -n 's/^rolled_revision=//p' "$DB_TEMPLATE/REVISION")" = "$rev" ]; then
        info "the DB template is already at ${rev:0:12}"
        return 0
    fi
    log "Rolling the DB template forward to ${rev:0:12}"
    template_roll_cleanup() { docker rm -f "$db" >/dev/null 2>&1 || true; rm -rf "$next"; }
    trap template_roll_cleanup EXIT
    template_roll_cleanup
    mkdir -p "$next/logs"
    git -C "$TREE" archive "$rev" sql | tar -x -C "$next"
    { flock -s 9; reflink_copy "$DB_TEMPLATE/mysql" "$next/mysql"; } 9>"$DB_TEMPLATE/.lock"
    docker run -d --name "$db" --network none --add-host db:127.0.0.1 --user "$(id -u):$(id -g)" \
        -v "$next/mysql:/var/lib/mysql" mysql:8.4 \
        --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci --max_allowed_packet=64M \
        --innodb-buffer-pool-size=1G --innodb-flush-log-at-trx-commit=2 --skip-log-bin --performance-schema=OFF >/dev/null
    wait_for_mysql "$db" 60 || die "the template's database did not start - the template is unchanged"
    docker run --rm --network "container:$db" --user "$(id -u):$(id -g)" --entrypoint worldserver -w /home/circleci \
        -v "$ROOT/configs:/configs:ro" -v "$next/sql:/home/circleci/project/sql:ro" -v "$next/logs:/logs" \
        trinitycore/trinitycore:local -c /configs/worldserver.conf --config-dir /configs/bots.d --update-databases-only \
        > "$next/logs/update.log" 2>&1 || rc=$?
    if [ "$rc" != 0 ]; then tail -20 "$next/logs/update.log" >&2; die "the updater exited $rc - the template is unchanged"; fi
    info "SQL updates applied: $(grep -cE 'pplying update' "$next/logs/update.log" || true)"
    ensure_slice_guides "$TEMPLATE_ROLL" || die "the guide import failed - the template is unchanged"
    docker stop -t 120 "$db" >/dev/null       # a clean shutdown: the redo log of the copy is empty
    rm -f "$next"/mysql/binlog.*
    (
        flock 9
        mv "$DB_TEMPLATE/mysql" "$next/mysql.old"
        mv "$next/mysql" "$DB_TEMPLATE/mysql"
        sed -i -E "/^(revision|rolled|rolled_revision)=/d" "$DB_TEMPLATE/REVISION"
        printf 'revision=%s\nrolled=%s\nrolled_revision=%s\n' "${rev:0:12}" "$(date -Iseconds)" "$rev" >> "$DB_TEMPLATE/REVISION"
    ) 9>"$DB_TEMPLATE/.lock"
    template_roll_cleanup
    trap - EXIT
    info "the DB template is at ${rev:0:12}"
}

wait_for_mysql() { # wait_for_mysql <container> <seconds> - TCP answers, so the entrypoint's own start is over
    local i
    for i in $(seq 1 $(($2 * 4))); do
        docker exec "$1" mysqladmin ping -h 127.0.0.1 -ptrinitycore >/dev/null 2>&1 && return 0
        sleep 0.25
    done
    return 1
}

cmd_template() {
    local with_db_stop=0 with_client=0 client_only=0 force=0
    if [ "${1:-}" = --roll-forward ]; then
        [ $# = 1 ] || die "--roll-forward takes no other option"
        template_roll_forward
        return 0
    fi
    while [ $# -gt 0 ]; do
        case "$1" in
            --with-db-stop) with_db_stop=1 ;;
            --with-client)  with_client=1 ;;
            --client-only)  client_only=1 ;;
            --force)        force=1 ;;
            *) die "unknown option for template: $1" ;;
        esac; shift
    done
    # --client-only: only the client template (no DB clone, no live quiesce); --force re-copies it.
    if [ "$client_only" = 1 ]; then
        [ "$with_client$with_db_stop" = 00 ] || die "--client-only cannot be combined with --with-client/--with-db-stop"
        refresh_client_template_only "$force"
        return 0
    fi

    [ -d "$ROOT/mysql" ] || die "$ROOT/mysql does not exist (run the live stack once)"
    [ "$(stat -f -c %T "$ROOT")" = "btrfs" ] || \
        printf 'warning: %s is not btrfs; reflink cloning will copy every byte\n' "$ROOT" >&2

    # A roll-forward that ends after this capture would replace it with an older state.
    mkdir -p "$DB_TEMPLATE"
    exec 8>"$DB_TEMPLATE/.roll.lock"
    flock -w 300 8 || die "a roll-forward of the DB template is still running ($DB_TEMPLATE/.roll.lock)"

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
        "$ROOT/tools/hooks/statusline-refresh.sh" --ack >/dev/null 2>&1 || true # live back up, and this start acknowledged: no !restart (items 539, 491)
    }
    trap cleanup_source EXIT

    # Name exactly what is stopped: the db is left running unless `--with-db-stop` was asked for (a
    # btrfs reflink needs no redo replay, so stopping it is only for an fsync-free-by-construction
    # capture), and the message used to claim both regardless of the flag.
    local quiesce="$SRC_WORLD_CONTAINER"
    [ "$with_db_stop" = 1 ] && quiesce="$quiesce, $DB_NAME"
    log "Quiescing the source stack ($quiesce)"
    docker stop "$SRC_WORLD_CONTAINER" >/dev/null 2>&1 || true
    [ "$with_db_stop" = 1 ] && docker stop "$DB_NAME" >/dev/null
    "$ROOT/tools/hooks/statusline-refresh.sh" >/dev/null 2>&1 || true # live:down on the status line now, not a minute later (item 539)

    log "Reflink-cloning mysql -> stacks/db-template/mysql"
    local used_before used_after
    used_before="$(df --output=used -B1 "$ROOT" | tail -1)"
    { flock 9; rm -rf "$DB_TEMPLATE/mysql"; copy_reflink mysql stacks/db-template/mysql; } 9>"$DB_TEMPLATE/.lock" \
        || die "reflink clone failed (is $ROOT on btrfs? see docs/dev-stacks.md)"
    prune_template_binlogs
    used_after="$(df --output=used -B1 "$ROOT" | tail -1)"

    local datadir; datadir="$(du -sh "$DB_TEMPLATE/mysql" | cut -f1)"
    local datadir_bytes; datadir_bytes="$(du -s -B1 "$DB_TEMPLATE/mysql" | cut -f1)"
    local delta delta_pct shared k v
    while IFS='=' read -r k v; do
        case "$k" in delta_kib) delta="$v" ;; delta_pct) delta_pct="$v" ;; shared) shared="$v" ;; esac
    done < <(python3 "$ROOT/tools/stack/parse.py" template-delta --before "$used_before" --after "$used_after" --datadir-bytes "$datadir_bytes")
    {
        printf 'source_stack=%s\n'      "${SRC_WORLD_CONTAINER}"
        printf 'captured=%s\n'          "$(date -Iseconds)"
        printf 'branch=%s\n'            "$(git -C "$TREE" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
        printf 'revision=%s\n'          "$(git -C "$TREE" rev-parse --short HEAD 2>/dev/null || echo unknown)"
        printf 'framework_bundle=%s\n'  "$(git -C "$ROOT/trinitycore" bundle list-heads "$ROOT/framework/bots.bundle" 2>/dev/null | awk '/refs\/heads\// { print $1; exit }')"
        printf 'datadir=%s\n'           "$datadir"
        printf 'fs_used_delta_kib=%s\n' "$delta"
        printf 'fs_used_delta_pct=%s\n' "$delta_pct"
    } > "$DB_TEMPLATE/REVISION"

    cleanup_source
    trap - EXIT

    if [ "$with_client" = 1 ]; then snapshot_client_template; fi

    log "Template ready: $DB_TEMPLATE"
    info "revision $(sed -n 's/^revision=//p' "$DB_TEMPLATE/REVISION"), datadir $datadir"
    # `cp --reflink=always` cannot silently fall back - it fails on a filesystem
    # without reflink - so the copy's success is the primary proof; the
    # filesystem delta is the reading, and it is small only when extents are
    # shared (unrelated writes on a busy filesystem inflate it slightly).
    if [ "$shared" = 1 ]; then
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
    # docker compose project names must be lowercase, and docker only says so ("invalid project name
    # \"wow-HubFinish\"") at `up`, i.e. after the worktree and the DB clone exist - a slice agent that
    # capitalised its stack name burned a cycle on that (2026-10-03).  Fail here, with the fix.
    case "$name" in *[A-Z]*) printf 'stack name must be lowercase (docker compose project names): use "%s"\n' "${name,,}" >&2; exit 1 ;; esac
    [ -n "$name" ] || die "usage: stack.sh new <name> [--bots N] [--max M] [--branch B] [--from REV] [--clone-data] [--with-bnetserver] [--with-client] [--no-wait] [--no-start] [--launch] [--hold-client OPTIONS] [--live-guides] [--reuse|--fresh] [--no-sweep] [--allow-build-mismatch] [--force] [--stage FILE | --ref ENCOUNTER[@D][:CODE#FIGHT]|run:RUN... [--suffix X]]"
    case "$name" in wowmidnight|wow-*) die "pick a slice name that is not the main stack ('$name')";; esac
    # A flag is not a name. Without this, `stack.sh new --help` (a usage probe) creates a slice
    # literally named '--help' and boots a worldserver and a db for it - one did on 2026-09-30.
    # `rm` deliberately keeps accepting such a name, because that is the only way to reap one.
    case "$name" in -*) die "a slice name cannot start with '-' ('$name') - for usage run './stack.sh help'";; esac

    local bots=2 max="" branch="slice/$name" from="" clone_data=0 with_bnet=0 with_client=0 no_wait=0 launch=0 live_guides=0 hold_client=""
    local fresh=0 do_sweep=1 no_start=0 allow_mismatch=0 force=0 stage_file="" stage_suffix="" new_t0 stage_refs=()
    new_t0="$(date +%s)"
    while [ $# -gt 0 ]; do
        case "$1" in
            --bots)      bots="${2:?}"; shift ;;
            --max)       max="${2:?}"; shift ;;
            --branch)    branch="${2:?}"; shift ;;
            --from)      from="${2:?}"; shift ;;
            --clone-data) clone_data=1 ;;
            --with-bnetserver) with_bnet=1 ;;
            --with-client)     with_client=1 ;;
            --no-wait)         no_wait=1 ;;
            --no-start)        no_start=1 ;;
            --allow-build-mismatch) allow_mismatch=1 ;;
            --launch)          launch=1 ;;
            --live-guides)     live_guides=1 ;;
            --hold-client)     hold_client="${2:?--hold-client needs the client.sh launch options}"; shift ;;
            --reuse)           fresh=0 ;;   # the default; accepted for symmetry with --fresh
            --fresh)           fresh=1 ;;
            --no-sweep)        do_sweep=0 ;;
            --force)           force=1 ;;
            --stage)           stage_file="${2:?--stage needs a file}"; shift ;;
            --ref)             stage_refs+=("${2:?--ref needs ENCOUNTER[@D][:CODE#FIGHT]|run:RUN}"); shift ;;
            --suffix)          stage_suffix="${2:?--suffix needs letters}"; shift ;;
            *) die "unknown option for new: $1" ;;
        esac; shift
    done
    if [ "${#stage_refs[@]}" -gt 0 ]; then
        [ -z "$stage_file" ] || die "--ref and --stage FILE are two sources: give one"
        stage_file="$(stage_ref_file "${stage_refs[@]}")" || exit 2
    fi
    [ -z "$stage_suffix" ] || [ -n "$stage_file" ] || die "--suffix needs --stage FILE or --ref"
    if [ -n "$stage_file" ]; then
        # Checked before anything is created: a bad file must not leave a half-built slice behind.
        stage_file="$(stage_check_file "$stage_file")" || exit 2
        stage_gate "$stage_file" || exit 2
        [ -z "$stage_suffix" ] || stage_suffix_ok "$stage_suffix" || exit 2
    fi
    # `--launch` is the second half of `--with-client`: without a client container there is nothing
    # to launch, and only the slice's own client has the .env/namespace a launch drives. Die here,
    # before the worktree and DB clone, rather than silently skip the launch after the stack is up.
    if [ "$launch" = 1 ] || [ -n "$hold_client" ]; then
        [ "$with_client" = 1 ] || die "--launch and --hold-client require --with-client - there is no client container to launch without it"
        [ "$launch" = 0 ] || [ -z "$hold_client" ] || die "--launch and --hold-client are two launches: give one"
    fi
    # `--max` defaults to `--bots`, because the number of bots a slice actually runs is
    # `min(Bot.AutoLogin.Max, enabled roster entries)` (`BotPoolMgr::TargetOnline`,
    # BotPoolMgr.cpp:606) and the cloned roster carries every live bot enabled - 23 of them - so
    # the pool target is *Max*, whatever Min says. With the old flat `max=4`, the documented
    # `--bots 2` default ran 4 bots and `--bots 1` ran 4 as well: the knob a slice agent reaches
    # for to make a slice lighter did nothing (measured 2026-10-01 on slices `binlogchk` and
    # `sqlmount`, both created with `bots=1`, both reporting `Bot pool brought 4 of 4 bot(s)
    # online`). Min keeps its own meaning (the floor
    # at which the pool *creates* bot characters), and an explicit `--max M` still overrides the cap.
    max="${max:-$bots}"
    # Without --from a slice starts from the last promoted revision, never from a `bots` tip the merge
    # queue has replayed but not yet promoted (a failed live watch resets `bots` and drops those commits).
    local from_note
    from_note="$(new_base_rev "$from")"; from="${from_note%%$'\t'*}"; from_note="${from_note#*$'\t'}"
    [ -z "$from_note" ] || info "$from_note"
    # `--with-client` has one display path: a container-local, X-free compositor on the *headless*
    # backend - agent-only, with no window and no host compositor involved.  The agent gets pixels
    # and input on the same surface (grim/wf-recorder, client-inputd/keyinject), and nothing from the
    # host's input path is involved (/dev/input, the `input` group, seatd and uinput are all gone).
    # Headless needs nothing from the host, so there is no socket to resolve here.

    # Left-overs the session-start reaper cannot catch: a slice killed (idle) or crashed inside
    # this session leaves its stack behind, and the next `new` in the session starts on a host that
    # still holds it (32% of stacks leaked, measured 2026-10-03). Sweep first; a stack whose run is alive
    # (.run) or with bots online is a live run and is kept. STACK_STALE_HOURS tunes it, --no-sweep opts out.
    if [ "$do_sweep" = 1 ]; then reap_stale_stacks "${STACK_STALE_HOURS:-3}" 0 0; fi

    exists "$name" && die "stack '$name' already exists (./stack.sh rm $name first)"
    [ -d "$DB_TEMPLATE/mysql" ] || die "no DB template; run ./stack.sh template first"
    local room_args=("$name")
    [ "$force" = 0 ] || room_args+=(--force)
    [ "$no_start" = 1 ] || require_server_room "${room_args[@]}"
    report_template_age "$from"
    # The build gate (item 534 gap 8): a core that expects client build X against a data/ extracted for
    # build Y crash-loops at "Initialize data stores" (rebase533, 2026-10-14) - after the worktree, the
    # DB clone and a boot were paid for. Compare before anything is created.
    local want_build have_build chk_ref="$from"
    git -C "$TREE" show-ref --verify --quiet "refs/heads/$branch" && chk_ref="$branch"
    want_build="$(rev_expected_build "$TREE" "$chk_ref")"
    have_build="$(stamp_get "$ROOT/data/BUILD" build)"
    if [ -z "$want_build" ] || [ -z "$have_build" ]; then
        info "build check: skipped (core at $chk_ref expects '${want_build:-?}', data/BUILD says '${have_build:-none}')"
    elif [ "$want_build" != "$have_build" ]; then
        if [ "$allow_mismatch" = 1 ]; then
            info "warning: core at $chk_ref expects client build $want_build but data/BUILD is $have_build (--allow-build-mismatch)"
        else
            die "client build mismatch: the core at '$chk_ref' expects build $want_build (newest build_info in sql/updates/auth) but data/BUILD is build $have_build - its worldserver would not load the DB2 stores. Re-extract (./extract-client-data.sh), pick a --from that matches, or pass --allow-build-mismatch"
        fi
    else
        info "build check: core at $chk_ref and data/BUILD agree on build $have_build"
    fi
    # A name is one-shot per branch, and `rm` keeps a branch whose work never reached `bots` - so a
    # second slice under the same name used to die here (26 of 117 `new` calls, 22%, measured
    # 2026-10-01), costing a second spawn plus a hand `git branch -D`. Now:
    #   * branch already contained in `bots` (ancestry or patch-id: branch_in_bots) -> it carries no
    #     work of its own; drop the stale ref (lossless) and start fresh;
    #   * branch with work not in `bots`     -> REUSE it (the default): the slice agent's earlier run
    #     left real commits, and continuing them is exactly what the name means. `--fresh` dies.
    git -C "$TREE" worktree prune
    if git -C "$TREE" show-ref --verify --quiet "refs/heads/$branch"; then
        if branch_in_bots "$branch"; then
            # While a landing holds the lock, `bots` carries this branch's commits only until a failed live
            # watch resets it: the branch is then the only copy, so it is not dropped.
            if landing_busy; then
                die "branch '$branch' matches commits in bots, but a landing is in progress ($(landing_holder_text)) - the branch's work is being landed and is not dropped. Wait for it (roadmap queue wait N), or pick another name: ./stack.sh new ${name}2 ..."
            fi
            git -C "$TREE" branch -D "$branch" >/dev/null 2>&1 \
                || die "branch '$branch' is already in bots but could not be dropped (checked out elsewhere?)"
            info "branch '$branch' was already integrated into bots - recreating it fresh"
        elif [ "$fresh" = 1 ]; then
            die "branch '$branch' already exists with work not yet in 'bots' (--fresh). Three ways out:
       reuse it (the default)        : ./stack.sh new $name
       another name                  : ./stack.sh new ${name}2 ...
       drop it and start over        : git -C $TREE branch -D $branch   (loses its commits)"
        else
            info "reusing branch '$branch' ($(git -C "$TREE" rev-list --count "bots..$branch" 2>/dev/null || echo '?') commit(s) not yet in bots)"
        fi
    fi

    local dir; dir="$(stack_dir "$name")"
    log "Creating stack '$name' under $dir"
    # Every bind-mount source exists before compose runs: the daemon would create a missing one as
    # root, which the services (running as this user, item 538) could not write.
    mkdir -p "$dir/logs/worldserver" "$dir/logs/bnetserver" "$dir/tree"
    if [ "$with_client" = 1 ]; then
        mkdir -p "$dir/client-evidence" "$dir/client-state/home" "$dir/client-state/xdg"
    fi

    # 1. the code: a worktree on its own branch, so the slice can edit and
    #    build without touching the main tree the other slices use.
    log "git worktree + branch $branch (from $from)"
    if git -C "$TREE" show-ref --verify --quiet "refs/heads/$branch"; then
        git -C "$TREE" worktree add "$dir/tree" "$branch" >/dev/null
    else
        git -C "$TREE" worktree add "$dir/tree" -b "$branch" "$from" >/dev/null
    fi
    info "worktree: $dir/tree"

    # The client tree and its prefix are cloned beside the database (awaited in 3b).
    local client_clone=""
    if [ "$with_client" = 1 ]; then
        if ! client_template_ready; then
            info "no client template yet ($CLIENT_TEMPLATE) - snapshotting it once"
            snapshot_client_template
        fi
        require_client_image
        client_template_update_prefix
        { flock -s 9; copy_reflink_user "$CLIENT_TEMPLATE/prefix" "$dir/client-prefix" \
            && copy_reflink_user "$CLIENT_TEMPLATE/client" "$dir/client"; } 9>"$CLIENT_TEMPLATE/.prefix.lock" &
        client_clone=$!
    fi

    # 2. the data: a reflink clone of the DB template (~1 s, no extra bytes)
    clone_db_template "$name"

    # 3. the configs: the main configs with slice-safe values
    log "Preparing configs (bot pool $bots/$max${clone_data:+, data cloned})"
    mkdir -p "$dir/configs"
    cp -a "$ROOT/configs/." "$dir/configs/"
    # The framework's keys live in `configs/bots.d/bots.conf` (roadmap item 303): ConfigMgr loads every
    # *.conf in the config *directory* (`--config-dir /configs/bots.d`), so the pool size is tuned there
    # and the port in the main file. The path is `bots.d/`, not the configs root - a bare
    # `configs/bots.conf` here aborted `stack.sh new` for every slice (2026-09-30).
    sed -i -E \
        -e "s/^Bot\.AutoLogin\.Min *=.*/Bot.AutoLogin.Min = $bots/" \
        -e "s/^Bot\.AutoLogin\.Max *=.*/Bot.AutoLogin.Max = $max/" \
        "$dir/configs/bots.d/bots.conf"
    sed -i -E "s/^WorldServerPort *=.*/WorldServerPort = 0/" "$dir/configs/worldserver.conf"
    grep -E '^(Bot\.AutoLogin\.(Min|Max))' "$dir/configs/bots.d/bots.conf" | sed 's/^/  /'
    grep -E '^WorldServerPort' "$dir/configs/worldserver.conf" | sed 's/^/  /'

    # 3a. the stage directory (mounted read-only at /stage), and with --stage the file the worldserver
    #     runs at startup: the key is replaced when the copied conf has it, appended when it has not.
    mkdir -p "$dir/stage"
    sync_stage_library "$name"
    if [ -n "$stage_file" ]; then
        [ -z "$stage_suffix" ] || stage_file="$(stage_suffixed "$stage_file" "$stage_suffix" "$dir/stage")" || die "--suffix $stage_suffix failed"
        [ "$stage_file" -ef "$dir/stage/$(basename "$stage_file")" ] || cp -f "$stage_file" "$dir/stage/$(basename "$stage_file")"
        if grep -qE '^Bot\.Stage\.File *=' "$dir/configs/bots.d/bots.conf"; then
            sed -i -E "s|^Bot\.Stage\.File *=.*|Bot.Stage.File = \"$(basename "$stage_file")\"|" "$dir/configs/bots.d/bots.conf"
        else
            printf 'Bot.Stage.File = "%s"\n' "$(basename "$stage_file")" >> "$dir/configs/bots.d/bots.conf"
        fi
        grep -E '^Bot\.Stage\.File' "$dir/configs/bots.d/bots.conf" | sed 's/^/  /'
        [ -z "$(stage_two_side "$name" "$dir/stage/$(basename "$stage_file")")" ] || info "both factions in the stage: AllowTwoSide.Interaction.Group = 1"
    fi

    # 3b. the headless game client + its Wine prefix, when asked for. Both are reflinked from
    #     stacks/client-template (created once by `stack.sh template --with-client`), so a slice
    #     starts from the same tree the live stack's own client uses at 0 new bytes (~2 s).
    if [ "$with_client" = 1 ]; then
        log "Reflink-cloning the client template into the slice"
        wait "$client_clone" || die "the client template did not clone into $dir (the lines above)"
        # The client's own auto-login file (line 1 email, line 2 password): the launcher reads it,
        # which is why no GUI login is ever needed.
        printf '%s\n%s\n' "$CLIENT_ACCOUNT_NAME" "$CLIENT_ACCOUNT_PASS" > "$dir/client/_retail_/login.txt"
        log "Configuring the client for this stack"
        # The game's sound plays into the container's PulseAudio null sink (no speaker anywhere), so
        # it is on at full volume: a `client.sh record` take carries it.
        local cw="$dir/client/_retail_/WTF/Config.wtf" kv
        for kv in gxWindow:1 GxMaximize:1 gxResolution:$CLIENT_RESOLUTION maxFPS:$CLIENT_MAXFPS maxFPSBk:$CLIENT_MAXFPS \
                  graphicsQuality:1 RAIDgraphicsQuality:1 Sound_MasterVolume:1 GxApi:D3D12; do
            wtf_set "$cw" "${kv%%:*}" "${kv#*:}"
        done
        slice_client_addressing "$name"
        install_client_addons "$name"
        info "display: one container-local compositor (headless, X-free, agent-only - no window and"
        info "               no host compositor involved; winewayland, no X server at all, no"
        info "               /dev/input and no seatd - client-inputd holds the seat's keyboard)."
        info "               The client is invisible by design: a capture is how it is seen"
        info "               (./client.sh shot -> grim, record -> wf-recorder), and its input comes"
        info "               from key/type (keyinject).  ~13% of a core against Xvfb's ~110%"
        info "               (docs/dev-stacks.md)."
    fi

    local data_dir="$ROOT/data"
    if [ "$clone_data" = 1 ]; then
        log "Reflink-cloning data/ (~30 GB of extents, no new bytes)"
        cp -RH --preserve=all --reflink=always "$ROOT/data" "$dir/data"
        data_dir="$dir/data"
    fi

    # 4. the env the compose override interpolates. The relative dirs need a
    #    the leading ./ or compose parses them as *named volumes* ("refers to
    #    undefined volume stacks/active/<name>/configs").
    local profiles=""
    if [ "$with_client" = 1 ]; then
        profiles="bnetserver,client"   # a client needs a bnetserver to log in to
    elif [ "$with_bnet" = 1 ]; then
        profiles="bnetserver"
    fi
    cat > "$(env_file "$name")" <<EOF
# slice stack '$name' (see docs/dev-stacks.md) - written by stack.sh new
STACK_NAME=$name
STACK_DIR=./stacks/active/$name
LOGS_DIR=./stacks/active/$name/logs
CONFIGS_DIR=./stacks/active/$name/configs
STAGE_DIR=./stacks/active/$name/stage
DATA_DIR=$data_dir
DB_BUFFER_POOL=512M
COMPOSE_PROFILES=$profiles
# --- headless game client (only used when the client profile is on) ---
HOST_UID=$(id -u)
HOST_GID=$(id -g)
CLIENT_UID=$(id -u)
CLIENT_GID=$(id -g)
CLIENT_RESOLUTION=$CLIENT_RESOLUTION
CLIENT_MAXFPS=$CLIENT_MAXFPS
CLIENT_DIR=./stacks/active/$name/client
CLIENT_PREFIX_DIR=./stacks/active/$name/client-prefix
CLIENT_STATE_DIR=./stacks/active/$name/client-state
# The machine identity the client launcher reads (mounted at /etc/machine-id). Deliberately NOT per
# stack: the file lives in the shared client template, so every stack reports the same machine, and
# client.sh seeds it when it is missing (trap client-container-machine-id).
CLIENT_MACHINE_ID=./stacks/client-template/machine-id
CLIENT_ACCOUNT_NAME=$CLIENT_ACCOUNT_NAME
CLIENT_ACCOUNT_PASS=$CLIENT_ACCOUNT_PASS
CLIENT_PORTAL=127.0.0.1
PROTON_TOOL=$PROTON_TOOL
# 1: \`up\` after \`reset-db\` imports the live DB's compiled guides (stack.sh new --live-guides)
LIVE_GUIDES=$live_guides
# --- the container-local compositor's config (mounted read-only by compose) ---
CLIENT_SWAY_CONFIG=./etc/sway/config
EOF
    # A project network left by an earlier stack of this name (no container on it) would keep its old subnet.
    docker network rm "$(slice_network "$name")" >/dev/null 2>&1 || true
    ensure_stack_subnet "$name"

    # 5. a note for whoever lands in this directory in six weeks
    cat > "$dir/README.md" <<EOF
# slice stack: $name

branch \`$branch\` (worktree \`tree/\`), own mysql datadir (reflinked), own logs and configs,
no published ports. Manage it with \`./stack.sh\` from the repo root; the subagent workflow is in
\`docs/dev-stacks.md\`. Built by \`stack.sh new\` at $(date -Iseconds).
EOF
    # The run that created it (no runtime cap, so its age says nothing): the Claude Code session this
    # call descends from; the stale sweep keeps the stack while that process lives.
    local run_id; run_id="$(claude_ancestor || true)"
    [ -n "$run_id" ] && printf '%s\n' "${run_id% *}" "${run_id#* }" > "$dir/.run"

    if [ "$no_start" = 1 ]; then
        info "stack '$name' created, not started (--no-start): worktree $dir/tree - start it with ./stack.sh up $name"
        return 0
    fi
    log "Starting the stack"
    if [ "$with_client" = 1 ]; then
        # The client container mounts this shared file at /etc/machine-id, and docker turns a *missing*
        # bind source into a directory - so it has to exist before anything creates the container
        # (client.sh seeds it too, but the first `up` of a fresh host is this one).
        ensure_machine_id "$(machine_id_path)"
    fi
    # The guides are the template's, unless --live-guides asks for the live DB's: BotGuideMgr reads them at
    # startup, so the import runs with only the database up.
    if [ "$live_guides" = 1 ]; then
        compose "$name" up -d db >/dev/null
        wait_healthy "$name"
        log "Importing the live DB's compiled guides"
        ensure_slice_guides "$name" || true
    fi
    compose_up_tolerant "$name"
    wait_healthy "$name"

    if [ "$with_client" = 1 ]; then
        slice_client_setup "$name"
        info "client is up (nothing runs in it until ./client.sh $name launch)"
    fi
    # The game needs about 12 s before it first talks to a server, so --launch starts it while the worldserver
    # boots.  Its carrier logs in again until the realm is up, so an early client is not lost.
    # With --stage the login is held until the stage run is over: a stage's camera line refuses a connected client.
    if [ "$launch" = 1 ]; then
        log "Launching the slice's client (--launch)"
        if [ -n "$stage_file" ] && [ "$no_wait" = 0 ]; then hold_client="--enter"; else "$ROOT/client.sh" "$name" launch --enter --no-wait; fi
    fi
    if [ -n "$hold_client" ]; then
        # shellcheck disable=SC2086  # the options are words
        "$ROOT/client.sh" "$name" launch --hold $hold_client
    fi
    # `--no-wait` skips only the worldserver gate: the DB gate above (wait_healthy) and the guide
    # checksum still ran, and the caller's next `./dev-loop.sh --stack $name` boots the worldserver
    # again at the end of its build - that boot is the readiness gate that matters (the ~12 s here
    # is discarded by the rebuild). Say so instead of leaving the skipped gate unstated.
    if [ "$no_wait" = 1 ]; then
        info "worldserver: first boot not awaited (--no-wait) - the next ./dev-loop.sh --stack $name boot is the gate"
    else
        wait_world_ready "$name"
    fi

    # The deploy dir this stack just booted is the HOST build's, seeded by `new`; when this slice's
    # tree is ahead of it the running code is not the tree's code and nothing looks wrong (item 357's
    # phase 3 drove the pre-port binary for 19 minutes). `new` cannot fix that - building is the
    # caller's next step - but it says so, and `stack.sh up` refuses outright (trap
    # slice-stale-seeded-build).
    warn_slice_rev "$name"

    # `--stage`: the worldserver runs the file at startup (Bot.Stage.File); the set is staged when
    # Bots.log carries the done line. A failed line is reported, not fatal to the slice; a run that
    # never finishes is.
    if [ -n "$stage_file" ]; then
        if [ "$no_start" = 1 ] || [ "$no_wait" = 1 ]; then
            info "stage '$(basename "$stage_file")': not awaited ($([ "$no_start" = 1 ] && echo --no-start || echo --no-wait)) - it runs at the worldserver's startup"
        else
            log "Waiting for the stage run"
            local stage_rc=0
            local sb wout wrc=0; sb="$(basename "$stage_file")"
            # The startup run belongs to this boot, so its done line is the first one in the new log.
            wout="$("$ROOT/tools/observe/observe" "$name" wait --log Bots.log --from file --grep "$(stage_done_re "$sb")" \
                --lines 1 --timeout "${STAGE_TIMEOUT:-600}")" || wrc=$?
            stage_report "$name" "$sb" "$wrc" "$wout" || stage_rc=$?
            [ "$stage_rc" = 2 ] || stage_camera_seed "$name" "$ACTIVE/$name/stage/$sb"
            info "staged in $(( $(date +%s) - new_t0 )) s from the start of new"
            [ "$stage_rc" = 2 ] && die "stage '$(basename "$stage_file")' did not finish (see above)"
            [ "$stage_rc" = 0 ] || die "the stage run had failed/refused/timed-out lines (listed above); the slice '$name' stays up"
        fi
    fi

    # No `cmd_status` here any more: it cost a second `compose ps`, a `worldserver --version` exec of
    # a 48 MB binary and `du -sh /var/lib/mysql` over the whole 5.5 GiB datadir, on containers the
    # two gates above had just proven ready. What a caller needs is the one thing neither gate says:
    # where the tree is and what to do next.
    if [ "$launch" = 1 ] && [ "$no_wait" = 0 ]; then
        if [ -n "$hold_client" ]; then "$ROOT/client.sh" "$name" launch --enter; else "$ROOT/client.sh" "$name" enter-world; fi
    fi
    info "stack '$name' is up - containers: $(docker ps --filter "name=^wow-$name-" --format '{{.Names}}' 2>/dev/null | tr '\n' ' ')"
    info "next    : edit $dir/tree, then ./dev-loop.sh --stack $name   (./stack.sh status $name for the detail)"
}

# ---------------------------------------------------------------------------
# live: the one port-publishing stack (promoted with ./framework/work.sh promote)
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
    [ "$img" = "$live" ] || info "drift  : the live stack runs a dev-loop artifact, not the image - ./framework/work.sh promote fixes it"
    info "bots   : $(online_bots wowmidnight-db 2>/dev/null || echo '?') online"
    # Why that count: the pool's slots, the slots stopped bots hold, one line per stopped bot.
    "$ROOT/tools/observe/observe" live pool 2>/dev/null | while IFS= read -r l; do info "         $l"; done || true
    info "logs   : logs/worldserver/Server.log"
    info "promote: ./framework/work.sh promote   (rebuild the image + re-stand the live stack after committing to main)"
}

# ---------------------------------------------------------------------------
# inspection
# ---------------------------------------------------------------------------
cmd_list() {
    shopt -s nullglob
    # stacks/active/ is the whole inventory: the templates live beside it
    # and are never stacks (`list` reports the DB template separately, below).
    local dirs=("$ACTIVE"/*/)
    shopt -u nullglob
    # Age is the stack's creation stamp, which `new` writes into its README - the one datum that
    # says whether a stack is somebody's running work or a leftover. 32% of the slices created on
    # 2026-09-29..10-01 were never reaped (37 of 117; 6 of them by agents the 50-minute cap killed),
    # and a leftover keeps 3 containers and its datadir alive.
    local stale_hours="${STALE_HOURS:-6}" stale=() held_stacks=()
    # Rows are collected first and the widths taken from the longest value (item 434): a fixed
    # %-28s let a long branch or slice name push every later field out from under its header.
    local rows=("SLICE"$'\t'"BRANCH"$'\t'"STATE"$'\t'"BOTS"$'\t'"AGE"$'\t'"CLIENT"$'\t'"HOLD")
    for d in "${dirs[@]}"; do
        local n; n="$(basename "$d")"
        [ -f "$d/.env" ] || continue
        local br state bots client created cs age hold="-"
        br="$(git -C "$d/tree" rev-parse --abbrev-ref HEAD 2>/dev/null)" || br="-"
        # A missing container makes `docker inspect -f` print an empty line AND fail, so `|| echo`
        # would yield $'\n-' and the embedded newline truncates the row when it is read back.
        state="$(docker inspect -f '{{.State.Status}}' "wow-$n-worldserver" 2>/dev/null)" || state=stopped
        bots="$(online_bots "wow-$n-db" 2>/dev/null || echo -)"
        client="$(docker inspect -f '{{.State.Status}}' "wow-$n-client" 2>/dev/null)" || client=-
        is_held "$n" && { hold="held"; held_stacks+=("$n"); }
        created="$(sed -n 's/.* at \([0-9T:+-]*\)\.$/\1/p' "$d/README.md" 2>/dev/null | tail -1)"
        age="-"
        if [ -n "$created" ] && cs="$(date -d "$created" +%s 2>/dev/null)"; then
            local age_h=$(( ( $(date +%s) - cs ) / 3600 ))
            age="${age_h}h"
            [ "$age_h" -ge "$stale_hours" ] && [ "$hold" = "-" ] && stale+=("$n")
        fi
        rows+=("$n"$'\t'"${br:--}"$'\t'"${state:--}"$'\t'"${bots:--}"$'\t'"$age"$'\t'"${client:--}"$'\t'"$hold")
    done
    local w=(0 0 0 0 0 0) r f i cols
    for r in "${rows[@]}"; do
        IFS=$'\t' read -r -a cols <<<"$r"
        for i in 0 1 2 3 4 5; do f="${cols[i]}"; [ "${#f}" -gt "${w[i]}" ] && w[i]="${#f}"; done
    done
    for r in "${rows[@]}"; do
        IFS=$'\t' read -r -a cols <<<"$r"
        printf '%-*s %-*s %-*s %-*s %-*s %-*s %s\n' "${w[0]}" "${cols[0]}" "${w[1]}" "${cols[1]}" \
            "${w[2]}" "${cols[2]}" "${w[3]}" "${cols[3]}" "${w[4]}" "${cols[4]}" "${w[5]}" "${cols[5]}" "${cols[6]}"
    done
    if [ -d "$DB_TEMPLATE/mysql" ]; then
        # The capture date is the one datum that says whether this template still describes the
        # branch: a slice clones its `characters` roster from here, so a template older than the
        # work being sliced is a slice that starts from a stale world (`new` applies the branch's
        # sql/ at boot, which fixes the schema, never the rows).
        printf '\ntemplate: %s (revision %s, %s, captured %s, CoW cost %s KiB)\n' "$DB_TEMPLATE" \
            "$(sed -n 's/^revision=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)" \
            "$(sed -n 's/^datadir=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)" \
            "$(sed -n 's/^captured=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)" \
            "$(sed -n 's/^fs_used_delta_kib=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)"
        # Staleness (item 534): the snapshot only ever refreshes on an explicit `template`, so say when
        # it is old, and when the client template lags ./client. Notes only; nothing is refreshed here.
        local t_cap t_days t_cb c_cb
        t_cap="$(sed -n 's/^captured=//p' "$DB_TEMPLATE/REVISION" 2>/dev/null)"
        if [ -n "$t_cap" ] && t_cap="$(date -d "$t_cap" +%s 2>/dev/null)"; then
            t_days=$(( ( $(date +%s) - t_cap ) / 86400 ))
            [ "$t_days" -lt 7 ] || printf 'note: db template is %sd old - a fresh slice carries every migration and guide table since then; refresh: ./stack.sh template\n' "$t_days"
        fi
        if [ -d "$CLIENT_TEMPLATE/client/_retail_" ]; then
            t_cb="$(client_build "$CLIENT_TEMPLATE/client")"; c_cb="$(client_build "$CLIENT_SRC")"
            [ "$t_cb" = "$c_cb" ] || printf 'note: client template is build %s, ./client is %s; refresh: ./stack.sh template --client-only\n' "$t_cb" "$c_cb"
        fi
    else
        printf '\ntemplate: none (./stack.sh template)\n'
    fi

    if [ "${#stale[@]}" -gt 0 ]; then
        info "older than ${stale_hours}h (yours? a reaped stack frees its containers and datadir): ${stale[*]}"
        info "  reap them all: ./stack.sh rm --stale $stale_hours     (any one: ./stack.sh rm <name>)"
    fi

    # Held stacks are the hand-back awaiting the orchestrator's review (roadmap item 430): the sweeps
    # skip them, so say which they are and both ways out.
    if [ "${#held_stacks[@]}" -gt 0 ]; then
        local h
        for h in "${held_stacks[@]}"; do
            info "held (awaiting review): $h - $(hold_reason "$h")   (release: ./stack.sh release $h, reap: ./stack.sh rm $h)"
        done
    fi

    # A stack skeleton nobody owns is still consuming disk and possibly running containers; say so,
    # with the command that removes it (the `--` matters when its name begins with '-').
    local orphans; orphans="$(orphan_stack_dirs)"
    if [ -n "$orphans" ]; then
        printf '\nunregistered stack directories (no .env - no command could address these):\n'
        local n size c
        while IFS= read -r n; do
            # du exits 1 on a tree this user cannot read (a pre-item-538 uid-999 datadir: Permission denied) while still printing the
            # total; under pipefail + set -e that killed `list` after the header, and every consumer
            # (status, promotion check, prune) then failed closed (item 536 F2).
            size="$(du -sh "$ACTIVE/$n" 2>/dev/null | cut -f1 || true)"
            c="$(docker ps -a --filter "name=^wow-$n-" --format '{{.Names}}' 2>/dev/null | tr '\n' ' ')"
            printf '  %-20s %-6s containers: %s\n' "$n" "${size:-?}" "${c:-none}"
            printf '  %-20s reap: ./stack.sh rm -- %s\n' "" "$n"
        done <<< "$orphans"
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
    local bots; bots="$(online_bots "wow-$name-db" 2>/dev/null || echo '?')"
    info "bots online: $bots"
    if container_exists "wow-$name-client"; then
        info "client   : $(docker inspect -f '{{.State.Status}}' "wow-$name-client") on $(sed -n 's/^CLIENT_PORTAL=//p' "$dir/.env") - drive it with ./client.sh $name"
    fi
}

cmd_bots() {
    local name="$1"; require_stack "$name"
    dbq "wow-$name-db" characters \
        -e "SELECT c.name, c.level, c.online, r.guide_key, r.step FROM characters c \
            LEFT JOIN character_bot_route r ON r.guid = c.guid WHERE c.online = 1 ORDER BY c.level DESC;"
}

# ---------------------------------------------------------------------------
# party: stage exactly a named set of bots online in a slice
# ---------------------------------------------------------------------------
# The pool keeps the first TargetOnline() = min(Max, enabled) ENABLED roster rows online, in guid
# order (BotPoolMgr::Reconcile), and re-reads the roster every 30 s. `.bots login` only sets
# enabled = 1, so a high-guid bot beyond Max is logged straight out again. The one deterministic
# way to get a chosen set online is the roster itself: every row disabled, exactly the set enabled.
#
# The seat prediction mirrors TakePartySlot (BotLfgMgr.cpp): the all-bot dungeon queue seats its
# online candidates in guid order (BotMgr's session map is keyed by guid), each taking the first of
# tank -> healer -> damage that its CLASS can fill (ClassLfgRoles: every ChrSpecialization role of
# the class, not the active spec), against 1 tank / 1 healer / 3 damage per party.
party_class_roles() { # party_class_roles <classId> -> "<class name> <T?H?D?>" (ChrSpecialization.db2 roles)
    case "$1" in
        1)  echo "Warrior TD" ;;   2)  echo "Paladin THD" ;; 3)  echo "Hunter D" ;;
        4)  echo "Rogue D" ;;      5)  echo "Priest HD" ;;   6)  echo "DeathKnight TD" ;;
        7)  echo "Shaman HD" ;;    8)  echo "Mage D" ;;      9)  echo "Warlock D" ;;
        10) echo "Monk THD" ;;     11) echo "Druid THD" ;;   12) echo "DemonHunter TD" ;;
        13) echo "Evoker HD" ;;    *)  echo "class$1 ?" ;;
    esac
}

party_online() { # party_online <name> -> "<bots list header>" then one "<bot name>\t<state>" per bot
    local out
    out="$("$ROOT/tools/observe/observe" "$1" console "bots list" 2>&1)" || { printf 'ERR\t%s\n' "$out"; return 0; }
    # awk reads all of its input: an early-exit reader (`grep -m1`, `head`) is a SIGPIPE under pipefail.
    printf '%s\n' "$out" | awk '/Bot pool: / && !f { sub(/.*Bot pool: /, "Bot pool: "); print; f = 1 }'
    printf '%s\n' "$out" | awk -F'|' 'NF >= 9 {
        n = $2; s = $(NF - 1); gsub(/^ +| +$/, "", n); gsub(/^ +| +$/, "", s); print n "\t" s }'
}

cmd_party() {
    local name="${1:-}"; shift || true
    local list="${1:-}"; shift || true
    local timeout=300 wait=1
    while [ $# -gt 0 ]; do
        case "$1" in
            --timeout) timeout="${2:?}"; shift ;;
            --no-wait) wait=0 ;;
            *) die "unknown option for party: $1" ;;
        esac; shift
    done
    [ -n "$name" ] && [ -n "$list" ] || die "usage: stack.sh party <name> A,B,C,D,E [--timeout S] [--no-wait]"
    require_stack "$name"
    local db="wow-$name-db"
    pdb() { dbq "$db" -N -B characters -e "$1" 2> >(grep -v 'Using a password' >&2); }

    # Names are letters only (a character name cannot hold anything else), which is also what makes
    # them safe to put in the SQL below.
    local -a want=() ; local n seen=","
    IFS=',' read -r -a want <<< "$list"
    local -a names=()
    for n in "${want[@]}"; do
        n="${n//[[:space:]]/}"
        [ -n "$n" ] || continue
        [[ "$n" =~ ^[[:alpha:]]{2,12}$ ]] || die "not a character name: '$n'"
        case "$seen" in *",${n,,},"*) die "'$n' is named twice" ;; esac
        seen+="${n,,},"; names+=("$n")
    done
    [ "${#names[@]}" -gt 0 ] || die "no bot names given"
    local in; in="$(printf "'%s'," "${names[@]}")"; in="${in%,}"

    # Resolve against the roster: a name that is not a roster bot is refused before anything is written.
    local rows
    rows="$(pdb "SELECT c.guid, c.name, c.class, r.mode, (s.guid IS NOT NULL) \
        FROM characters c JOIN character_bot_roster r ON r.guid = c.guid \
        LEFT JOIN bot_stopped s ON s.guid = c.guid WHERE c.name IN ($in) ORDER BY c.guid")"
    local -a unknown=() stopped=()
    for n in "${names[@]}"; do
        printf '%s\n' "$rows" | awk -F'\t' -v n="${n,,}" 'tolower($2) == n { f = 1 } END { exit !f }' || unknown+=("$n")
    done
    if [ "${#unknown[@]}" -gt 0 ]; then
        local u nonroster=""
        for u in "${unknown[@]}"; do
            if [ "$(pdb "SELECT COUNT(*) FROM characters WHERE name = '$u'")" != 0 ]; then
                nonroster+=" $u"
            fi
        done
        die "not roster bots in '$name': ${unknown[*]}${nonroster:+ (a character but not a bot:$nonroster)} - nothing written"
    fi
    local -a guids=() bnames=() classes=() modes=()
    local g bn cl md st
    while IFS=$'\t' read -r g bn cl md st; do
        guids+=("$g"); bnames+=("$bn"); classes+=("$cl"); modes+=("$md")
        [ "$st" = 1 ] && stopped+=("$bn")
    done <<< "$rows"
    if [ "${#stopped[@]}" -gt 0 ]; then
        die "stopped on a guide step (bot_stopped), so the pool keeps them offline: ${stopped[*]} - '.bots resume <name>' first; nothing written"
    fi

    # The cap the running server holds (its own `.bots list` header, not the config file - an edit
    # only counts after `.reload config`). Staged bots are outside it.
    local header min max auto=0 m
    header="$(party_online "$name" | awk 'NR == 1')"
    case "$header" in ERR*) die "console of '$name' did not answer: ${header#ERR	}" ;; esac
    min="$(sed -n 's/.*Min = \([0-9]*\).*/\1/p' <<< "$header")"
    max="$(sed -n 's/.*Max = \([0-9]*\)).*/\1/p' <<< "$header")"
    [ -n "$min" ] && [ -n "$max" ] || die "could not read Bot.AutoLogin.Min/Max from '.bots list': $header"
    for m in "${modes[@]}"; do [ "$m" = staged ] || auto=$((auto + 1)); done
    if [ "$auto" -gt 0 ]; then
        if [ "$min" = 0 ] && [ "$max" = 0 ]; then
            die "the pool is inactive (Min = 0, Max = 0): set Bot.AutoLogin.Max = $auto in $(stack_dir "$name")/configs/bots.d/bots.conf, then tools/observe/observe $name console 'reload config'"
        fi
        if [ "$max" != 0 ] && [ "$max" -lt "$auto" ]; then
            die "Bot.AutoLogin.Max = $max < $auto: set Bot.AutoLogin.Max = $auto in $(stack_dir "$name")/configs/bots.d/bots.conf, then tools/observe/observe $name console 'reload config'"
        fi
    fi
    [ "$min" = 0 ] || info "warning: Bot.AutoLogin.Min = $min: a restart creates enabled bots up to Min (EnsureMinimumRoster); set Min = 0 to keep the staged set exact across a restart"

    # Write: every roster row disabled, exactly the set enabled - one statement.
    local gin; gin="$(IFS=,; echo "${guids[*]}")"
    pdb "UPDATE character_bot_roster SET enabled = IF(guid IN ($gin), 1, 0)"
    info "roster of '$name': enabled exactly ${bnames[*]} (guids $gin); every other row disabled"

    # Seat prediction (TakePartySlot): guid order, class roles, P x (1 tank / 1 healer / 3 damage) with
    # P = Bot.Dungeon.PartiesPerDungeon (read per queue, so the slice's config file is what it uses
    # after a `reload config`).
    local parties
    parties="$(sed -n 's/^Bot\.Dungeon\.PartiesPerDungeon *= *\([0-9]*\).*/\1/p' "$(stack_dir "$name")/configs/bots.d/bots.conf" | tail -1)"
    [ -n "$parties" ] && [ "$parties" -ge 1 ] || parties=1
    local tanks=0 healers=0 damage=0 i cname roles seat
    log "predicted Dungeon Finder seats (all-bot queue: guid order, class roles, $parties x 1 tank / 1 healer / 3 damage)"
    printf '  %-10s %-12s %-12s %-6s %s\n' guid name class roles seat
    for i in "${!guids[@]}"; do
        read -r cname roles <<< "$(party_class_roles "${classes[$i]}")"
        if [ $((tanks + healers + damage)) -ge $((5 * parties)) ]; then seat="surplus (party full)"
        elif [ "$tanks" -lt "$parties" ] && [[ "$roles" == *T* ]]; then seat=tank; tanks=$((tanks + 1))
        elif [ "$healers" -lt "$parties" ] && [[ "$roles" == *H* ]]; then seat=healer; healers=$((healers + 1))
        elif [ "$damage" -lt $((3 * parties)) ] && [[ "$roles" == *D* ]]; then seat=damage; damage=$((damage + 1))
        else seat="NONE (no open slot its class can fill)"
        fi
        printf '  %-10s %-12s %-12s %-6s %s\n' "${guids[$i]}" "${bnames[$i]}" "$cname" "$roles" "$seat"
    done
    if [ "$tanks" -lt "$parties" ] || [ "$healers" -lt "$parties" ] || [ "$damage" -lt $((3 * parties)) ]; then
        info "warning: this set leaves the party at $tanks tank / $healers healer / $damage damage - the all-bot queue cannot fill it"
    fi
    info "a bot that is dead, in a battleground or locked out of the dungeon (level, Chromie Time era) is not a candidate and its seat moves down the list"

    [ "$wait" = 1 ] || return 0

    # Wait until `.bots list` shows exactly the set, in world, twice 40 s apart (the roster reload is
    # 30 s and the reconcile 5 s, so a set that still holds after 40 s has been through a reload).
    local want_sorted; want_sorted="$(printf '%s\n' "${bnames[@]}" | sort)"
    local deadline=$((SECONDS + timeout)) first=-1 got
    log "waiting for exactly that set online, in world, twice 40 s apart (timeout ${timeout} s)"
    while [ "$SECONDS" -lt "$deadline" ]; do
        got="$(party_online "$name" | tail -n +2 | awk -F'\t' '$2 == "in world" { print $1 }' | sort)"
        if [ "$got" = "$want_sorted" ]; then
            if [ "$first" -ge 0 ] && [ $((SECONDS - first)) -ge 40 ]; then
                log "party staged in '$name': ${bnames[*]} online, unchanged over $((SECONDS - first)) s"
                return 0
            fi
            if [ "$first" -lt 0 ]; then first=$SECONDS; info "exact set online at +${SECONDS}s; re-checking in 40 s"; fi
            sleep $((first + 40 - SECONDS > 0 ? first + 40 - SECONDS : 1))
        else
            [ "$first" -lt 0 ] || info "set changed after +${first}s (now: ${got//$'\n'/ }); waiting again"
            first=-1
            # A bot of the set that hit a guide stop stays offline until `.bots resume` - waiting longer
            # cannot bring it back, so name it and stop. A questing bot hits stops; `.bots goal <bot> none`
            # before staging keeps the set still.
            local stops
            stops="$(pdb "SELECT c.name, s.quest_id, s.reason, s.detail FROM bot_stopped s JOIN characters c ON c.guid = s.guid WHERE s.guid IN ($gin)")"
            if [ -n "$stops" ]; then
                printf '%s\n' "$stops" | awk -F'\t' '{ printf "  stopped: %s (quest %s) %s - %s\n", $1, $2, $3, $4 }' >&2
                die "part of the set hit a guide stop (bot_stopped) and went offline: '.bots resume <name>' it; '.bots goal <name> none' before staging keeps a bot from questing"
            fi
            sleep 5
        fi
    done
    die "timeout after ${timeout} s: online in world = [${got//$'\n'/ }], wanted [${want_sorted//$'\n'/ }]"
}

cmd_logs() {
    local name="$1"; shift
    local what=worldserver
    # The optional log selector is the first argument that is not a flag (`logs x db`, `logs x
    # --lines 5`).
    if [ $# -gt 0 ] && [ "${1#--}" = "$1" ]; then what="$1"; shift; fi
    require_stack "$name"
    # A flag turns the follow off: the machine-friendly observe path answers it, and observe's
    # `logs` never follows. `--no-follow` is stack.sh's word for that and is dropped before the
    # delegate (observe has no such flag - not following IS its default).
    if [ $# -gt 0 ]; then
        local -a rest=()
        while [ $# -gt 0 ]; do
            case "$1" in
                --no-follow) shift ;;
                --) shift; rest+=("$@"); break ;;
                *) rest+=("$1"); shift ;;
            esac
        done
        exec "$ROOT/tools/observe/observe" "$name" logs --what "$what" "${rest[@]}"
    fi
    case "$what" in
        worldserver) tail -f "$(stack_dir "$name")/logs/worldserver/Server.log" ;;
        db)          docker logs -f "wow-$name-db" ;;
        client)      docker logs -f "wow-$name-client" ;;
        *)           docker logs -f "wow-$name-$what" ;;
    esac
}

# ---------------------------------------------------------------------------
# stage files: `.bots stage <file>` runs the `.bots` lines of <Bot.Stage.Dir>/<file> (/stage in the
# container = stacks/active/<n>/stage) and ends with one Bots.log line, "Stage '<file>' done: ...";
# each line's result goes to logs/worldserver/stage/<file>.out.
# ---------------------------------------------------------------------------

# stage_check_file <path> - print the absolute path of a readable stage file whose name is one plain
# word (it is sent as `bots stage <name>` and written into bots.conf); else say why on stderr, rc 1.
stage_check_file() {
    local f="$1"
    [ -f "$f" ] && [ -r "$f" ] || { printf 'error: stage file %s is not a readable file\n' "$f" >&2; return 1; }
    case "$(basename "$f")" in
        *[!A-Za-z0-9._-]*|.*) printf 'error: stage file name %s: use letters, digits, ._- only (no leading dot)\n' "$(basename "$f")" >&2; return 1 ;;
    esac
    printf '%s/%s\n' "$(cd "$(dirname "$f")" && pwd)" "$(basename "$f")"
}

# sync_stage_library <name> - stacks/active/<name>/stage/library becomes a current copy of the repo's
# stage-library/ (nothing stale is kept); no-op while the repo has no stage-library/.
sync_stage_library() {
    [ -d "$ROOT/stage-library" ] || return 0
    local d="$ACTIVE/$1/stage/library" n="$ACTIVE/$1/stage/library.new.$$"
    mkdir -p "$ACTIVE/$1/stage"
    rm -rf "$n"
    cp -a "$ROOT/stage-library" "$n"
    # One rename swaps the copy in (the exchange keeps a library in place at every instant); the
    # two-rename form is the fallback where `mv --exchange` is missing or the library is new.
    if [ -d "$d" ] && mv -T --exchange "$n" "$d" 2>/dev/null; then
        rm -rf "$n"
    else
        [ ! -d "$d" ] || mv -T "$d" "$n.old"
        mv -T "$n" "$d"
        rm -rf "$n.old"
    fi
}

# stage_done_re <base> - the Bots.log done line of <base>, as an ERE.
stage_done_re() { printf "Stage '%s' done:" "$(printf '%s' "$1" | sed 's/[][\.*^$+?(){}|/]/\\&/g')"; }

# stage_report <name> <base> <observe-wait-rc> <observe-wait-output> - what the finished wait found: the
# summary and every .out line that is not ok/exists. rc 0 all clean; 1 a failed/refused/timed-out line;
# 2 no done line (timeout or the worldserver stopped).
stage_report() {
    local name="$1" base="$2" rc="$3" out="$4" done_line outf nonok
    if [ "$rc" != 0 ]; then
        printf '%s\n' "$out"
        printf 'error: no "Stage %s done" line (observe wait exit %s)\n' "'$base'" "$rc" >&2
        return 2
    fi
    done_line="$(printf '%s\n' "$out" | grep -a "Stage '.*' done:" | tail -1)"
    printf '%s\n' "$done_line"
    outf="$ACTIVE/$name/logs/worldserver/stage/$base.out"
    if [ -f "$outf" ]; then
        nonok="$(grep -avE '^L[^ ]+ (ok|exists) ' "$outf" || true)"
        [ -z "$nonok" ] || printf '%s\n' "$nonok"
    else
        printf 'note: %s is missing\n' "$outf" >&2
    fi
    # The counts, from the summary line: failed, refused, timed out.
    local f r t
    f="$(printf '%s' "$done_line" | sed -nE 's/.* ([0-9]+) failed,.*/\1/p')"
    r="$(printf '%s' "$done_line" | sed -nE 's/.* ([0-9]+) refused,.*/\1/p')"
    t="$(printf '%s' "$done_line" | sed -nE 's/.* ([0-9]+) timed out,.*/\1/p')"
    if [ -z "$f$r$t" ]; then
        printf 'error: could not read the counts from the done line\n' >&2
        return 1
    fi
    [ "${f:-0}" = 0 ] && [ "${r:-0}" = 0 ] && [ "${t:-0}" = 0 ]
}

# stage_camera_seed <name> <staged file> - a file whose group names a `camera <Name>` was staged with the camera on the
# client's game account: on a slice with a client, write the recording UI seed for it under that account
# (`client.sh ui-seed`, which also puts it first in the character list), so launch + enter-world logs it in.
stage_camera_seed() {
    local name="$1" file="$2" cam
    [ -f "$file" ] || return 0
    cam="$(sed -nE 's/^[[:space:]]+[Cc][Aa][Mm][Ee][Rr][Aa][[:space:]]+([A-Za-z]+).*/\1/p' "$file" | head -1)"
    [ -n "$cam" ] || return 0
    if ! grep -qE '^CLIENT_ACCOUNT_ID=[1-9]' "$ACTIVE/$name/.env" 2>/dev/null; then
        info "camera $cam: slice '$name' has no client (--with-client) - no UI seed written"
        return 0
    fi
    "$ROOT/client.sh" "$name" ui-seed "$cam" ||
        info "warning: the UI seed for camera $cam failed - run ./client.sh $name ui-seed $cam before launch"
    info "camera $cam: ./client.sh $name launch --no-harness --character $cam && ./client.sh $name enter-world (the self-bot turns on once it is in the world)"
}

# stage_gate <file> - `stage-library check` of the file; rc 1 (with its findings) when a line fails to parse or
# names an id the DB2 files lack. The other kinds are plausibility findings of a logged loadout and do not stop.
stage_gate() {
    "$ROOT/tools/stage-library/stage-library" check --fail-on parse,unknown-id "$1" >&2 || {
        printf 'error: stage-library check refuses %s (the lines above)\n' "$1" >&2; return 1; }
}

# stage_suffix_ok <suffix> - rc 1 unless the suffix is letters only (a character name has no digits).
stage_suffix_ok() {
    case "$1" in ''|*[!A-Za-z]*) printf 'error: --suffix %s: letters only\n' "$1" >&2; return 1 ;; esac
}

# stage_suffixed <file> <suffix> <dir> - write <dir>/<stem>-<suffix>.stage, the file with the suffix appended to every
# bot name, and print its path.
stage_suffixed() {
    local f="$1" suf="$2" dir="$3" base out
    base="$(basename "$f")"
    out="$dir/${base%.stage}-$suf.stage"
    mkdir -p "$dir"
    "$ROOT/tools/stage-library/stage-library" suffix "$f" "$suf" --out "$out" >&2 || return 1
    printf '%s\n' "$out"
}

# stage_ref_file <ENCOUNTER[@D][:CODE#FIGHT]|run:RUN>... - print the path of the stage file of the stored Warcraft Logs reference
# (`wcl-ref path`): the stored .stage of one, or the composed file of several (one raid per reference, a shared bot
# name respelled in the later one; written to a new temporary directory); else say why on stderr, rc 1.
stage_ref_file() {
    local sel enc diff pick paths=() seen=" "
    for sel in "$@"; do
        case "$seen" in *" $sel "*) printf 'error: --ref %s is given twice\n' "$sel" >&2; return 1 ;; esac
        seen="$seen$sel "
        case "$sel" in run:*)   # a stored raider.io run: its Mythic+ party with its key and route
            paths+=("$("$ROOT/tools/wcl-ref/wcl-ref" path "$sel")") || return 1; continue ;; esac
        enc="${sel%%:*}"; pick=""; diff=""
        case "$sel" in *:*) pick="${sel#*:}" ;; esac
        case "$enc" in *@*) diff="${enc#*@}"; enc="${enc%%@*}" ;; esac
        case "$enc" in ''|*[!0-9]*) printf 'error: --ref %s: use ENCOUNTER[@difficulty][:CODE#FIGHT] or run:RUN\n' "$sel" >&2; return 1 ;; esac
        paths+=("$("$ROOT/tools/wcl-ref/wcl-ref" path "$enc" ${diff:+--difficulty "$diff"} ${pick:+--ref "$pick"})") || return 1
    done
    if [ "${#paths[@]}" = 1 ]; then printf '%s\n' "${paths[0]}"; return 0; fi
    local dir out; dir="$(mktemp -d)" || return 1
    out="$dir/refs-$(printf '%s ' "$@" | sha1sum | cut -c1-8).stage"
    "$ROOT/tools/stage-library/stage-library" compose "${paths[@]}" --out "$out" >&2 || return 1
    printf '%s\n' "$out"
}

# A stage file with bots of both factions: their parties are formed by invitation, which the server refuses across factions unless
# AllowTwoSide.Interaction.Group is 1 (retail groups both). Sets it in the slice's own worldserver.conf; prints `set` when it changed.
stage_two_side() { # stage_two_side <name> <file>
    local conf="$ACTIVE/$1/configs/worldserver.conf"
    awk '$1 == "bot" && $3 ~ /^(Orc|Undead|Tauren|Troll|BloodElf|Goblin|Nightborne|HighmountainTauren|MagharOrc|ZandalariTroll|Vulpera)$/ { horde = 1 }
         $1 == "bot" && $3 ~ /^(Human|Dwarf|NightElf|Gnome|Draenei|Worgen|VoidElf|LightforgedDraenei|DarkIronDwarf|KulTiran|Mechagnome)$/ { alliance = 1 }
         END { exit !(horde && alliance) }' "$2" || return 0
    ! grep -qE '^AllowTwoSide\.Interaction\.Group *= *1' "$conf" || return 0
    sed -i -E 's/^AllowTwoSide\.Interaction\.Group *=.*/AllowTwoSide.Interaction.Group = 1/' "$conf"
    grep -qE '^AllowTwoSide\.Interaction\.Group *= *1' "$conf" || printf 'AllowTwoSide.Interaction.Group = 1\n' >> "$conf"
    echo set
}

cmd_stage() {
    local name="${1:-}" file="" tmo=600 suffix="" refs=()
    shift 2>/dev/null || true
    case "${1:-}" in -*) ;; ?*) file="$1"; shift ;; esac
    local usage="usage: stack.sh stage <name> <file> [--timeout S] [--suffix X] | stack.sh stage <name> --ref ENCOUNTER[@D][:CODE#FIGHT]|run:RUN... [--timeout S] [--suffix X]"
    while [ $# -gt 0 ]; do
        case "$1" in
            --ref) refs+=("${2:-}"); [ -n "${2:-}" ] || { echo "error: --ref needs ENCOUNTER[@D][:CODE#FIGHT]|run:RUN ($usage)" >&2; exit 2; }; shift 2 ;;
            --suffix) suffix="${2:-}"; stage_suffix_ok "$suffix" || exit 2; shift 2 2>/dev/null || { echo "error: --suffix needs letters ($usage)" >&2; exit 2; } ;;
            --timeout) tmo="${2:-}"; shift 2 2>/dev/null || { echo "error: --timeout needs seconds ($usage)" >&2; exit 2; } ;;
            *) echo "error: unknown argument '$1' ($usage)" >&2; exit 2 ;;
        esac
    done
    if [ "${#refs[@]}" -gt 0 ]; then
        [ -z "$file" ] || { echo "error: a file and --ref are two sources: give one ($usage)" >&2; exit 2; }
        file="$(stage_ref_file "${refs[@]}")" || exit 2
    fi
    if [ -z "$name" ] || [ -z "$file" ]; then echo "error: $usage" >&2; exit 2; fi
    case "$tmo" in ''|*[!0-9]*|0) echo "error: --timeout needs a positive number of seconds ($usage)" >&2; exit 2 ;; esac
    require_stack "$name"
    file="$(stage_check_file "$file")" || exit 2
    stage_gate "$file" || exit 2
    ensure_stage_dir "$name"
    if [ -n "$suffix" ]; then
        file="$(stage_suffixed "$file" "$suffix" "$ACTIVE/$name/stage")" || { echo "error: --suffix $suffix failed" >&2; exit 2; }
    fi
    local base; base="$(basename "$file")"
    [ "$tmo" -le 3000 ] || tmo=3000
    local lock="$ACTIVE/$name/stage/.lock" cur reply wout wrc=0
    # One stage call at a time per slice, until the worldserver has answered `started` (the file and its
    # includes are parsed by then): a second call's library swap cannot pull files from under the parse.
    exec 9>"$lock"
    flock 9
    sync_stage_library "$name"
    local dest="$ACTIVE/$name/stage/$base"
    [ "$file" -ef "$dest" ] || cp -f "$file" "$dest"
    if [ -n "$(stage_two_side "$name" "$dest")" ]; then
        "$ROOT/tools/observe/observe" "$name" console "reload config" >/dev/null || die "AllowTwoSide.Interaction.Group is set in the slice's conf, but 'reload config' failed"
        info "both factions in the stage: AllowTwoSide.Interaction.Group = 1"
    fi
    # The cursor marks the end of Bots.log before the send: only a line written after it matches, a run
    # that ends before the wait starts is still found, and a roll of the log cannot lose it.
    cur="$(mktemp)"
    "$ROOT/tools/observe/observe" "$name" mark --log Bots.log "$cur" || { rm -f "$cur" "$cur.ino"; die "could not mark Bots.log"; }
    reply="$("$ROOT/tools/observe/observe" "$name" console "bots stage $base" 2>&1)" || true
    exec 9>&-
    case "$reply" in
        *"Stage '$base' started:"*) ;;
        *)  rm -f "$cur" "$cur.ino"
            printf '%s\n' "$reply"
            printf "error: the worldserver did not start 'bots stage %s'\n" "$base" >&2
            exit 1 ;;
    esac
    wout="$("$ROOT/tools/observe/observe" "$name" wait --log Bots.log --cursor "$cur" --grep "$(stage_done_re "$base")" \
        --lines 1 --timeout "$tmo")" || wrc=$?
    rm -f "$cur" "$cur.ino"
    local src=0
    stage_report "$name" "$base" "$wrc" "$wout" || src=$?
    [ "$src" = 2 ] || stage_camera_seed "$name" "$ACTIVE/$name/stage/$base"
    [ "$src" = 0 ] || exit 1
}

cmd_console() {
    local name="$1"; shift
    require_stack "$name"
    # An extra argument is one console line, which observe runs (it waits for the answer instead of
    # attaching forever). With no line the pty console is interactive - and without a tty on stdin
    # the attach would hang, so say so and stop (exit 2, never a hang).
    if [ $# -ge 1 ]; then
        exec "$ROOT/tools/observe/observe" "$name" console "$@"
    fi
    if [ ! -t 0 ]; then
        printf 'error: stack.sh console %s: no console line and stdin is not a tty; use: tools/observe/observe %s console "<line>"\n' \
            "$name" "$name" >&2
        exit 2
    fi
    docker attach "wow-$name-worldserver"
}

cmd_exec() {
    local name="$1"; shift; require_stack "$name"
    # An interactive tty gets the -it exec (unchanged); anything else goes through observe exec, which
    # has no tty, reads stdin from /dev/null and is `timeout`-bounded - so a piped caller cannot hang.
    if [ -t 0 ] && [ -t 1 ]; then
        docker exec -it "wow-$name-worldserver" "$@"
    else
        exec "$ROOT/tools/observe/observe" "$name" exec -- "$@"
    fi
}

cmd_db() {
    local batch="$1" name="$2"; shift 2; require_stack "$name"
    # `--batch` is for a caller that parses the result (`client-actions.py`'s assert-db): without it
    # mysql prints its column header first, so "the first cell" is the column NAME, not the value.
    local opt=()
    if [ "$batch" = 1 ]; then opt=(-N -B); fi
    dbq "wow-$name-db" "${opt[@]}" -e "$*"
}

# `compose up -d` that REPORTS a failure instead of aborting the verb. The container that fails in
# practice is the client's (a stale NVIDIA CDI spec, say: measured 2026-10-07, the client's create
# died on `open /usr/lib/libnvidia-egl-wayland.so.1.1.23`, while db/bnetserver/worldserver were
# fine) - and aborting skips whatever the verb was going to do next. For `new` that is
# `slice_realmlist`, so its client silently joins the LIVE realm (arch-p3 was left pointing at
# 192.168.1.120); for `up` it is the revision guard. The gates that follow keep the hard verdicts:
# a missing db or worldserver fails wait_healthy/wait_world_ready, a missing client does not.
compose_up_tolerant() {
    local name="$1"
    if compose "$name" up -d >/dev/null; then return 0; fi
    info "warning: docker compose up reported a failure - containers that are up:"
    docker ps --filter "name=^wow-$name-" --format '  {{.Names}}' 2>/dev/null || true
    info "         (a missing db/worldserver still fails the gates below; a missing client container"
    info "          does not - see docs/traps.md -> Client slice input and rendering)"
}

cmd_up() {
    local n="$1"; require_stack "$n"
    case "${2:-}" in ""|--force) require_server_room "$n" ${2:+"$2"} ;; *) die "unknown option for up: $2" ;; esac
    seed_client_machine_id "$n"; ensure_stack_subnet "$n"
    # A datadir `reset-db` replaced gets the live DB's compiled guides again when the slice was made with
    # --live-guides, before the worldserver starts; the marker stays when the import fails, so the next `up` tries again.
    if [ -f "$(stack_dir "$n")/.fresh-db" ]; then
        if grep -qx 'LIVE_GUIDES=1' "$(env_file "$n")"; then
            compose "$n" up -d db >/dev/null; wait_healthy "$n"
            log "Importing the live DB's compiled guides"
            if ensure_slice_guides "$n"; then rm -f "$(stack_dir "$n")/.fresh-db"; fi
        else
            rm -f "$(stack_dir "$n")/.fresh-db"
        fi
    fi
    compose_up_tolerant "$n"; wait_healthy "$n"
    if slice_client_pending "$n"; then slice_client_setup "$n"; fi
    wait_world_ready "$n"; ensure_slice_rev "$n"
}
# down removes the stack's containers and its project network (the network holds an address pool slice for as long
# as it exists, and a held stack stays down for days); `up` recreates both. Nothing durable lives in the containers:
# the datadir, configs, logs and the server's executables are bind mounts.
cmd_down() { local n="$1"; require_stack "$n"; compose "$n" down; }

# slice_busy <name> -> "<pid>: <command line>" of an `mplus-run play` or `dev-loop.sh --stack` of the slice,
# empty when none runs. This process's ancestors do not count: `mplus-run play` calls `reset-db` itself.
slice_busy() {
    local name="$1" own=" " pid="$$" f arg prev tool play named stack args
    while [ "${pid:-0}" -gt 1 ]; do own+="$pid "; pid="$(proc_ppid "$pid")"; done
    for f in "$PROC_ROOT"/[0-9]*/cmdline; do
        pid="${f%/cmdline}"; pid="${pid##*/}"
        case "$own" in *" $pid "*) continue ;; esac
        mapfile -d '' -t args 2>/dev/null < "$f" || continue
        prev="" tool="" play=0 named=0 stack=0
        for arg in "${args[@]}"; do
            case "${arg##*/}" in mplus-run|dev-loop.sh) tool="${arg##*/}" ;; esac
            [ "$arg" != play ] || play=1
            [ "$arg" != "$name" ] || named=1
            if [ "$prev" = --stack ] && [ "$arg" = "$name" ]; then stack=1; fi
            prev="$arg"
        done
        if { [ "$tool" = mplus-run ] && [ "$play$named" = 11 ]; } || { [ "$tool" = dev-loop.sh ] && [ "$stack" = 1 ]; }; then
            printf '%s: %s' "$pid" "${args[*]}"
            return 0
        fi
    done
}

# reset-db <name> - a new datadir and event archive for a slice; everything else of the stack stays.
cmd_reset_db() {
    local name="$1" dir busy
    valid_stack_name "$name" || die "not a stack name: '$name' (one path component, no '/')"
    case "$name" in wowmidnight|wow-*) die "reset-db works on a slice only, never on the live stack ('$name')" ;; esac
    require_stack "$name"
    dir="$(stack_dir "$name")"
    if [ -L "$dir" ] || ! grep -qx "STACK_NAME=$name" "$(env_file "$name")"; then
        die "'$name' is not a slice: $dir is a link or its .env does not name it"
    fi
    [ -d "$DB_TEMPLATE/mysql" ] || die "no DB template; run ./stack.sh template first"
    busy="$(slice_busy "$name")"
    [ -z "$busy" ] || die "slice '$name' is in use, wait for it or stop it - $busy"

    log "Resetting the database of stack '$name'"
    cmd_down "$name"
    # Cloned beside the old datadir first: a copy that fails leaves the slice as it was.
    rm -rf "$dir/mysql.new"
    clone_db_template "$name" mysql.new
    rm -rf "$dir/mysql"
    mv "$dir/mysql.new" "$dir/mysql"
    rm -f "$dir/logs/worldserver/bots-events.sqlite"{,-wal,-shm}
    # What `new` writes into a slice's database: the guides of --live-guides and, with a client, the realm row. `up` writes both
    # again when it finds the marker and no CLIENT_ACCOUNT_ID.
    sed -i '/^CLIENT_ACCOUNT_ID=/d' "$(env_file "$name")"
    : > "$dir/.fresh-db"
    info "database and event archive of '$name' are fresh - start it with ./stack.sh up $name"
}

# rev <name> - the running worldserver's revision against the tree's HEAD (trap
# slice-stale-seeded-build). `up` runs the same check; this is the standalone form, and the shape the
# test drives (a stub docker reports the revision, so both verdicts are provable without a build).
cmd_rev()  { local n="$1"; require_stack "$n"; ensure_slice_rev "$n"; }

# opcode-trace <name> [on|off|status] - the per-slice packet trace (roadmap item 562). The framework's
# ServerScript logs every client-session packet (direction, opcode, size, account, character; bot
# sessions send nothing) to the logger `network.opcode.trace`, which has no Logger line in the shipped
# conf and so falls through to root (Error) and costs one ShouldLog check. `on` appends the appender +
# logger to the slice's own copy of worldserver.conf, `off` deletes them; a running slice picks either
# up with `reload config` (World::LoadConfigSettings(reload) re-runs sLog->LoadFromConfig()). The live
# conf is live-surface and is never written here: to trace live, a human adds the same two lines.
OPCODE_TRACE_LINES=(
    '# opcode-trace on (./stack.sh opcode-trace, item 562)'
    'Appender.Opcode=2,1,0,/logs/Opcode.log,a,10485760'
    'Logger.network.opcode.trace=1,Opcode'
)
cmd_opcode_trace() { # cmd_opcode_trace <name> [on|off|status]
    local name="$1" mode="${2:-status}" conf
    [ "$name" = live ] && die "opcode-trace is slice-only: the live conf is live-surface (docs/operations.md, opcode trace)"
    require_stack "$name"
    conf="$(stack_dir "$name")/configs/worldserver.conf"
    case "$mode" in
        on|off)
            sed -i -E '/^# opcode-trace on \(/d;/^Appender\.Opcode=/d;/^Logger\.network\.opcode\.trace=/d' "$conf"
            if [ "$mode" = on ]; then printf '%s\n' "${OPCODE_TRACE_LINES[@]}" >> "$conf"; fi
            if [ "$(docker inspect -f '{{.State.Running}}' "wow-$name-worldserver" 2>/dev/null)" = true ]; then
                "$ROOT/tools/observe/observe" "$name" console "reload config" >/dev/null \
                    || die "conf written but 'reload config' failed - restart the slice to apply"
                info "opcode trace $mode (reloaded)"
            else
                info "opcode trace $mode (applies at the next start)"
            fi ;;
        status)
            if grep -q '^Logger\.network\.opcode\.trace=' "$conf"; then echo "opcode trace: on"; else echo "opcode trace: off"; fi
            local log; log="$(stack_dir "$name")/logs/worldserver/Opcode.log"
            if [ -f "$log" ]; then echo "  $log: $(wc -l < "$log") lines"; fi ;;
        *) die "usage: stack.sh opcode-trace <name> [on|off|status]" ;;
    esac
}

# The client is driven by ./client.sh (a separate script: stack.sh owns the stack lifecycle, the
# driver owns the client's session - launch, screenshot, input, log and addon queries).
cmd_client() { # cmd_client <name> <op...>
    [ -n "${1:-}" ] || die "usage: stack.sh client <name> <op...>   (./client.sh --help lists the ops)"
    require_stack "$1"
    exec "$ROOT/client.sh" "$@"
}

# ---------------------------------------------------------------------------
# rm: tear a slice down completely
# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# The compiled guides of a slice. They come with the DB template, a snapshot of the live datadir, and stay as
# they are unless `new --live-guides` replaces them with the live DB's rows. The rotations need no import: the
# tree's generated migration (`bots_2_data_bot_rotation_generated.sql`) writes them at the slice's boot.
# The tables the guide compiler writes. `CHECKSUM TABLE` over all of them is one statement and
# 0.23 s on this host's DB (measured 2026-10-01) - exact, and cheap enough to run on both sides of
# every `new`. Row counts alone would miss a recompile that changed coordinates in place.
# `bot_condition` (item 745: every compiled condition, guide steps' and travel gates', in one table) replaced
# `bot_guide_step_condition` (item 527).
GUIDE_TABLES=(bot_guide_step bot_dungeon_guide bot_guide_map bot_guide_next bot_guide_class bot_instance_route
              bot_condition bot_guide_valid bot_guide_step_jump bot_guide_step_defect bot_guide_step_point
              bot_guide_step_path)

guide_fingerprint() { # guide_fingerprint <container>  -> "<sum>,<sum>,..." or "" when unreadable
    dbq "$1" -N -B characters \
        -e "CHECKSUM TABLE $(IFS=,; echo "${GUIDE_TABLES[*]}");" 2>/dev/null \
        | python3 "$ROOT/tools/stack/parse.py" guide-fingerprint || true
}

# ensure_slice_guides <name> - import the live DB's compiled guides when the slice's copies differ from them.
ensure_slice_guides() { # -> the return of import_slice_data when it had to run
    local name="$1" live_p slice_p
    live_p="$(guide_fingerprint wowmidnight-db)"
    slice_p="$(guide_fingerprint "wow-$name-db")"
    if [ -n "$live_p" ] && [ "$live_p" = "$slice_p" ]; then
        info "compiled guides are already current (checksum $live_p) - no import needed"
        return 0
    fi
    info "the live guides differ from this slice's copy (live ${live_p:-unreadable} vs slice ${slice_p:-unreadable}) - importing"
    import_slice_data "$name"
}

guide_schema_catchup() { # guide_schema_catchup <slice-db>  -> the DDL the slice lacks (empty = none); 1 when it did not answer
    local db="$1" cols in_list out
    in_list="$(printf "'%s'," "${GUIDE_TABLES[@]}" | sed 's/,$//')"
    cols="$(mktemp)"
    if ! dbq "$db" -N -B characters -e "SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS \
            WHERE TABLE_SCHEMA='characters' AND TABLE_NAME IN ($in_list)" >"$cols" 2>/dev/null; then
        rm -f "$cols"
        return 1
    fi
    out="$(for t in "${GUIDE_TABLES[@]}"; do dbq wowmidnight-db -N -B characters -e "SHOW CREATE TABLE \`$t\`" 2>/dev/null; done \
        | python3 "$ROOT/tools/stack/parse.py" schema-catchup --target-columns "$cols")"
    rm -f "$cols"
    printf '%s' "$out"
}

import_slice_data() { # import_slice_data <name>  -> 0 imported, 1 nothing imported
    local name="$1" guides catchup left errs l
    local db="wow-$name-db"
    guides="$(dbq wowmidnight-db -N -B characters \
        -e 'SELECT COUNT(*) FROM bot_guide_step' 2>/dev/null || true)"
    if [ -z "$guides" ]; then
        info "WARNING: live db (wowmidnight-db) not answering - the guide import was skipped"
        info "WARNING:   without it a run in this slice silently uses the proximity pack finder"
        return 1
    fi
    # The slice's schema catches up to live's before the rows move: the template is an older snapshot of
    # the live datadir, so a guide table or column a later migration added on live is missing here until
    # the slice's own first boot, and `--complete-insert` rows naming it fail. Each missing table is
    # created from live's CREATE TABLE and each missing column added with live's definition; the guide
    # migrations test information_schema first, so the boot that follows skips them. This DDL is
    # additive and runs before the transaction below, so a failed import still leaves the old rows.
    #
    # The slice's worldserver is already starting here, and its DB updater applies the same migrations
    # concurrently: a column it adds between the information_schema read and the ALTER fails that ALTER
    # with `Duplicate column name`. So every statement runs (`--force`), and the catch-up's success is
    # its postcondition - a second catch-up computed afterwards is empty - not the exit code of the DDL.
    if ! catchup="$(guide_schema_catchup "$db")"; then
        info "WARNING: the slice DB ($db) did not answer - the guide import was skipped"
        return 1
    fi
    if [ -n "$catchup" ]; then
        info "bringing the slice's guide schema up to live's: $(grep -c ";$" <<<"$catchup") statement(s)"
        errs="$(printf 'SET foreign_key_checks=0;\n%s\n' "$catchup" \
            | dbq -i "$db" --force characters 2>&1 >/dev/null | grep -v 'Using a password' || true)"
        if ! left="$(guide_schema_catchup "$db")" || [ -n "$left" ]; then
            info "WARNING: the guide schema catch-up FAILED - the guide import was skipped"
            [ -n "$errs" ] && while IFS= read -r l; do info "WARNING:   $l"; done <<<"$errs"
            [ -n "$left" ] && while IFS= read -r l; do info "WARNING:   still missing: $l"; done <<<"$left"
            return 1
        fi
        [ -n "$errs" ] && info "guide schema now matches live's (the slice's own boot added part of it meanwhile)"
    fi
    # Replace, never merge: the slice already holds the template's rows, and the `--insert-ignore`
    # this used to pass kept every one whose key matched - so a re-import that changed rows in place
    # (item 505's map_id/area_id) never landed and the slice routed from map_id NULL while live had
    # 149096 located steps (item 527). The DELETEs, the inserts and the COMMIT are one transaction
    # (`--skip-add-locks` and `--skip-disable-keys`: a LOCK TABLES or an ALTER TABLE ... DISABLE KEYS
    # commits the DELETEs early, and a later failure then leaves the tables empty); `--complete-insert`
    # names the columns, so a slice whose schema differs fails loudly instead of shifting values, and
    # mysql stops at the first error, so the transaction rolls back when the session ends.
    if { echo "SET autocommit=0; SET foreign_key_checks=0;"
         # shellcheck disable=SC2016  # the backticks are SQL identifier quotes, not a command substitution
         printf 'DELETE FROM `%s`;\n' "${GUIDE_TABLES[@]}"
         docker exec wowmidnight-db mysqldump -uroot -ptrinitycore --no-create-info --complete-insert \
             --skip-add-locks --skip-disable-keys --single-transaction characters "${GUIDE_TABLES[@]}" \
             || { echo "ROLLBACK;"; exit 1; } # a failed dump must not commit the DELETEs
         echo "COMMIT;"
       } | dbq -i "$db" characters; then
        info "guides imported from the live DB ($guides live bot_guide_step rows)"
    else
        info "WARNING: guide import FAILED - runs in this slice would fall back to the proximity pack finder"
        return 1
    fi
    return 0
}

# ---------------------------------------------------------------------------
# Slice processes outlive the containers: a `tail -F logs/worldserver/Server.log | grep ... >
# evidence/...` monitor an agent left running keeps a handle on a *live* log and nothing stops it
# (2026-09-29: two from slice-dungeonend, PPID 1, cwd a deleted directory, still up hours later).
# Kill the ones whose working directory is inside the slice - only reader-shaped commands, so a
# shell someone happens to have parked in the directory is left alone.
reap_slice_processes() { # reap_slice_processes <name>
    local name="$1" dir pid cwd cmd killed=0
    dir="$(stack_dir "$name")"
    for pid in $(pgrep -u "$(id -u)" 2>/dev/null || true); do
        cwd="$(readlink -f "/proc/$pid/cwd" 2>/dev/null || true)"
        case "$cwd" in "$dir"|"$dir"/*) ;; *) continue ;; esac
        cmd="$(tr '\0' ' ' < "/proc/$pid/cmdline" 2>/dev/null || true)"
        case "$cmd" in
            *"tail "*|*"grep "*|*"tee "*|*"watch "*|*"stdbuf "*|*"docker logs"*|*"journalctl "*)
                if kill "$pid" 2>/dev/null; then
                    info "reaped stray process $pid (cwd $cwd): $(printf '%s' "$cmd" | cut -c1-100)"
                    killed=$(( killed + 1 ))
                fi
                ;;
        esac
    done
    # NOT `[ "$killed" = 0 ] && info ...`: that leaves the function with status 1 whenever it reaped
    # something, and the bare call in cmd_rm then trips `set -e` - so the teardown stopped after the
    # containers and the worktree were gone but BEFORE `rm -rf "$dir"` (in the pre-2026-10-01 order,
    # after the log archive too), leaving a
    # multi-GB mysql/ datadir (and, for a client slice, the reflinked client tree) on disk with its
    # .env intact - i.e. invisible in `list` and unreapable forever. That is exactly the leftover the
    # comment in cmd_rm says must never happen, and the abort is silent because `[` prints nothing.
    if [ "$killed" = 0 ]; then
        info "no stray reader had the slice as its working directory"
    fi
    return 0
}

# ---------------------------------------------------------------------------
# worktree_dirty <stack-dir> - uncommitted work in the stack's worktree.
#
# `rm` deletes the worktree and, since 2026-10-01, keeps no log archive, so uncommitted work is gone
# without a trace (docs/traps.md, "a slice must commit before it reaps"). The branch is kept, but a
# dirty worktree is by definition work that never reached it. `rm <name>` refuses on one (--force
# discards); `--all` and the stale sweep keep the stack and report it, because a silent reap of
# uncommitted work is the loss the guard exists to prevent.
worktree_dirty() { # worktree_dirty <stack-dir>
    [ -n "$(git -C "$1/tree" status --porcelain 2>/dev/null || true)" ]
}

# cherry_rows <repo dir> <upstream> <branch> - the `+`/`-` rows of `git cherry`, from the patch-id cache. Nonzero when
# they could not be read: no rows then prove nothing.
cherry_rows() {
    if command -v bun >/dev/null 2>&1; then bun "$ROOT/tools/stack/cherry.mjs" "$@" 2>/dev/null
    else git -C "$1" cherry "$2" "$3" 2>/dev/null; fi
}

# branch_in_bots <branch>: true when the branch carries no work `bots` lacks. Either it is an ancestor
# of `bots`, or every commit on it that `bots` cannot reach is already in `bots` by patch-id: the queue
# and `work.sh integrate` replay a slice's commits onto `bots` under new hashes, so ancestry alone
# reports a landed branch as un-integrated. A merge commit has no patch-id (git cherry skips it, and it
# can hold a conflict resolution), so a branch with one counts as un-integrated.
branch_in_bots() {
    local br="$1" cherry
    git -C "$TREE" merge-base --is-ancestor "$br" bots 2>/dev/null && return 0
    [ -z "$(git -C "$TREE" rev-list --merges "bots..$br" 2>/dev/null)" ] || return 1
    cherry="$(cherry_rows "$TREE" bots "$br")" || return 1
    [ -n "$cherry" ] && ! grep -q '^+' <<<"$cherry"
}

# landing_lock_path - the landing lock every landing takes (tools/lib/landing_lock.py lock_path: the same rule).
landing_lock_path() { printf '%s\n' "${WOW_LANDING_LOCK:-$RUNTIME_ROOT/locks/landing.lock}"; }
# landing_busy - a landing (the merge queue's drain, `work integrate|promote`, `isolate remove`) holds the lock
# now. The probe takes the flock without waiting and releases it at once; no lock file means free.
landing_busy() {
    local lock; lock="$(landing_lock_path)"
    [ -e "$lock" ] || return 1
    ( flock -n 9 ) 9<"$lock" 2>/dev/null && return 1
    return 0
}
# landing_holder_text - "held by pid P: <what> since <time>" from the lock's sidecar (`pid<TAB>what<TAB>since`).
landing_holder_text() {
    local pid what since
    IFS=$'\t' read -r pid what since < "$(landing_lock_path).holder" 2>/dev/null || true
    if [ -n "${pid:-}" ]; then printf 'held by pid %s: %s since %s' "$pid" "${what:-?}" "${since:-?}"; else printf 'holder unknown'; fi
}
# new_base_rev [<explicit --from>] - "<rev><TAB><info line>": an explicit rev unchanged, else the promoted
# revision when the ref exists, else `bots`.
new_base_rev() {
    if [ -n "${1:-}" ]; then
        printf '%s\t\n' "$1"
    elif git -C "$TREE" rev-parse -q --verify "$PROMOTED_REF^{commit}" >/dev/null 2>&1; then
        printf '%s\tbranching from %s (%s), the last promoted revision of bots\n' "$PROMOTED_REF" "$PROMOTED_REF" \
            "$(git -C "$TREE" rev-parse --short=12 "$PROMOTED_REF")"
    else
        printf 'bots\tno promoted revision is recorded yet (%s) - branching from the bots tip\n' "$PROMOTED_REF"
    fi
}
# queue_rows - the merge queue's rows (JSON), read once per sweep; empty when the roadmap read fails.
QUEUE_ROWS=""; QUEUE_ROWS_READ=0
queue_rows() {
    if [ "$QUEUE_ROWS_READ" = 0 ]; then
        local -a rcmd; read -ra rcmd <<<"${WOW_ROADMAP_CMD:-$ROOT/tools/roadmap/roadmap}"
        QUEUE_ROWS="$("${rcmd[@]}" queue status --all --json 2>/dev/null)" || QUEUE_ROWS=""
        QUEUE_ROWS_READ=1
    fi
    printf '%s' "$QUEUE_ROWS"
}
# item_rows - the roadmap's `ids --part all` rows (`num<TAB>lifecycle<TAB>P..`), read once per sweep; empty when
# the roadmap read fails.
ITEM_ROWS=""; ITEM_ROWS_READ=0
item_rows() {
    if [ "$ITEM_ROWS_READ" = 0 ]; then
        local -a rcmd; read -ra rcmd <<<"${WOW_ROADMAP_CMD:-$ROOT/tools/roadmap/roadmap}"
        ITEM_ROWS="$("${rcmd[@]}" ids --part all 2>/dev/null)" || ITEM_ROWS=""
        ITEM_ROWS_READ=1
    fi
    printf '%s' "$ITEM_ROWS"
}

# ---------------------------------------------------------------------------
# The hold marker (roadmap item 430): `hold <name> [reason]` writes <dir>/.hold so the sweeps leave
# the stack for the orchestrator to review. `release` drops the marker; an explicit `rm <name>` reaps
# the stack and the marker with it.
is_held()     { [ -f "$(stack_dir "$1")/.hold" ]; }
# squashed_tips <repo dir> - fills SQUASHED_TIPS with the commits the promoted revision's `Squashed-Slice` trailers name,
# read once per sweep and repository. A squashed slice can itself hold squash commits, so the tips' own trailers are
# followed until no new tip appears. A tip whose commit git has already pruned is left out.
SQUASHED_TIPS=""; SQUASHED_TIPS_OF=""
squashed_tips() {
    local repo next i
    repo="$(git -C "$1" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || { SQUASHED_TIPS=""; return 0; }
    [ "$repo" != "$SQUASHED_TIPS_OF" ] || return 0
    SQUASHED_TIPS=""; SQUASHED_TIPS_OF="$repo"
    for i in 1 2 3 4 5; do
        # shellcheck disable=SC2086  # a list of shas
        next="$(git -C "$1" log --grep='^Squashed-Slice: ' --format='%(trailers:key=Squashed-Slice,valueonly)' \
                "$PROMOTED_REF" $SQUASHED_TIPS 2>/dev/null | awk 'NF >= 2 {print $2}' | sort -u \
            | git -C "$1" cat-file --batch-check='%(objectname) %(objecttype)' 2>/dev/null \
            | awk '$2 == "commit" {print $1}' | tr '\n' ' ')"
        [ "$next" != "$SQUASHED_TIPS" ] || break
        SQUASHED_TIPS="$next"
    done
}
# in_squashed_tip <repo dir> <branch> - every commit of the branch is reachable from the promoted revision and the
# squashed tips.
in_squashed_tip() {
    local left
    squashed_tips "$1"
    [ -n "$SQUASHED_TIPS" ] || return 1
    # shellcheck disable=SC2086  # a list of shas
    left="$(git -C "$1" rev-list --count "$2" --not "$PROMOTED_REF" $SQUASHED_TIPS 2>/dev/null)" || return 1
    [ "$left" = 0 ]
}
# tip_landed <stack-dir> - the merge queue landed exactly this branch tip, or the promoted revision names it in a
# `Squashed-Slice` trailer. The test for a stack nobody holds: ancestry and patch-ids also match a slice that has no
# commit of its own yet, so neither counts here, nor does a tip that is itself in the promoted revision.
tip_landed() {
    local br sha
    br="$(git -C "$1/tree" rev-parse --abbrev-ref HEAD 2>/dev/null)" || return 1
    case "$br" in slice/*) ;; *) return 1 ;; esac
    sha="$(git -C "$1/tree" rev-parse HEAD 2>/dev/null)" || return 1
    git -C "$1/tree" rev-parse -q --verify "$PROMOTED_REF^{commit}" >/dev/null || return 1
    ! git -C "$1/tree" merge-base --is-ancestor "$sha" "$PROMOTED_REF" 2>/dev/null || return 1
    if git -C "$1/tree" log --format=%h -1 --fixed-strings --grep="Squashed-Slice: $br $sha" "$PROMOTED_REF" 2>/dev/null \
            | grep -q .; then
        HELD_LANDED_WHY="its tip was squashed into the promoted revision"
        return 0
    fi
    queue_rows >/dev/null   # fills the cache in this shell
    printf '%s' "$QUEUE_ROWS" | python3 "$ROOT/tools/stack/parse.py" queue-landed --branch "$br" --sha "$sha" 2>/dev/null || return 1
    HELD_LANDED_WHY="the merge queue landed its tip"
}
# held_landed <stack-dir> - the held stack's work has landed, so the hold has nothing left to protect. Four
# proofs, tried in order; the one that applied is left in HELD_LANDED_WHY:
#   1. the branch is an ancestor of the promoted revision;
#   2. the merge queue's latest row for the branch is `landed` and the branch has no commit left outside `bots`
#      (by patch-id). A commit in `bots` alone proves nothing: the queue replays a batch onto `bots` before the
#      promote and resets it when the live watch fails;
#   3. the hold reason names `item N`, the roadmap lists N in any lifecycle but auto-verify-failed (its rework
#      starts from the stack), and every commit of the branch is in
#      the promoted revision (`bots` when that ref is absent) by patch-id, with at least one commit of its own.
#      This covers an item that landed through another branch; a branch with no commit of its own stays held.
#   4. a commit of the promoted revision names the branch's tip in a `Squashed-Slice` trailer (`framework squash`), or
#      every commit of the branch is in a tip so named (the branch is an earlier step of a squashed slice).
# An unreadable queue or roadmap proves nothing.
HELD_LANDED_WHY=""
held_landed() {
    local br state item lc up cherry; br="$(git -C "$1/tree" rev-parse --abbrev-ref HEAD 2>/dev/null)" || return 1
    HELD_LANDED_WHY=""
    case "$br" in slice/*|hold/*) ;; *) return 1 ;; esac
    git -C "$1/tree" rev-parse -q --verify refs/heads/bots >/dev/null || return 1
    if git -C "$1/tree" rev-parse -q --verify "$PROMOTED_REF^{commit}" >/dev/null \
            && git -C "$1/tree" merge-base --is-ancestor "$br" "$PROMOTED_REF" 2>/dev/null; then
        HELD_LANDED_WHY="its branch is in the promoted revision"
        return 0
    fi
    if git -C "$1/tree" log --format=%h -1 --fixed-strings \
            --grep="Squashed-Slice: $br $(git -C "$1/tree" rev-parse "$br")" "$PROMOTED_REF" 2>/dev/null | grep -q .; then
        HELD_LANDED_WHY="its tip was squashed into the promoted revision"
        return 0
    fi
    if in_squashed_tip "$1/tree" "$br"; then
        HELD_LANDED_WHY="its commits are in a slice that was squashed into the promoted revision"
        return 0
    fi
    queue_rows >/dev/null   # fills the cache in this shell: a pipeline or $(...) would fill a subshell's copy
    state="$(printf '%s' "$QUEUE_ROWS" | python3 "$ROOT/tools/stack/parse.py" queue-state --branch "$br" 2>/dev/null)" || state=""
    if [ "$state" = landed ] && cherry="$(cherry_rows "$1/tree" bots "$br")" && ! grep -q '^+' <<<"$cherry"; then
        HELD_LANDED_WHY="the merge queue landed its branch and its commits are in bots"
        return 0
    fi
    item="$(sed -n '2p' "$1/.hold" 2>/dev/null | sed -n 's/^item \([0-9][0-9]*\)\b.*/\1/p')"
    [ -n "$item" ] || return 1
    item_rows >/dev/null    # fills the cache in this shell, as queue_rows does
    lc="$(printf '%s' "$ITEM_ROWS" | python3 "$ROOT/tools/stack/parse.py" item-lifecycle --item "$item" 2>/dev/null)" || return 1
    case "$lc" in ''|auto-verify-failed) return 1 ;; esac
    up=bots
    git -C "$1/tree" rev-parse -q --verify "$PROMOTED_REF^{commit}" >/dev/null && up="$PROMOTED_REF"
    cherry="$(cherry_rows "$1/tree" "$up" "$br")" || return 1
    ! printf '%s\n' "$cherry" | grep -q '^+' || return 1
    printf '%s\n' "$cherry" | grep -q '^-' || return 1
    HELD_LANDED_WHY="item $item is $lc and its commits are in the promoted revision"
    return 0
}
# run_held <stack-dir> - the hold tools/stack/autohold puts on a stack it leaves up because the agent's work on
# it still runs.
run_held()    { sed -n '2p' "$1/.hold" 2>/dev/null | grep -q "^auto-held, agent's work still running"; }
# The /proc root the session identity reads (a test points STACK_PROC_ROOT at a fake tree).
PROC_ROOT="${STACK_PROC_ROOT:-/proc}"
# proc_stat_fields <pid> - the /proc stat fields from field 3 on (the comm in field 2 may hold spaces).
proc_stat_fields() { sed 's/^.*) //' "$PROC_ROOT/$1/stat" 2>/dev/null; }
proc_ppid()      { proc_stat_fields "$1" | awk '{print $2}'; }
proc_starttime() { proc_stat_fields "$1" | awk '{print $20}'; }
# claude_session_proc <pid> - the process is a Claude Code *session*: comm `claude`, or an executable under
# a `.../claude/versions/` directory (a background session's comm is the version string), and not the
# shared `claude daemon ...` or a `claude bg-pty-host ...`, which outlive every session they host.
claude_session_proc() {
    local pid="$1" comm exe sub
    [ -e "$PROC_ROOT/$pid" ] || return 1
    comm="$(cat "$PROC_ROOT/$pid/comm" 2>/dev/null)"
    exe="$(readlink "$PROC_ROOT/$pid/exe" 2>/dev/null || true)"
    case "$comm" in claude) ;; *) case "$exe" in */claude/versions/*) ;; *) return 1 ;; esac ;; esac
    sub="$(tr '\0' '\n' < "$PROC_ROOT/$pid/cmdline" 2>/dev/null | sed -n 2p)"
    case "$sub" in daemon|bg-pty-host) return 1 ;; esac
    return 0
}
# claude_ancestor - "<pid> <start time>" of the nearest ancestor that is a Claude Code session (the session
# whose Bash call runs this), or nothing. A daemon or pty host between the session and the root is skipped
# past, never recorded: it lives for hours and hosts many sessions.
claude_ancestor() {
    local p=$$
    while [ -n "$p" ] && [ "$p" -gt 1 ] 2>/dev/null; do
        if claude_session_proc "$p"; then
            printf '%s %s\n' "$p" "$(proc_starttime "$p")"; return 0
        fi
        p="$(proc_ppid "$p")"
    done
    return 1
}
# run_alive <stack dir> - the Claude Code session recorded in <dir>/.run at `new` (line 1: pid, line 2: the
# process start time) is still running: same pid, same start time when one is recorded, still a session. A
# record naming a daemon or pty host is not alive.
run_alive() {
    local pid st; pid="$(sed -n 1p "$1/.run" 2>/dev/null)"; st="$(sed -n 2p "$1/.run" 2>/dev/null)"
    case "$pid" in ''|*[!0-9]*) return 1 ;; esac
    claude_session_proc "$pid" || return 1
    [ -z "$st" ] || [ "$(proc_starttime "$pid")" = "$st" ]
}
hold_reason() { sed -n '2p' "$(stack_dir "$1")/.hold" 2>/dev/null; }

remove_as_root() { # remove_as_root <directory directly under stacks/active/>
    local d; d="$(cd "$1" && pwd -P)" || return 1
    [ "$(dirname "$d")" = "$(cd "$ACTIVE" && pwd -P)" ] || return 1
    docker run --rm --network none --user 0 --entrypoint find -v "$d:/leftover" mysql:8.4 \
        /leftover -mindepth 1 -delete >/dev/null 2>&1 || true
    rmdir "$d" 2>/dev/null || true
}
# reap_build_leftovers <hours> - a directory that holds nothing but `build` is what a removed stack leaves
# when a container writes into its build directory afterwards.
reap_build_leftovers() {
    local d n mounts
    mounts="$(docker ps -q | xargs -r docker inspect -f '{{range .Mounts}}{{println .Source}}{{end}}' 2>/dev/null)" || return 0
    shopt -s nullglob; local dirs=("$ACTIVE"/*/); shopt -u nullglob
    for d in "${dirs[@]}"; do
        d="${d%/}"; n="$(basename "$d")"
        [ "$(ls -A "$d")" = build ] || continue
        [ -z "$(find "$d" -newermt "-$1 hours" -print -quit 2>/dev/null)" ] || continue
        ! grep -qE "/stacks/active/$n(/|\$)" <<<"$mounts" || continue
        rm -rf "$d" 2>/dev/null || true
        [ ! -d "$d" ] || remove_as_root "$d"
        if [ -d "$d" ]; then info "'$n' is a build leftover that could not be removed: $d"; else info "removed build leftover '$n'"; fi
    done
}

# reap_stale_stacks <hours> [keep_branch] [keep_db] - the left-over sweep, shared by `rm --stale`
# and `new` (which calls it before creating, so a stack leaked inside the session is gone before the
# next slice needs the host). `new` writes the creation time into the stack's README, so this is the
# same datum `list` prints. A stack whose creating run is alive (`.run`) or with bots online is somebody's live
# run - it is reported and skipped, never destroyed; a held stack is the
# orchestrator's to review - skipped too, until held_landed proves its work landed (its branch, or the item
# named in its hold reason through another branch).
# A held stack whose work has landed is reaped at any age and without the creating-run guard: the session that
# created it may live for hours. So is a stack nobody holds whose worldserver is not running and whose exact tip
# landed (tip_landed). The bots-online,
# recent-start, released and dirty-worktree guards still apply. A run_held stack whose creating run is alive is
# not judged landed: its branch may hold no commit of its own yet while the run still uses it.
reap_stale_stacks() {
    local stale_h="$1"
    case "$stale_h" in ''|*[!0-9]*) die "stale sweep takes whole hours (got '$stale_h')" ;; esac
    # A landing holds `bots` ahead of the promoted revision and may reset it: no stack or branch is judged
    # landed, and so none is reaped as landed, while it runs.
    if landing_busy; then
        info "stale sweep skipped: a landing is in progress ($(landing_holder_text)) - a stack's branch is not judged landed until it ends"
        return 0
    fi
    reap_build_leftovers "$stale_h"
    QUEUE_ROWS_READ=0; ITEM_ROWS_READ=0; SQUASHED_TIPS_OF=""
    shopt -s nullglob; local sdirs=("$ACTIVE"/*/); shopt -u nullglob
    local d n created cs age_h reaped=0 kept=0 held=0 online started ss landed
    for d in "${sdirs[@]}"; do
        n="$(basename "$d")"
        case "$n" in db-template|client-template|*-logs-[0-9]*) continue ;; esac
        [ -f "$d/.env" ] || continue
        created="$(sed -n 's/.* at \([0-9T:+-]*\)\.$/\1/p' "$d/README.md" 2>/dev/null | tail -1)"
        [ -n "$created" ] || continue
        cs="$(date -d "$created" +%s 2>/dev/null)" || continue
        age_h=$(( ( $(date +%s) - cs ) / 3600 ))
        landed=0
        if is_held "$n" && ! { run_held "$d" && run_alive "$d"; }; then
            held_landed "$d" && landed=1
        elif ! is_held "$n" && [ "$(docker inspect -f '{{.State.Running}}' "wow-$n-worldserver" 2>/dev/null || true)" != true ]; then
            tip_landed "$d" && landed=1
        fi
        [ "$landed" = 0 ] && [ "$age_h" -lt "$stale_h" ] && continue
        if [ "$landed" = 1 ]; then
            info "'$n' has landed ($HELD_LANDED_WHY) - reaping"
        elif is_held "$n"; then
            info "keeping '$n' held (awaiting review, ${age_h}h old): $(hold_reason "$n") - ./stack.sh release $n, or ./stack.sh rm $n to reap"
            held=$(( held + 1 )); continue
        fi
        if [ "$landed" = 0 ] && run_alive "$d"; then
            info "keeping '$n' (${age_h}h old, but the run that created it is still alive: pid $(head -1 "$d/.run"))"
            kept=$(( kept + 1 )); continue
        fi
        online="$(online_bots "wow-$n-db" 2>/dev/null || echo 0)"
        if [ "${online:-0}" != "0" ]; then
            info "keeping '$n' (${age_h}h old, but $online bot(s) online) - ./stack.sh rm $n when the run is over"
            kept=$(( kept + 1 )); continue
        fi
        # A released stack is as fresh as its release (item 571 rerun: the run's own session-start sweep
        # reaped it 10 s after `release`, datadir and staging included).
        if [ -f "$d/.released" ] && ss="$(date -d "$(head -1 "$d/.released")" +%s 2>/dev/null)" \
                && [ $(( ( $(date +%s) - ss ) / 3600 )) -lt "$stale_h" ]; then
            info "keeping '$n' (${age_h}h old, but released $(( ( $(date +%s) - ss ) / 60 ))m ago) - ./stack.sh rm $n when the run is over"
            kept=$(( kept + 1 )); continue
        fi
        # A resumed stack is as fresh as its last start, not its `new` stamp: item 702 run 3 released
        # an 11h-old held stack and ran `up`, and another session's `new` reaped it while the
        # worldserver booted with 0 bots online.
        started="$(docker inspect -f '{{if .State.Running}}{{.State.StartedAt}}{{end}}' "wow-$n-worldserver" 2>/dev/null || true)"
        if [ -n "$started" ] && ss="$(date -d "$started" +%s 2>/dev/null)" \
                && [ $(( ( $(date +%s) - ss ) / 3600 )) -lt "$stale_h" ]; then
            info "keeping '$n' (${age_h}h old, but its worldserver started $(( ( $(date +%s) - ss ) / 60 ))m ago) - ./stack.sh rm $n when the run is over"
            kept=$(( kept + 1 )); continue
        fi
        if worktree_dirty "$d"; then
            info "keeping '$n' (${age_h}h old, but uncommitted changes in its worktree) - commit, then ./stack.sh rm $n"
            kept=$(( kept + 1 )); continue
        fi
        info "reaping '$n' (${age_h}h old)"
        local -a sargs=()
        [ "${2:-0}" = 1 ] && sargs+=(--keep-branch)
        [ "${3:-0}" = 1 ] && sargs+=(--keep-db)
        sargs+=("$n")
        cmd_rm "${sargs[@]}"
        reaped=$(( reaped + 1 ))
    done
    [ "$reaped" = 0 ] && [ "$kept" = 0 ] && [ "$held" = 0 ] && return 0
    info "stale sweep (${stale_h}h): reaped $reaped, kept $kept, held $held"
}

# `hold`/`release` - the hand-back marker (roadmap item 430). A slice agent commits, runs
# `./stack.sh hold <slice> "item N: <one line>"` and `./stack.sh down <slice>`, and leaves the stack
# for the orchestrator, who reviews and reaps it with `./stack.sh rm <slice>`. The sweeps
# (`rm --stale`, `new`'s pre-sweep, session-sweep.sh, the omp stack-reaper) skip a held stack.
# An agent that never hands back is held for it: tools/stack/autohold (delegate + SubagentStop hook, item 432).
cmd_hold() {
    local name="$1"; shift
    local reason="${*:-awaiting orchestrator review}"
    require_stack "$name"
    local dir; dir="$(stack_dir "$name")"
    { date -Is; printf '%s\n' "$reason"; } > "$dir/.hold"
    info "held '$name' (awaiting review): $reason"
    info "the sweeps skip it; ./stack.sh release $name drops the hold, ./stack.sh rm $name reaps it"
}

cmd_release() {
    local name="$1"; require_stack "$name"
    local dir; dir="$(stack_dir "$name")"
    if [ -f "$dir/.hold" ]; then
        rm -f "$dir/.hold"
        # A release restarts the stale clock (item 571): the sweep ages a stack by its `new` stamp, so
        # releasing a stack older than the session sweep's 2 h let the next sweep reap it seconds later.
        date -Is > "$dir/.released"
        info "released '$name' - the sweeps will reap it again once it is stale (or ./stack.sh rm $name)"
        info "  to resume it, ./stack.sh up $name needs no release; a held stack is never swept"
    else
        info "'$name' was not held"
    fi
}

# ---------------------------------------------------------------------------
cmd_rm() {
    local name="" keep_branch=0 keep_db=0 drop_branch=0 all=0 literal=0 stale_h="" force=0
    while [ $# -gt 0 ]; do
        if [ "$literal" = 1 ]; then
            [ -n "$name" ] && die "rm takes one name (got '$name' and '$1')"
            name="$1"; shift; continue
        fi
        case "$1" in
            --) literal=1 ;;
            --all) all=1 ;;
            --stale) stale_h="${2:-}"; [ -n "$stale_h" ] || die "--stale needs an hour count (./stack.sh rm --stale 6)"; shift ;;
            --keep-branch) keep_branch=1 ;;
            --keep-db) keep_db=1 ;;
            --drop-branch) drop_branch=1 ;;
            --force) force=1 ;;
            -*) die "unknown option for rm: $1
     a stack whose name begins with '-' is addressed as: ./stack.sh rm -- $1" ;;
            *) name="$1" ;;
        esac
        shift
    done

    if [ "$all" = 1 ]; then
        # Registered stacks *and* the unregistered skeletons: the second set is the one that used to
        # survive every reap, because this loop walked only the directories that carry a .env.
        shopt -s nullglob
        local dirs=("$ACTIVE"/*/); shopt -u nullglob
        local d n args
        for d in "${dirs[@]}"; do
            n="$(basename "$d")"
            case "$n" in db-template|client-template|*-logs-[0-9]*) continue ;; esac
            if [ ! -f "$d/.env" ] && [ ! -d "$d/configs" ] && [ ! -d "$d/mysql" ]; then
                continue
            fi
            if [ "$force" = 0 ] && worktree_dirty "$d"; then
                info "keeping '$n' - uncommitted changes in its worktree (commit, then rm it; --force discards)"
                continue
            fi
            args=()
            [ "$keep_branch" = 1 ] && args+=(--keep-branch)
            [ "$keep_db" = 1 ] && args+=(--keep-db)
            [ "$force" = 1 ] && args+=(--force)
            # `--` ends option parsing, so it may only precede a name that begins with '-'; handing it
            # the keep flags instead made `rm --all --keep-branch` die as "got '--keep-branch' and
            # '--keep-db'" (the literal branch reads the first flag as the name).
            case "$n" in -*) args+=(--) ;; esac
            args+=("$n")
            cmd_rm "${args[@]}"
        done
        return
    fi

    if [ -n "$stale_h" ]; then
        case "$stale_h" in ''|*[!0-9]*) die "--stale takes whole hours (./stack.sh rm --stale 6)" ;; esac
        reap_stale_stacks "$stale_h" "$keep_branch" "$keep_db"
        return
    fi

    [ -n "$name" ] || die "usage: stack.sh rm <name>|--all|--stale <hours> [--keep-branch] [--keep-db] [--drop-branch]"
    valid_stack_name "$name" || die "not a stack name: '$name' (one path component, no '/')"
    local dir; dir="$(stack_dir "$name")"
    [ -d "$dir" ] || die "no stack '$name' (./stack.sh list)"
    [ -f "$dir/.env" ] || info "'$name' is an unregistered stack directory (no .env) - reaping it anyway"

    if worktree_dirty "$dir"; then
        if [ "$force" = 1 ]; then
            info "WARNING: '$name' has uncommitted work in its worktree - --force discards it"
        else
            die "'$name' has uncommitted work in $dir/tree. The reap deletes the worktree and keeps no log archive, so commit it first - or ./stack.sh rm --force $name to discard it"
        fi
    fi

    log "Tearing down stack '$name'"
    compose "$name" down --remove-orphans >/dev/null 2>&1 || true
    docker rm -f "wow-$name-db" "wow-$name-worldserver" "wow-$name-bnetserver" "wow-$name-client" "wow-$name-builder" >/dev/null 2>&1 || true
    # `compose down` cannot name the network of a stack whose .env is gone, so remove it by name as well.
    docker network rm "$(slice_network "$name")" >/dev/null 2>&1 || true
    # Its objects ($RUNTIME_ROOT/compile/<name>) are deleted by the compile service once the directory is gone.

    local br; br="$(git -C "$dir/tree" rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
    git -C "$TREE" worktree remove --force "$dir/tree" >/dev/null 2>&1 || true
    git -C "$TREE" worktree prune
    if [ "$keep_branch" = 0 ] && [ -n "$br" ] && [ "$br" != "bots" ]; then
        # Keep the commits if the branch is not merged anywhere: the slice's work
        # is the point of the stack, so only delete a branch already integrated - or one the caller
        # explicitly gives up with --drop-branch (there is no silent data loss).
        # A landing holds `bots` ahead of the promoted revision and may reset it, so while the landing lock is
        # held a branch is deleted only by --drop-branch.
        if [ "$drop_branch" = 0 ] && branch_in_bots "$br" && landing_busy; then
            info "branch $br kept (in bots, but a landing is in progress: $(landing_holder_text)) - a failed live watch would reset bots; ./stack.sh rm --drop-branch $name deletes it"
        elif branch_in_bots "$br"; then
            git -C "$TREE" branch -D "$br" >/dev/null && info "branch $br deleted (already in bots, by ancestry or patch-id)"
        elif [ "$drop_branch" = 1 ]; then
            git -C "$TREE" branch -D "$br" >/dev/null && info "branch $br deleted (--drop-branch; its un-integrated commits are gone)"
        else
            info "branch $br kept (not integrated into bots yet) - integrate it, or ./stack.sh rm --drop-branch $name to delete it"
        fi
    fi

    [ "$keep_db" = 1 ] || rm -rf "$dir/mysql"
    # The 126 GB reflinked tree, the Wine prefix and the stack's own logs/client screenshots are all
    # disposable: they leave with the stack directory at the bottom of this function.
    rm -rf "$dir/client" "$dir/client-prefix" "$dir/client-state"
    reap_slice_processes "$name"
    # NO LOG ARCHIVE (user decision, 2026-10-01): nothing here moves `$dir/logs` to a
    # `stacks/<name>-logs-<stamp>/` that outlives the stack. A restored old archive is still
    # protected from `list`/`rm --all` by the name patterns in orphan_stack_dirs.
    # `new` creates every bind-mount source before compose sees it (the daemon would create a missing
    # one as root), so the whole stack is this user's. If it still survives, fail: reporting a stack
    # removed while its directory survives is how a leftover becomes invisible.
    rm -rf "$dir" 2>/dev/null || true
    # A build or test run in a container leaves root-owned files; a container of the db image removes them.
    [ ! -d "$dir" ] || remove_as_root "$dir"
    if [ -d "$dir" ]; then
        printf "error: %s survived the teardown - remove it with:\n    sudo rm -rf '%s'\n" \
            "$dir" "$dir" >&2
        exit 1
    fi
    log "Stack '$name' removed"
}

# prune-networks [--remove] - the wow-* compose project networks no stack owns: no directory under stacks/active/
# for the project and no running container on the network. Lists them; --remove deletes them. Networks outside the
# `wow-` prefix (the live stack's `wowmidnight_*`) are never candidates.
cmd_prune_networks() {
    local remove=0
    while [ $# -gt 0 ]; do
        case "$1" in
            --remove) remove=1 ;;
            --dry-run) remove=0 ;;
            *) die "unknown option for prune-networks: $1 (usage: stack.sh prune-networks [--remove])" ;;
        esac; shift
    done
    local net project stack found=0 removed=0 kept=0
    while IFS= read -r net; do
        case "$net" in wow-*) ;; *) continue ;; esac
        project="$(docker network inspect -f '{{index .Labels "com.docker.compose.project"}}' "$net" 2>/dev/null || true)"
        [ -n "$project" ] || project="${net%%_*}"
        case "$project" in wow-*) ;; *) continue ;; esac
        stack="${project#wow-}"
        [ -n "$stack" ] || continue
        if [ -d "$ACTIVE/$stack" ]; then kept=$((kept + 1)); continue; fi
        if [ -n "$(docker ps -q --filter "network=$net" 2>/dev/null || true)" ]; then
            info "keep   $net (a running container is on it)"; kept=$((kept + 1)); continue
        fi
        found=$((found + 1))
        if [ "$remove" = 1 ]; then
            if docker network rm "$net" >/dev/null 2>&1; then info "removed $net"; removed=$((removed + 1))
            else info "failed  $net (docker network rm refused it)"; fi
        else
            info "orphan $net (no stack '$stack' under stacks/active/)"
        fi
    done < <(docker network ls --format '{{.Name}}' --filter 'name=^wow-' 2>/dev/null || true)
    if [ "$remove" = 1 ]; then
        info "prune-networks: removed $removed of $found orphan network(s); $kept kept"
    elif [ "$found" -gt 0 ]; then
        info "prune-networks: $found orphan network(s) - dry run; remove them with: ./stack.sh prune-networks --remove"
    else
        info "prune-networks: no orphan networks ($kept owned or in use)"
    fi
}

# ---------------------------------------------------------------------------
# `--` immediately after the sub-command ends its option parsing, so a stack whose name begins with
# '-' is addressable everywhere a name is taken (`./stack.sh logs -- --weird worldserver`). Paid here
# rather than in each command. `new` is deliberately excluded: it must never *create* such a name.
# ---------------------------------------------------------------------------
case "${1:-}" in
    template) shift; cmd_template "$@" ;;
    new)      shift; cmd_new "$@" ;;
    list)     shift; cmd_list "$@" ;;
    live)     shift; cmd_live "$@" ;;
    status)   shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_status "${1:?usage: stack.sh status <name>}" ;;
    bots)     shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_bots "${1:?usage: stack.sh bots <name>}" ;;
    party)    shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_party "$@" ;;
    logs)     shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_logs "${1:?usage: stack.sh logs <name> [worldserver|db|client] [--no-follow|--lines N|--grep RE]}" "${@:2}" ;;
    console)  shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_console "${1:?usage: stack.sh console <name> [\"<line>\"]}" "${@:2}" ;;
    stage)    shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_stage "$@" ;;
    exec)     shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_exec "${1:?usage: stack.sh exec <name> <cmd...>}" "${@:2}" ;;
    db)       shift; batch=0
              while :; do case "${1:-}" in --) shift ;; --batch) batch=1; shift ;; *) break ;; esac; done
              cmd_db "$batch" "${1:?usage: stack.sh db [--batch] <name> \"<sql>\"}" "${@:2}" ;;
    up)       shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_up "${1:?usage: stack.sh up <name> [--force]}" "${@:2}" ;;
    down)     shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_down "${1:?usage: stack.sh down <name>}" ;;
    reset-db) shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_reset_db "${1:?usage: stack.sh reset-db <name>}" ;;
    rev)      shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_rev "${1:?usage: stack.sh rev <name>}" ;;
    opcode-trace) shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_opcode_trace "${1:?usage: stack.sh opcode-trace <name> [on|off|status]}" "${@:2}" ;;
    hold)     shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_hold "${1:?usage: stack.sh hold <name> [reason]}" "${@:2}" ;;
    release)  shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_release "${1:?usage: stack.sh release <name>}" ;;
    client)   shift; if [ "${1:-}" = "--" ]; then shift; fi; cmd_client "$@" ;;
    rm)       shift; cmd_rm "$@" ;;
    prune-networks) shift; cmd_prune_networks "$@" ;;
    ""|-h|--help|help) usage ;;
    *) die "unknown command '$1' (./stack.sh help)" ;;
esac
